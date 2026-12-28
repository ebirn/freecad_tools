#!/usr/bin/env python3
"""Unit tests for tools/printables.py (Printables upload package, preparation only)."""

import json
import re
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import export as export_cli  # noqa: E402
import printables  # noqa: E402

MARKDOWN = """# Assembly

Intro with **bold**, *italic* and `code` & <tag>.

## Parts

- **Sphere** (Qty: 1)
- Cube

1. First step
2. Second step
"""


class TestMarkdownConversion:
    def test_html(self):
        html = printables.markdown_to_html(MARKDOWN)

        assert "<h1>Assembly</h1>" in html
        assert "<h2>Parts</h2>" in html
        assert "<p>Intro with <b>bold</b>, <i>italic</i> and <code>code</code> &amp; &lt;tag&gt;.</p>" in html
        assert "<ul>\n<li><b>Sphere</b> (Qty: 1)</li>\n<li>Cube</li>\n</ul>" in html
        assert "<ol>\n<li>First step</li>\n<li>Second step</li>\n</ol>" in html

    def test_text_strips_markup(self):
        text = printables.markdown_to_text(MARKDOWN)

        assert text.splitlines()[0] == "Assembly"
        assert "Intro with bold, italic and code & <tag>." in text
        assert "- Sphere (Qty: 1)" in text
        assert "1. First step" in text
        assert "*" not in text and "#" not in text and "`" not in text


def _project(tmp_path, printables_section, output_root=None):
    """Create a fake project with export outputs and a config file."""
    out = tmp_path / (output_root or "")
    (out / "prints").mkdir(parents=True)
    (out / "docs" / "images").mkdir(parents=True)
    (out / "prints" / "part.3mf").write_bytes(b"3mf")
    (out / "docs" / "part.pdf").write_bytes(b"pdf")
    (out / "docs" / "bom.csv").write_text("name,qty\n", encoding="utf-8")
    (out / "docs" / "images" / "iso.png").write_bytes(b"png")
    (tmp_path / "INSTRUCTIONS.md").write_text(MARKDOWN, encoding="utf-8")
    config = {"export": [], "printables": printables_section}
    if output_root:
        config["output_root"] = output_root
    config_file = tmp_path / "config.yml"
    config_file.write_text(json.dumps(config), encoding="utf-8")  # JSON is valid YAML
    return config_file


def _rewrite_section(config_file, section):
    config_file.write_text(json.dumps({"export": [], "printables": section}), encoding="utf-8")


SECTION = {
    "title": "Example Part",
    "summary": "A test part",
    "tags": ["test", "freecad"],
    "license": "CC-BY-4.0",
    "description": "INSTRUCTIONS.md",
    "files": ["prints/*.3mf", "docs/*.pdf", "docs/bom.csv", "docs/images/*.png"],
}


class TestBuildPackage:
    def test_end_to_end_bundle(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION))

        archive = printables.build_package(config_file, tmp_path)

        staging = tmp_path / "printables" / "Example_Part"
        assert archive == tmp_path / "printables" / "Example_Part.zip"
        assert sorted(p.relative_to(staging).as_posix() for p in staging.rglob("*") if p.is_file()) == [
            "description.html",
            "description.txt",
            "files/bom.csv",
            "files/part.3mf",
            "files/part.pdf",
            "images/iso.png",
            "printables_metadata.json",
        ]
        metadata = json.loads((staging / "printables_metadata.json").read_text(encoding="utf-8"))
        assert metadata["title"] == "Example Part"
        assert metadata["summary"] == "A test part"
        assert metadata["tags"] == ["test", "freecad"]
        assert metadata["license"] == "CC-BY-4.0"
        assert metadata["files"] == ["files/part.3mf", "files/part.pdf", "files/bom.csv"]
        assert metadata["images"] == ["images/iso.png"]
        assert "<h1>Assembly</h1>" in (staging / "description.html").read_text(encoding="utf-8")
        with zipfile.ZipFile(archive) as zf:
            assert "printables_metadata.json" in zf.namelist()
            assert "files/part.3mf" in zf.namelist()

    def test_paths_resolve_under_output_root_from_config(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION, output_dir="upload"), output_root="generated")

        archive = printables.build_package(config_file, tmp_path)

        assert archive == tmp_path / "generated" / "upload" / "Example_Part.zip"

    def test_output_root_override_wins(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION), output_root="other")

        with pytest.raises(ValueError, match="matched no files"):
            printables.build_package(config_file, tmp_path, output_root=tmp_path / "missing")

    def test_rebuild_removes_stale_staging_files(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION))
        stale = tmp_path / "printables" / "Example_Part" / "files" / "old.stl"
        stale.parent.mkdir(parents=True)
        stale.write_bytes(b"old")
        (stale.parent.parent / "printables_metadata.json").write_text("{}", encoding="utf-8")

        printables.build_package(config_file, tmp_path)

        assert not stale.exists()

    def test_description_is_optional(self, tmp_path):
        section = {k: v for k, v in SECTION.items() if k != "description"}
        config_file = _project(tmp_path, section)

        printables.build_package(config_file, tmp_path)

        assert not (tmp_path / "printables" / "Example_Part" / "description.html").exists()

    @pytest.mark.parametrize(
        ("section", "message"),
        [
            (None, "printables"),
            ({"files": ["prints/*.3mf"]}, "title"),
            ({"title": "X"}, "files"),
            ({"title": "X", "files": "prints/*.3mf"}, "files"),
            (dict(SECTION, files=["prints/*.stl"]), "matched no files"),
            (dict(SECTION, description="MISSING.md"), "MISSING.md"),
            (dict(SECTION, files=["prints/*.3mf", "prints/part.3mf"]), "part.3mf"),
        ],
    )
    def test_invalid_config(self, tmp_path, section, message):
        config_file = _project(tmp_path, section)

        with pytest.raises(ValueError, match=message):
            printables.build_package(config_file, tmp_path)


class TestExportCliPrintables:
    def test_printables_flag_builds_package_and_skips_export(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION))
        with (
            patch.object(sys, "argv", ["export.py", str(config_file), "--printables", "--output-root", "gen"]),
            patch.object(export_cli.printables, "build_package") as mock_build,
            patch("export.subprocess.run") as mock_run,
            patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            export_cli.main()

        mock_build.assert_called_once()
        assert mock_build.call_args.args[0] == config_file.resolve()
        assert mock_build.call_args.kwargs["output_root"] == "gen"
        mock_run.assert_not_called()
        mock_exit.assert_called_once_with(0)

    def test_printables_error_exits_nonzero(self, tmp_path):
        config_file = _project(tmp_path, None)
        with (
            patch.object(sys, "argv", ["export.py", str(config_file), "--printables"]),
            patch("export.subprocess.run") as mock_run,
            patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            export_cli.main()

        mock_run.assert_not_called()
        mock_exit.assert_called_once_with(1)

    def test_no_config_file(self, tmp_path):
        with pytest.raises(ValueError, match="no config file"):
            printables.build_package(None, tmp_path)


class TestReviewFixes:
    """Regression tests for the PR #69 review findings."""

    @pytest.mark.parametrize("output_dir", ["/abs/dir", "../up", "a/../../up", ".", "a/..", None, 5])
    def test_rejects_unsafe_or_invalid_output_dir(self, tmp_path, output_dir):
        config_file = _project(tmp_path, dict(SECTION, output_dir=output_dir))

        with pytest.raises(ValueError, match="output_dir"):
            printables.build_package(config_file, tmp_path)

    def test_refuses_to_delete_foreign_folder(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION, title="src", output_dir="tools"))
        keep = tmp_path / "tools" / "src" / "keep.py"
        keep.parent.mkdir(parents=True)
        keep.write_text("code", encoding="utf-8")

        with pytest.raises(ValueError, match=re.escape(str(keep.parent))):
            printables.build_package(config_file, tmp_path)

        assert keep.read_text(encoding="utf-8") == "code"

    def test_refuses_to_overwrite_foreign_archive(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION, title="bom", output_dir="upload"))
        foreign = tmp_path / "upload" / "bom.zip"
        foreign.parent.mkdir()
        foreign.write_bytes(b"user data")

        with pytest.raises(ValueError, match="bom.zip"):
            printables.build_package(config_file, tmp_path)

        assert foreign.read_bytes() == b"user data"

    def test_package_does_not_feed_itself(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION, files=["**/*"]))

        printables.build_package(config_file, tmp_path)
        archive = printables.build_package(config_file, tmp_path)

        with zipfile.ZipFile(archive) as zf:
            names = zf.namelist()
        assert "files/Example_Part.zip" not in names
        assert "files/part.3mf" in names
        assert not any(name.startswith("files/printables_metadata") for name in names)

    def test_pattern_matching_only_own_output_counts_as_no_match(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION))
        printables.build_package(config_file, tmp_path)
        _rewrite_section(config_file, dict(SECTION, files=["printables/*.zip"]))

        with pytest.raises(ValueError, match="matched no files"):
            printables.build_package(config_file, tmp_path)

    @pytest.mark.parametrize("pattern", ["../*.txt", "docs/../../*", "/etc/*", 123])
    def test_rejects_unsafe_or_invalid_patterns(self, tmp_path, pattern):
        config_file = _project(tmp_path, dict(SECTION, files=[pattern]))

        with pytest.raises(ValueError, match="files"):
            printables.build_package(config_file, tmp_path)

    @pytest.mark.parametrize(("key", "value"), [("title", 123), ("description", 5)])
    def test_rejects_non_string_values(self, tmp_path, key, value):
        config_file = _project(tmp_path, dict(SECTION, **{key: value}))

        with pytest.raises(ValueError, match=key):
            printables.build_package(config_file, tmp_path)

    def test_yaml_date_in_metadata_is_written_as_string(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION))
        config_file.write_text(
            config_file.read_text(encoding="utf-8").replace('"summary"', '"published": 2026-01-01, "summary"'),
            encoding="utf-8",
        )

        printables.build_package(config_file, tmp_path)

        metadata = json.loads((tmp_path / "printables" / "Example_Part" / "printables_metadata.json").read_text())
        assert metadata["published"] == "2026-01-01"

    def test_invalid_config_keeps_previous_package(self, tmp_path):
        config_file = _project(tmp_path, dict(SECTION))
        archive = printables.build_package(config_file, tmp_path)
        _rewrite_section(config_file, dict(SECTION, files=[123]))

        with pytest.raises(ValueError):
            printables.build_package(config_file, tmp_path)

        assert archive.exists()
        assert (tmp_path / "printables" / "Example_Part" / "printables_metadata.json").exists()

    @pytest.mark.parametrize("key", ["images", "description_html", "description_text"])
    def test_rejects_user_keys_that_collide_with_generated_keys(self, tmp_path, key):
        config_file = _project(tmp_path, dict(SECTION, **{key: "mine"}))

        with pytest.raises(ValueError, match=key):
            printables.build_package(config_file, tmp_path)

    def test_star_inside_words_is_not_emphasis(self):
        md = "Use M3*8 screws and M4*10 bolts."

        assert printables.markdown_to_html(md) == "<p>Use M3*8 screws and M4*10 bolts.</p>\n"
        assert printables.markdown_to_text(md) == "Use M3*8 screws and M4*10 bolts.\n"

    def test_no_markup_inside_inline_code(self):
        md = "Run `a*b*c **x**` now"

        assert printables.markdown_to_html(md) == "<p>Run <code>a*b*c **x**</code> now</p>\n"
        assert printables.markdown_to_text(md) == "Run a*b*c **x** now\n"

    def test_fenced_code_block_is_verbatim(self):
        md = "Intro\n\n```\n# not a heading\n- not a list\n\n  a < b\n```\nAfter"

        html_out = printables.markdown_to_html(md)
        text_out = printables.markdown_to_text(md)

        assert "<pre><code># not a heading\n- not a list\n\n  a &lt; b</code></pre>" in html_out
        assert "<h1>" not in html_out and "<ul>" not in html_out
        assert "<p>After</p>" in html_out
        assert "# not a heading\n- not a list\n\n  a < b\nAfter" in text_out
        assert "```" not in text_out


class TestExportCliPrintablesConflicts:
    @pytest.mark.parametrize(
        "flag", [["--dry-run"], ["--name", "x"], ["--list-exports"], ["--gui-only"], ["--screenshots-only"]]
    )
    def test_printables_rejects_export_mode_flags(self, flag):
        with (
            patch.object(sys, "argv", ["export.py", "--printables", *flag]),
            patch("sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            export_cli.parse_args()

        mock_exit.assert_called_once_with(2)

    def test_printables_module_comes_from_same_folder_as_export(self):
        assert Path(export_cli.printables.__file__).parent == Path(export_cli.__file__).parent

    def test_package_import_uses_relative_sibling(self):
        import importlib

        module = importlib.import_module("tools.export")
        assert Path(module.printables.__file__).parent == Path(module.__file__).parent
