#!/usr/bin/env python3
"""Unit tests for tools/printables.py (Printables upload package, preparation only)."""

import json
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
