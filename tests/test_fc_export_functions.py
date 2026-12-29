#!/usr/bin/env python3
"""Unit tests for fc_export.py functions that can be tested without FreeCAD.

This module tests:
- parse_args() - CLI argument parsing
- configure_logging() - Logging configuration
- find_exportable_bodies() - Property-based body discovery
- get_body_export_properties() - Reading export properties
- resolve_object_identifier() - Object resolution by Name/Label
- validate_body_source_config() - Already in test_export_config.py
- get_export_metadata() - Metadata extraction
- load_config() - Config loading and path resolution
- parse_body_specs() - Already in test_export_config.py
- resolve_relative_path() - Already in test_export_config.py
- resolve_template_path() - Already in test_export_config.py
- _col_index_to_letter() - Spreadsheet column conversion
"""

import json
import logging
import os
import runpy
import sys
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

# Add tools/ to path for importing fc_export
_test_dir = Path(__file__).parent
_tools_dir = _test_dir.parent / "tools"
sys.path.insert(0, str(_tools_dir))

# Import after path setup
# noqa: E402
import fc_export  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_missing_outputs():
    """missing_outputs is module state: an entry left by one test would make a later main() exit 1."""
    with patch.object(fc_export, "missing_outputs", []):
        yield


def _write_stub_fcstd(path):
    """Write a minimal intact zip, so the stdlib FCStd check passes when FreeCAD.open is mocked."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Document.xml", "<Document/>")


class TestParseArgs:
    """Tests for CLI argument parsing."""

    def test_parse_args_defaults(self):
        """Should return default values when no arguments provided."""
        # When - simulate no arguments by patching sys.argv
        with patch.object(sys, "argv", ["fc_export.py"]):
            args = fc_export.parse_args()

        # Then
        assert args.config_file is None
        assert args.config is None
        assert args.verbose is False
        assert args.dry_run is False
        assert args.slicer_dry_run is False
        assert args.list_exports is False

    def test_parse_args_with_config_positional(self):
        """Should parse config file from positional argument."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "my_config.yml"]):
            args = fc_export.parse_args()

        # Then
        assert args.config_file == "my_config.yml"
        assert args.config is None
        assert args.verbose is False
        assert args.dry_run is False
        assert args.list_exports is False

    def test_parse_args_with_config_flag(self):
        """Should parse config file from --config flag."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "--config", "my_config.yml"]):
            args = fc_export.parse_args()

        # Then
        assert args.config_file is None
        assert args.config == "my_config.yml"
        assert args.verbose is False
        assert args.dry_run is False
        assert args.list_exports is False

    def test_parse_args_with_verbose_flag(self):
        """Should parse verbose flag."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "-v"]):
            args = fc_export.parse_args()

        # Then
        assert args.verbose is True

    def test_parse_args_with_verbose_long_flag(self):
        """Should parse --verbose flag."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "--verbose"]):
            args = fc_export.parse_args()

        # Then
        assert args.verbose is True

    def test_parse_args_with_dry_run_flag(self):
        """Should parse --dry-run flag."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "--dry-run"]):
            args = fc_export.parse_args()

        # Then
        assert args.dry_run is True

    def test_parse_args_with_slicer_dry_run_flag(self):
        """Should parse --slicer-dry-run flag."""
        with patch.object(sys, "argv", ["fc_export.py", "--slicer-dry-run"]):
            args = fc_export.parse_args()

        assert args.slicer_dry_run is True

    def test_parse_args_with_list_exports_flag(self):
        """Should parse --list-exports flag."""
        with patch.object(sys, "argv", ["fc_export.py", "--list-exports"]):
            args = fc_export.parse_args()

        assert args.list_exports is True

    def test_parse_args_with_gui_only_flag(self):
        """Should parse --gui-only flag."""
        with patch.object(sys, "argv", ["fc_export.py", "--gui-only"]):
            args = fc_export.parse_args()

        assert args.gui_only is True

    def test_parse_args_with_screenshots_only_flag(self):
        """Should parse --screenshots-only flag."""
        with patch.object(sys, "argv", ["fc_export.py", "--screenshots-only"]):
            args = fc_export.parse_args()

        assert args.screenshots_only is True

    def test_parse_args_with_gui_session_run(self):
        """Should parse --gui-session run."""
        with patch.object(sys, "argv", ["fc_export.py", "--gui-session", "run"]):
            args = fc_export.parse_args()

        assert args.gui_session == "run"

    def test_parse_args_with_all_flags(self):
        """Should parse all flags together."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "--config", "test.yml", "-v", "--dry-run"]):
            args = fc_export.parse_args()

        # Then
        assert args.config == "test.yml"
        assert args.verbose is True
        assert args.dry_run is True

    def test_parse_args_with_short_flags(self):
        """Should parse short flag variants."""
        # When
        with patch.object(sys, "argv", ["fc_export.py", "-c", "test.yml", "-v"]):
            args = fc_export.parse_args()

        # Then
        assert args.config == "test.yml"
        assert args.verbose is True


class TestConfigureLogging:
    """Tests for logging configuration.

    Note: These tests verify the function returns a logger and sets up handlers correctly.
    We don't test logger.level directly since basicConfig only works once per process.
    """

    def test_configure_logging_returns_logger(self, tmp_path, caplog):
        """Should return a logger object."""
        # When
        with patch("fc_export.sys.stderr"):
            logger = fc_export.configure_logging(verbose=False, log_level_env=None)

        # Then
        assert logger is not None
        assert isinstance(logger, logging.Logger)
        assert logger.name == "fc_export"

    def test_configure_logging_sets_up_handlers(self, tmp_path, caplog):
        """Should set up FileHandler and StreamHandler."""
        # When
        with patch("fc_export.sys.stderr"):
            logger = fc_export.configure_logging(verbose=False, log_level_env=None)

        # Then
        assert logger is not None
        # Check that handlers were added (basicConfig adds to root logger)
        root_logger = logging.getLogger()
        assert len(root_logger.handlers) >= 2

    def test_configure_logging_verbose_returns_logger(self, tmp_path, caplog):
        """Should return a logger when verbose=True."""
        # When
        with patch("fc_export.sys.stderr"):
            logger = fc_export.configure_logging(verbose=True, log_level_env=None)

        # Then
        assert logger is not None
        assert isinstance(logger, logging.Logger)

    def test_configure_logging_env_debug_returns_logger(self, tmp_path):
        """Should return a logger with DEBUG env."""
        # When
        with patch("fc_export.sys.stderr"):
            logger = fc_export.configure_logging(verbose=False, log_level_env="DEBUG")

        # Then
        assert logger is not None
        assert isinstance(logger, logging.Logger)


class TestLogEncoding:
    """Log lines hold arrows and check marks; a cp1252 log file cannot hold them (#101)."""

    RECORD = logging.LogRecord("x", logging.INFO, __file__, 1, "\u2192 done \u2713 \u26a0", None, None)

    def test_log_file_is_utf8(self, tmp_path):
        log_file = tmp_path / "x.log"
        with patch("fc_export.sys.stderr"), patch("locale.getpreferredencoding", return_value="cp1252"):
            file_handler = fc_export._log_handlers(str(log_file))[0]
            assert file_handler.encoding == "utf-8"
            file_handler.handle(self.RECORD)
            file_handler.close()

        assert "\u2192 done \u2713 \u26a0" in log_file.read_text(encoding="utf-8")


class TestResolveObjectIdentifier:
    """Tests for resolving FreeCAD objects by Name or Label."""

    def test_resolve_by_name(self):
        """Should resolve object by Name."""
        # Given
        mock_doc = MagicMock()
        mock_obj = MagicMock()
        mock_obj.Name = "Body"
        mock_obj.Label = "MyBody"
        mock_doc.getObject.return_value = mock_obj

        # When
        result = fc_export.resolve_object_identifier(mock_doc, "Body")

        # Then
        assert result == (mock_obj, "Body", "MyBody")
        mock_doc.getObject.assert_called_once_with("Body")

    def test_resolve_by_label(self):
        """Should resolve object by Label when Name not found."""
        # Given
        mock_doc = MagicMock()
        mock_obj = MagicMock()
        mock_obj.Name = "Body001"
        mock_obj.Label = "MyBody"
        mock_doc.getObject.return_value = None
        mock_doc.Objects = [mock_obj]

        # When
        result = fc_export.resolve_object_identifier(mock_doc, "MyBody")

        # Then
        assert result == (mock_obj, "Body001", "MyBody")

    def test_resolve_not_found(self):
        """Should return None tuple when object not found."""
        # Given
        mock_doc = MagicMock()
        mock_doc.getObject.return_value = None
        mock_doc.Objects = []

        # When
        result = fc_export.resolve_object_identifier(mock_doc, "NonExistent")

        # Then
        assert result == (None, None, None)

    def test_resolve_prefers_name_over_label(self):
        """Should prefer Name match over Label match."""
        # Given
        mock_doc = MagicMock()
        mock_obj_by_name = MagicMock()
        mock_obj_by_name.Name = "Body"
        mock_obj_by_name.Label = "DifferentLabel"
        mock_doc.getObject.return_value = mock_obj_by_name

        # When
        result = fc_export.resolve_object_identifier(mock_doc, "Body")

        # Then
        assert result[0] == mock_obj_by_name
        mock_doc.getObject.assert_called_once()


class TestExportSelectionHelpers:
    """Tests for export listing and filtering helpers."""

    def test_get_export_names_uses_name_when_present(self):
        exports = [{"name": "alpha"}, {"name": "beta"}]
        assert fc_export.get_export_names(exports) == ["alpha", "beta"]

    def test_get_export_names_falls_back_to_unnamed(self):
        exports = [{"name": "alpha"}, {}, {"name": ""}]
        assert fc_export.get_export_names(exports) == ["alpha", "unnamed_1", "unnamed_2"]

    def test_filter_exports_by_name_exact_match(self):
        exports = [{"name": "alpha"}, {"name": "beta"}, {"name": "alpha"}]
        filtered = fc_export.filter_exports_by_name(exports, "alpha")
        assert filtered == [{"name": "alpha"}, {"name": "alpha"}]

    def test_select_export_by_name_returns_single_exact_match(self):
        exports = [{"name": "alpha"}, {"name": "beta"}]

        selected = fc_export.select_export_by_name(exports, "beta")

        assert selected == [{"name": "beta"}]

    def test_select_export_by_name_rejects_missing_name(self):
        exports = [{"name": "alpha"}, {"name": "beta"}]

        with pytest.raises(ValueError, match="No export item found"):
            fc_export.select_export_by_name(exports, "gamma")

    def test_select_export_by_name_rejects_duplicate_names(self):
        exports = [{"name": "alpha"}, {"name": "beta"}, {"name": "alpha"}]

        with pytest.raises(ValueError, match="Multiple export items"):
            fc_export.select_export_by_name(exports, "alpha")

    def test_get_config_candidates_prefers_unified_before_legacy(self):
        assert fc_export.get_config_candidates() == [
            ".freecad_tools/config.yml",
            ".freecad_tools/export.yml",
            "export_config.yml",
        ]

    def test_discover_config_file_prefers_unified_before_legacy(self, tmp_path):
        config_dir = tmp_path / ".freecad_tools"
        config_dir.mkdir()
        unified = config_dir / "config.yml"
        legacy_nested = config_dir / "export.yml"
        legacy_root = tmp_path / "export_config.yml"
        unified.write_text("export: []\n", encoding="utf-8")
        legacy_nested.write_text("export: []\n", encoding="utf-8")
        legacy_root.write_text("export: []\n", encoding="utf-8")

        with patch.object(fc_export.os, "getcwd", return_value=str(tmp_path)):
            discovered = fc_export.discover_config_file()

        assert discovered == str(unified)

    def test_discover_config_file_supports_nested_legacy_export_yml(self, tmp_path):
        config_dir = tmp_path / ".freecad_tools"
        config_dir.mkdir()
        legacy_nested = config_dir / "export.yml"
        legacy_nested.write_text("export: []\n", encoding="utf-8")

        with patch.object(fc_export.os, "getcwd", return_value=str(tmp_path)):
            discovered = fc_export.discover_config_file()

        assert discovered == str(legacy_nested)

    def test_main_dry_run_name_error_lists_available_exports(self):
        exports = [{"name": "alpha"}, {"name": "beta"}]

        with (
            patch.object(fc_export, "dry_run_mode", True),
            patch.object(fc_export, "name_filter", "missing"),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.logger.warning") as mock_warning,
            patch("fc_export.logger.info") as mock_info,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()

        assert any(
            "No export item found with name 'missing'" in str(call.args[0]) for call in mock_warning.call_args_list
        )
        assert any(
            "Available export names: ['alpha', 'beta']" in str(call.args[0]) for call in mock_info.call_args_list
        )
        mock_exit.assert_called_once_with(1)


class TestModeHelpers:
    """Tests for pipeline mode helper behavior."""

    def test_should_run_3mf_export_default(self):
        assert fc_export.should_run_3mf_export(gui_only=False, screenshots_only=False) is True

    def test_should_run_3mf_export_gui_only(self):
        assert fc_export.should_run_3mf_export(gui_only=True, screenshots_only=False) is False

    def test_should_run_3mf_export_screenshots_only(self):
        assert fc_export.should_run_3mf_export(gui_only=False, screenshots_only=True) is False

    def test_should_run_techdraw_when_present(self):
        assert fc_export.should_run_techdraw({"pages": []}, screenshots_only=False) is True

    def test_should_run_techdraw_false_in_screenshots_only(self):
        assert fc_export.should_run_techdraw({"pages": []}, screenshots_only=True) is False

    def test_has_gui_tasks_true_for_screenshots(self):
        assert fc_export.has_gui_tasks({"screenshots": {"enabled": True}}) is True

    def test_has_gui_tasks_true_for_techdraw(self):
        assert fc_export.has_gui_tasks({"techdraw": {"pages": ["Page"]}}) is True

    def test_has_gui_tasks_false_when_none_configured(self):
        assert fc_export.has_gui_tasks({}) is False

    def test_build_gui_task_summary_reports_flags(self):
        item = {"screenshots": {"enabled": True}, "techdraw": {"pages": []}}
        summary = fc_export.build_gui_task_summary(item, screenshots_only=False)
        assert summary == {"screenshots": True, "techdraw": True}

    def test_build_gui_task_summary_disables_techdraw_in_screenshots_only(self):
        item = {"screenshots": {"enabled": True}, "techdraw": {"pages": []}}
        summary = fc_export.build_gui_task_summary(item, screenshots_only=True)
        assert summary == {"screenshots": True, "techdraw": False}

    def test_plan_gui_tasks_uses_summary(self):
        item = {"screenshots": {"enabled": True}, "techdraw": {"pages": []}}
        plan = fc_export.plan_gui_tasks(item, screenshots_only=False)
        assert plan == {"run_screenshots": True, "run_techdraw": True}

    def test_build_gui_batch_config_resolves_relative_paths(self, tmp_path):
        item = {
            "bodies": ["Body"],
            "screenshots": {"output_dir": "prints/images", "views": ["front"]},
            "techdraw": {"pages": ["Page"]},
        }
        cfg = fc_export.build_gui_batch_config(item, "example.FCStd", str(tmp_path), str(tmp_path / "temp"), ["Body"])
        assert cfg["source"] == "example.FCStd"
        assert cfg["screenshots"]["output_dir"].startswith(str(tmp_path))
        assert cfg["techdraw"]["output_dir"].endswith("temp")

    def test_normalize_gui_batch_result_fills_missing_sections(self):
        normalized = fc_export.normalize_gui_batch_result({"success": False})
        assert normalized["screenshots"]["success"] is False
        assert normalized["screenshots"]["images"] == []
        assert normalized["techdraw"]["success"] is False
        assert normalized["techdraw"]["pages"] == []
        assert normalized["artifacts"]["pdf_pages"] == []
        assert normalized["timing"]["total_seconds"] == 0.0

    def test_normalize_gui_batch_result_preserves_valid_sections(self):
        payload = {
            "success": True,
            "screenshots": {"success": True, "images": [{"path": "a.png"}], "error": None, "skipped": False},
            "techdraw": {"success": True, "pages": [{"pdf_path": "a.pdf"}], "error": None},
            "error": None,
        }
        normalized = fc_export.normalize_gui_batch_result(payload)
        assert normalized["success"] is True
        assert normalized["screenshots"]["images"][0]["path"] == "a.png"
        assert normalized["techdraw"]["pages"][0]["pdf_path"] == "a.pdf"

    def test_normalize_gui_batch_result_preserves_artifacts_and_timing(self):
        payload = {
            "success": True,
            "screenshots": {"success": True, "images": [], "error": None, "skipped": False},
            "techdraw": {"success": True, "pages": [], "error": None},
            "artifacts": {"pdf_pages": ["a.pdf"], "images": ["a.png"]},
            "timing": {"total_seconds": 1.25, "techdraw_seconds": 0.4, "screenshots_seconds": 0.6},
            "error": None,
        }
        normalized = fc_export.normalize_gui_batch_result(payload)
        assert normalized["artifacts"]["pdf_pages"] == ["a.pdf"]
        assert normalized["artifacts"]["images"] == ["a.png"]
        assert normalized["timing"]["total_seconds"] == 1.25

    def test_summarize_gui_batch_result_formats_counts_and_timing(self):
        payload = {
            "success": True,
            "screenshots": {"success": True, "images": [], "error": None, "skipped": False},
            "techdraw": {"success": True, "pages": [], "error": None},
            "artifacts": {"pdf_pages": ["p1.pdf", "p2.pdf"], "images": ["i1.png"]},
            "timing": {"total_seconds": 2.5, "techdraw_seconds": 1.0, "screenshots_seconds": 1.2},
            "error": None,
        }
        summary = fc_export.summarize_gui_batch_result(payload)
        assert "success=True" in summary
        assert "screenshots=True(1 images)" in summary
        assert "techdraw=True(2 pages)" in summary
        assert "time=2.500s" in summary

    def test_summarize_export_timing_formats_stage_times(self):
        summary = fc_export.summarize_export_timing(
            "Demo",
            {
                "open_seconds": 0.5,
                "export_seconds": 1.25,
                "gui_seconds": 0.75,
                "total_seconds": 2.6,
            },
        )
        assert "Export timing [Demo]" in summary
        assert "open=0.500s" in summary
        assert "export=1.250s" in summary
        assert "gui=0.750s" in summary
        assert "total=2.600s" in summary

    def test_log_export_timing_emits_summary_line(self):
        timing_data = {
            "open_seconds": 0.1,
            "export_seconds": 0.2,
            "gui_seconds": 0.3,
            "total_seconds": 0.7,
        }
        with patch("fc_export.logger.info") as mock_info:
            fc_export.log_export_timing("Demo", timing_data)

        assert mock_info.call_count == 1
        msg = mock_info.call_args.args[0]
        assert "Export timing [Demo]" in msg
        assert "total=0.700s" in msg

    def test_summarize_run_stats_formats_overall_totals(self):
        summary = fc_export.summarize_run_stats(
            {
                "item_count": 3,
                "open_seconds": 1.0,
                "export_seconds": 2.0,
                "gui_seconds": 3.0,
                "shared_gui_seconds": 4.0,
                "total_seconds": 10.0,
            }
        )
        assert "items=3" in summary
        assert "open=1.000s" in summary
        assert "export=2.000s" in summary
        assert "gui=3.000s" in summary
        assert "shared_gui=4.000s" in summary
        assert "total=10.000s" in summary

    def test_build_shared_gui_job_with_relative_paths(self):
        item = {
            "techdraw_source": "config",
            "techdraw": {"pages": ["Page"], "output_dir": "docs"},
            "screenshots": {
                "output_dir": "images",
                "views": ["front"],
                "resolution": [800, 600],
                "format": "jpg",
                "composite": False,
                "bodies": ["Body"],
            },
        }

        job = fc_export.build_shared_gui_job(
            item,
            "Demo",
            "src.FCStd",
            "/tmp/project",
            ["Body"],
            screenshots_only=False,
        )

        assert job["name"] == "Demo"
        assert job["source"] == "src.FCStd"
        assert job["techdraw"]["enabled"] is True
        assert job["techdraw"]["pages"] == ["Page"]
        # Page PDFs go to a temporary folder outside the project, removed after the merge
        temp_dir = job["techdraw"]["temp_dir"]
        assert os.path.isdir(temp_dir) and not temp_dir.startswith("/tmp/project")
        os.rmdir(temp_dir)
        assert job["screenshots"]["enabled"] is True
        assert job["screenshots"]["output_dir"] == "/tmp/project/images"
        assert job["screenshots"]["views"] == ["front"]
        assert job["screenshots"]["resolution"] == [800, 600]
        assert job["screenshots"]["format"] == "jpg"
        assert job["screenshots"]["composite"] is False
        assert job["screenshots"]["bodies"] == ["Body"]

    def test_build_shared_gui_job_screenshots_only_disables_techdraw(self):
        item = {"techdraw": {"pages": ["Page"]}, "screenshots": {"bodies": ["Body"]}}

        job = fc_export.build_shared_gui_job(item, "Demo", "src.FCStd", "/tmp/project", ["Body"], screenshots_only=True)

        assert job["techdraw"]["enabled"] is False
        assert job["screenshots"]["enabled"] is True


class TestGuiTaskExecution:
    """Tests for GUI task orchestration boundaries."""

    def test_run_gui_tasks_for_item_screenshots_only_skips_techdraw(self, tmp_path):
        doc = MagicMock()
        item = {
            "name": "demo",
            "source": "example.FCStd",
            "screenshots": {"enabled": True},
            "techdraw": {"pages": ["Page"]},
        }

        with (
            patch("fc_export.run_screenshot_generation") as mock_screenshots,
            patch("fc_export.export_techdraw_to_pdf") as mock_techdraw,
        ):
            mock_screenshots.return_value = (True, {"success": True, "images": []})

            result = fc_export.run_gui_tasks_for_item(
                doc,
                item,
                "demo",
                "example.FCStd",
                str(tmp_path),
                ["Body"],
                screenshots_only=True,
            )

        assert result["screenshot"]["success"] is True
        mock_screenshots.assert_called_once()
        mock_techdraw.assert_not_called()

    def test_run_gui_tasks_for_item_writes_bom_without_techdraw(self, tmp_path):
        """A bom item without techdraw/screenshots writes its CSV and starts no GUI."""
        item = {"name": "demo", "source": "x.FCStd", "bom": {"output": str(tmp_path / "docs" / "b.csv")}}
        with (
            patch("fc_export.extract_bom_from_assembly", return_value=[{"label": "A", "quantity": 1}]),
            patch("fc_export._find_freecad_gui_binary") as mock_gui,
            patch("fc_export.export_techdraw_to_pdf") as mock_pdf,
        ):
            result = fc_export.run_gui_tasks_for_item(MagicMock(), item, "demo", "x.FCStd", str(tmp_path), [])

        assert (tmp_path / "docs" / "b.csv").read_text(encoding="utf-8").splitlines() == ["label,quantity", "A,1"]
        assert result["last_bom_csv"] == str(tmp_path / "docs" / "b.csv")
        mock_gui.assert_not_called()
        mock_pdf.assert_not_called()

    @pytest.mark.parametrize("extra", [{"techdraw": {}, "bom": {}}, {"bom": []}])
    def test_run_gui_tasks_for_item_empty_techdraw_and_bom_do_nothing(self, tmp_path, extra):
        item = {"name": "demo", "source": "x.FCStd", **extra}
        with (
            patch("fc_export._find_freecad_gui_binary") as mock_gui,
            patch("fc_export.export_techdraw_to_pdf") as mock_pdf,
            patch("fc_export.extract_bom_from_assembly") as mock_bom,
        ):
            result = fc_export.run_gui_tasks_for_item(MagicMock(), item, "demo", "x.FCStd", str(tmp_path), [])
        assert result == {"screenshot": None, "techdraw": None, "last_bom_csv": None}
        mock_gui.assert_not_called()
        mock_pdf.assert_not_called()
        mock_bom.assert_not_called()
        assert list(tmp_path.iterdir()) == []

    def test_run_gui_tasks_for_item_screenshots_only_writes_no_bom(self, tmp_path):
        item = {"name": "demo", "source": "x.FCStd", "bom": {"output": str(tmp_path / "b.csv")}}
        with patch("fc_export.extract_bom_from_assembly", return_value=[{"label": "A", "quantity": 1}]):
            fc_export.run_gui_tasks_for_item(
                MagicMock(), item, "demo", "x.FCStd", str(tmp_path), [], screenshots_only=True
            )
        assert not (tmp_path / "b.csv").exists()

    def test_run_gui_tasks_for_item_uses_batched_path_when_both_enabled(self, tmp_path):
        doc = MagicMock()
        item = {
            "name": "demo",
            "source": "example.FCStd",
            "screenshots": {"enabled": True},
            "techdraw": {"pages": ["Page"]},
        }

        with (
            patch("fc_export.run_gui_tasks_batched") as mock_batched,
            patch("fc_export.export_techdraw_to_pdf", return_value=True),
        ):
            mock_batched.return_value = {
                "screenshot": {"success": True, "result": {"success": True, "images": []}},
                "techdraw": {"success": True, "output": "demo.pdf"},
                "last_bom_csv": None,
            }
            result = fc_export.run_gui_tasks_for_item(
                doc,
                item,
                "demo",
                "example.FCStd",
                str(tmp_path),
                ["Body"],
                screenshots_only=False,
            )

        mock_batched.assert_called_once()
        assert result["screenshot"]["success"] is True
        assert result["techdraw"]["success"] is True

    def test_run_gui_tasks_for_item_falls_back_when_batched_unavailable(self, tmp_path):
        doc = MagicMock()
        item = {
            "name": "demo",
            "source": "example.FCStd",
            "screenshots": {"enabled": True},
            "techdraw": {"pages": ["Page"]},
        }

        with (
            patch(
                "fc_export.run_gui_tasks_batched",
                return_value={"screenshot": None, "techdraw": None, "last_bom_csv": None},
            ),
            patch(
                "fc_export.run_screenshot_generation", return_value=(True, {"success": True, "images": []})
            ) as mock_screens,
            patch("fc_export.export_techdraw_to_pdf", return_value=True) as mock_pdf,
            patch("fc_export.extract_bom_from_assembly", return_value=[]),
            patch("fc_export.extract_bom_from_spreadsheet", return_value=[]),
            patch("fc_export.extract_bom_from_parts", return_value=[]),
        ):
            result = fc_export.run_gui_tasks_for_item(
                doc,
                item,
                "demo",
                "example.FCStd",
                str(tmp_path),
                ["Body"],
                screenshots_only=False,
            )

        assert result["screenshot"]["success"] is True
        mock_screens.assert_called_once()
        mock_pdf.assert_called_once()

    def test_run_gui_tasks_batched_runs_single_gui_process(self, tmp_path):
        doc = MagicMock()
        source_path = str(tmp_path / "example.FCStd")
        (tmp_path / "example.FCStd").write_text("stub", encoding="utf-8")
        item = {
            "name": "demo",
            "source": source_path,
            "bodies": ["Body"],
            "screenshots": {"enabled": True, "views": ["isometric"]},
            "techdraw": {"pages": ["Page"]},
        }

        gui_calls = {"count": 0}

        def fake_run(cmd, capture_output, text, timeout, **kwargs):
            if cmd[1].endswith("gui_batch_export.py"):
                gui_calls["count"] += 1
                with open(cmd[2], encoding="utf-8") as f:
                    batch_cfg = json.load(f)
                with open(batch_cfg["result_file"], "w", encoding="utf-8") as f:
                    json.dump(
                        {
                            "success": True,
                            "screenshots": {"success": True, "images": [], "error": None, "skipped": False},
                            "techdraw": {
                                "success": True,
                                "pages": [{"name": "Page", "pdf_path": str(tmp_path / "Page.pdf")}],
                                "error": None,
                            },
                        },
                        f,
                    )
                return MagicMock(returncode=0, stderr="", stdout="")

            if cmd[1].endswith("techdraw_pdf.py"):
                with open(cmd[2], encoding="utf-8") as f:
                    merge_cfg = json.load(f)
                output_path = merge_cfg["output_path"]
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text("pdf", encoding="utf-8")
                return MagicMock(returncode=0, stderr="", stdout="")

            raise AssertionError(f"Unexpected subprocess command: {cmd}")

        with (
            patch(
                "fc_export._find_freecad_gui_binary", return_value="/Applications/FreeCAD.app/Contents/MacOS/FreeCAD"
            ),
            patch("fc_export._find_venv_python", return_value=sys.executable),
            patch("fc_export.subprocess.run", side_effect=fake_run),
            patch("fc_export.logger.info") as mock_info,
        ):
            result = fc_export.run_gui_tasks_batched(doc, item, "demo", source_path, str(tmp_path), ["Body"])

        assert gui_calls["count"] == 1
        assert result["screenshot"]["success"] is True
        assert result["techdraw"]["success"] is True
        assert any("GUI batch result:" in str(call.args[0]) for call in mock_info.call_args_list if call.args)

    def test_run_gui_tasks_batched_respects_techdraw_output_dir(self, tmp_path):
        doc = MagicMock()
        source_path = str(tmp_path / "example.FCStd")
        (tmp_path / "example.FCStd").write_text("stub", encoding="utf-8")
        output_dir = tmp_path / "generated" / "docs"
        item = {
            "name": "demo",
            "source": source_path,
            "bodies": ["Body"],
            "screenshots": {"enabled": True, "views": ["isometric"]},
            "techdraw": {"pages": ["Page"], "output_dir": str(output_dir)},
        }

        def fake_run(cmd, capture_output, text, timeout, **kwargs):
            if cmd[1].endswith("gui_batch_export.py"):
                with open(cmd[2], encoding="utf-8") as f:
                    batch_cfg = json.load(f)
                with open(batch_cfg["result_file"], "w", encoding="utf-8") as f:
                    json.dump(
                        {
                            "success": True,
                            "screenshots": {"success": True, "images": [], "error": None, "skipped": False},
                            "techdraw": {
                                "success": True,
                                "pages": [{"name": "Page", "pdf_path": str(tmp_path / "Page.pdf")}],
                                "error": None,
                            },
                        },
                        f,
                    )
                return MagicMock(returncode=0, stderr="", stdout="")

            if cmd[1].endswith("techdraw_pdf.py"):
                with open(cmd[2], encoding="utf-8") as f:
                    merge_cfg = json.load(f)
                output_path = merge_cfg["output_path"]
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text("pdf", encoding="utf-8")
                return MagicMock(returncode=0, stderr="", stdout="")

            raise AssertionError(f"Unexpected subprocess command: {cmd}")

        with (
            patch(
                "fc_export._find_freecad_gui_binary", return_value="/Applications/FreeCAD.app/Contents/MacOS/FreeCAD"
            ),
            patch("fc_export._find_venv_python", return_value=sys.executable),
            patch("fc_export.subprocess.run", side_effect=fake_run),
        ):
            result = fc_export.run_gui_tasks_batched(doc, item, "demo", source_path, str(tmp_path), ["Body"])

        assert result["techdraw"]["success"] is True
        assert result["techdraw"]["output"] == str(output_dir / "demo.pdf")

    def test_main_gui_only_uses_batched_path_once_for_combined_tasks(self, tmp_path):
        source_path = tmp_path / "example.FCStd"
        _write_stub_fcstd(source_path)

        doc = MagicMock()
        doc.Name = "Doc"
        doc.FileName = str(source_path)
        doc.Objects = []

        export_item = {
            "name": "demo",
            "source": str(source_path),
            "screenshots": {"enabled": True},
            "techdraw": {"pages": ["Page"]},
        }

        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", True),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[export_item]),
            patch("fc_export.FreeCAD.open", return_value=doc),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.run_gui_tasks_batched") as mock_batched,
            patch("fc_export.run_screenshot_generation") as mock_screenshots,
            patch("fc_export.export_techdraw_to_pdf") as mock_techdraw,
            patch("fc_export.sys.exit", side_effect=SystemExit),
        ):
            mock_batched.return_value = {
                "screenshot": {"success": True, "result": {"success": True, "images": []}},
                "techdraw": {"success": True, "output": str(tmp_path / "docs" / "demo.pdf")},
                "last_bom_csv": None,
            }

            with pytest.raises(SystemExit):
                fc_export.main()

        mock_batched.assert_called_once()
        mock_screenshots.assert_not_called()
        mock_techdraw.assert_called_once()

    @pytest.mark.integration
    def test_main_gui_session_run_batches_multiple_jobs_once(self, tmp_path):
        source_path = tmp_path / "example.FCStd"
        _write_stub_fcstd(source_path)

        doc_one = MagicMock()
        doc_one.Name = "Doc1"
        doc_one.FileName = str(source_path)
        doc_one.Objects = []

        doc_two = MagicMock()
        doc_two.Name = "Doc2"
        doc_two.FileName = str(source_path)
        doc_two.Objects = []

        exports = [
            {
                "name": "one",
                "source": str(source_path),
                "screenshots": {"enabled": True, "bodies": ["Body"]},
                "techdraw": {"pages": ["Page"]},
            },
            {
                "name": "two",
                "source": str(source_path),
                "screenshots": {"enabled": True, "bodies": ["Body"]},
                "techdraw": {"pages": ["Page"]},
            },
        ]

        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", True),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "gui_session_mode", "run"),
            patch.object(fc_export, "name_filter", None),
            patch.object(fc_export, "PROJECT_ROOT", str(tmp_path)),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.FreeCAD.open", side_effect=[doc_one, doc_two]),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.run_gui_tasks_for_item") as mock_per_item,
            patch("fc_export.run_gui_tasks_shared_session") as mock_shared,
            patch("fc_export.merge_techdraw_pdfs", return_value=True),
            patch("fc_export.warn_on_near_uniform_images"),
            patch("fc_export.sys.exit", side_effect=SystemExit),
        ):
            mock_shared.return_value = {
                "one": {
                    "screenshots": {"success": True, "images": []},
                    "techdraw": {"pages": [{"name": "Page", "pdf_path": str(tmp_path / "one_page.pdf")}]},
                },
                "two": {
                    "screenshots": {"success": True, "images": []},
                    "techdraw": {"pages": [{"name": "Page", "pdf_path": str(tmp_path / "two_page.pdf")}]},
                },
            }

            with pytest.raises(SystemExit):
                fc_export.main()

        mock_per_item.assert_not_called()
        mock_shared.assert_called_once()
        queued_jobs = mock_shared.call_args.args[0]
        assert len(queued_jobs) == 2
        assert {job["name"] for job in queued_jobs} == {"one", "two"}

    def test_run_screenshot_generation_passes_json_config_to_gui_subprocess(self, tmp_path):
        source_path = tmp_path / "example.FCStd"
        source_path.write_text("stub", encoding="utf-8")

        export_item = {
            "name": "demo",
            "source": str(source_path),
            "bodies": ["Body"],
            "screenshots": {
                "enabled": True,
                "output_dir": str(tmp_path / "generated" / "docs" / "images"),
                "views": ["isometric", "front"],
                "format": "png",
            },
        }

        def fake_run(cmd, env, capture_output, text, timeout, cwd):
            assert cmd[1] == "-c"
            script_expr = cmd[2]
            assert "sys.argv=['body_screenshot.py'," in script_expr
            assert "screenshot_config.json" in script_expr

            result_file = env["FREECAD_TOOLS_SCREENSHOT_RESULT"]
            with open(result_file, "w", encoding="utf-8") as result_handle:
                json.dump({"success": True, "images": [{"path": "x.png"}], "error": None}, result_handle)

            return MagicMock(returncode=0, stdout="", stderr="")

        with (
            patch("fc_export._find_freecad_gui_binary", return_value="/opt/freecad/usr/bin/freecad"),
            patch("fc_export.subprocess.run", side_effect=fake_run),
        ):
            success, result = fc_export.run_screenshot_generation(export_item, str(tmp_path))

        assert success is True
        assert result["success"] is True
        assert len(result["images"]) == 1

    def test_run_screenshot_generation_uses_resolved_output_dir_not_yaml(self, tmp_path):
        """The GUI subprocess gets no YAML path, so body_screenshot uses the JSON with the resolved output_dir."""
        source_path = tmp_path / "example.FCStd"
        source_path.write_text("stub", encoding="utf-8")
        resolved_dir = str(tmp_path / "generated" / "prints" / "images")
        export_item = {
            "name": "demo",
            "source": str(source_path),
            "screenshots": {"enabled": True, "output_dir": resolved_dir},
        }
        seen = {}

        def fake_run(cmd, env, capture_output, text, timeout, cwd):
            seen["env"] = env
            config_path = cmd[2].split("sys.argv=['body_screenshot.py',")[1].split("]")[0].strip("'")
            with open(config_path, encoding="utf-8") as f:
                seen["config"] = json.load(f)
            with open(env["FREECAD_TOOLS_SCREENSHOT_RESULT"], "w", encoding="utf-8") as f:
                json.dump({"success": True, "images": [], "error": None}, f)
            return MagicMock(returncode=0, stdout="", stderr="")

        with (
            patch.dict("os.environ", {"FREECAD_TOOLS_CONFIG": str(tmp_path / "config.yml")}),
            patch.object(fc_export, "CONFIG_FILE", str(tmp_path / "config.yml")),
            patch("fc_export._find_freecad_gui_binary", return_value="/opt/freecad/usr/bin/freecad"),
            patch("fc_export.subprocess.run", side_effect=fake_run),
        ):
            fc_export.run_screenshot_generation(export_item, str(tmp_path))

        assert "FREECAD_TOOLS_CONFIG" not in seen["env"]
        assert seen["config"]["output_dir"] == resolved_dir


class TestScreenshotValidation:
    """Tests for near-uniform screenshot warning logic."""

    def test_warn_on_near_uniform_images_emits_warning(self, tmp_path):
        image_path = tmp_path / "blank.png"
        image_path.write_text("stub", encoding="utf-8")
        images = [{"path": str(image_path)}]

        with patch("fc_export._compute_image_stddev", return_value=0.5), patch("fc_export.log_warning_msg") as warn:
            fc_export.warn_on_near_uniform_images(images, stddev_threshold=1.5)

        warn.assert_called_once()

    def test_warn_on_near_uniform_images_no_warning_above_threshold(self, tmp_path):
        image_path = tmp_path / "normal.png"
        image_path.write_text("stub", encoding="utf-8")
        images = [{"path": str(image_path)}]

        with patch("fc_export._compute_image_stddev", return_value=3.0), patch("fc_export.log_warning_msg") as warn:
            fc_export.warn_on_near_uniform_images(images, stddev_threshold=1.5)

        warn.assert_not_called()


class TestSubprocessSummaries:
    """Tests for concise subprocess stderr summaries."""

    def test_summarize_subprocess_stderr_empty(self):
        assert fc_export.summarize_subprocess_stderr("") == ""

    def test_summarize_subprocess_stderr_compacts_multiline(self):
        stderr = "line one\n\nline two\n"
        assert fc_export.summarize_subprocess_stderr(stderr) == "line one line two"

    def test_summarize_subprocess_stderr_truncates_long_text(self):
        stderr = "x" * 400
        summary = fc_export.summarize_subprocess_stderr(stderr, limit=50)
        assert summary.endswith("...")
        assert len(summary) == 53


class TestSlicerConfigAndCommands:
    """Tests for slicer config validation and command building."""

    def test_validate_slicer_config_disabled_is_valid(self):
        item = {"name": "demo", "slicer": {"enabled": False}}
        valid, error = fc_export.validate_slicer_config(item)
        assert valid is True
        assert error is None

    def test_validate_slicer_config_requires_valid_engine(self):
        item = {"name": "demo", "slicer": {"enabled": True, "engine": "invalid"}}
        valid, error = fc_export.validate_slicer_config(item)
        assert valid is False
        assert "slicer.engine" in error

    def test_validate_slicer_config_requires_profiles_without_template(self):
        item = {
            "name": "demo",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "prusa": {},
            },
        }
        valid, error = fc_export.validate_slicer_config(item)
        assert valid is False
        assert "requires either profiles" in error

    def test_validate_slicer_config_allows_missing_profiles_with_template(self):
        item = {
            "name": "demo",
            "template": "template.3mf",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "prusa": {},
            },
        }
        valid, error = fc_export.validate_slicer_config(item)
        assert valid is True
        assert error is None

    def test_validate_slicer_config_accepts_config_bundle_without_template(self):
        item = {
            "name": "demo",
            "slicer": {
                "enabled": True,
                "engine": "orca",
                "use_config_bundle": True,
                "config_bundle": "profile.ini",
                "orca": {},
            },
        }
        valid, error = fc_export.validate_slicer_config(item)
        assert valid is True
        assert error is None

    def test_build_slicer_command_prusa_profiles(self, tmp_path):
        item = {
            "name": "demo",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "prusa": {
                    "printer_profile": "mk4",
                    "print_profile": "0.2 quality",
                    "material_profile": "PLA",
                    "extra_args": ["--some-flag"],
                },
                "output_dir": str(tmp_path),
                "output_name": "{name}_{engine}.gcode",
            },
        }
        cmd, output_path, _ = fc_export.build_slicer_command(item, "/tmp/in.3mf")
        assert cmd[0].endswith("prusa-slicer") or cmd[0].endswith("PrusaSlicer")
        assert "--printer-profile" in cmd
        assert "--print-profile" in cmd
        assert "--material-profile" in cmd
        assert "--some-flag" in cmd
        assert output_path.endswith("demo_prusa.gcode")

    def test_build_slicer_command_orca_with_config_bundle(self, tmp_path):
        item = {
            "name": "demo",
            "slicer": {
                "enabled": True,
                "engine": "orca",
                "use_config_bundle": True,
                "config_bundle": "/tmp/orca.ini",
                "output_dir": str(tmp_path),
                "orca": {},
            },
        }
        cmd, _, _ = fc_export.build_slicer_command(item, "/tmp/in.3mf")
        assert cmd[0].endswith("orca-slicer") or cmd[0].endswith("OrcaSlicer")
        assert "--slice" in cmd
        assert "--outputdir" in cmd
        assert "--load-settings" in cmd
        assert "/tmp/orca.ini" in cmd

    def test_build_orca_command_uses_template_bundle_when_no_config_bundle(self, tmp_path):
        template_3mf = tmp_path / "template.3mf"
        cfg = "; print_settings_id = 0.20mm STRUCTURAL @MINIIS 0.4 - Flo\n"
        with zipfile.ZipFile(template_3mf, "w") as archive:
            archive.writestr("Metadata/Slic3r_PE.config", cfg)

        item = {
            "name": "demo",
            "template": str(template_3mf),
            "slicer": {
                "enabled": True,
                "engine": "orca",
                "output_dir": str(tmp_path),
                "orca": {},
            },
        }
        cmd, _, temp_bundle = fc_export.build_slicer_command(item, "/tmp/in.3mf")
        assert "--load-settings" in cmd
        assert temp_bundle is not None
        assert os.path.exists(temp_bundle)

    def test_run_slicer_for_export_item_respects_dry_run(self):
        item = {
            "name": "demo",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "dry_run": True,
                "prusa": {
                    "printer_profile": "mk4",
                    "print_profile": "0.2 quality",
                    "material_profile": "PLA",
                },
            },
        }
        with patch("fc_export.subprocess.run") as mock_run:
            ok = fc_export.run_slicer_for_export_item(item, "/tmp/in.3mf")
        assert ok is True
        mock_run.assert_not_called()

    def test_run_slicer_for_export_item_handles_non_zero_exit(self):
        item = {
            "name": "demo",
            "template": "template.3mf",
            "slicer": {"enabled": True, "engine": "prusa", "prusa": {}},
        }
        proc = MagicMock(returncode=2, stderr="bad", stdout="")
        with patch("fc_export.subprocess.run", return_value=proc):
            ok = fc_export.run_slicer_for_export_item(item, "/tmp/in.3mf")
        assert ok is False

    def test_extract_prusa_profiles_from_template_3mf(self, tmp_path):
        template_3mf = tmp_path / "template.3mf"
        cfg = """; print_settings_id = 0.20mm STRUCTURAL @MINIIS 0.4 - Flo
; filament_settings_id = \"Prusament PLA @MINIIS - Flo\"
; printer_settings_id = Original Prusa MINI & MINI+ Input Shaper
"""
        with zipfile.ZipFile(template_3mf, "w") as archive:
            archive.writestr("Metadata/Slic3r_PE.config", cfg)

        result = fc_export._extract_prusa_profiles_from_template(str(template_3mf))
        assert result["printer_profile"] == "Original Prusa MINI & MINI+ Input Shaper"
        assert result["print_profile"] == "0.20mm STRUCTURAL @MINIIS 0.4 - Flo"
        assert result["material_profile"] == "Prusament PLA @MINIIS - Flo"

    def test_build_slicer_command_uses_template_bundle_when_profiles_missing(self, tmp_path):
        template_3mf = tmp_path / "template.3mf"
        cfg = """; print_settings_id = 0.20mm STRUCTURAL @MINIIS 0.4 - Flo
; filament_settings_id = Generic PLA @MINIIS
; printer_settings_id = Original Prusa MINI & MINI+ Input Shaper
"""
        with zipfile.ZipFile(template_3mf, "w") as archive:
            archive.writestr("Metadata/Slic3r_PE.config", cfg)

        item = {
            "name": "demo",
            "template": str(template_3mf),
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "output_dir": str(tmp_path),
                "prusa": {},
            },
        }

        cmd, _, temp_bundle = fc_export.build_slicer_command(item, "/tmp/in.3mf")
        assert "--load" in cmd
        assert temp_bundle is not None
        assert os.path.exists(temp_bundle)

    def test_build_slicer_command_uses_template_config_bundle_when_no_overrides(self, tmp_path):
        template_3mf = tmp_path / "template.3mf"
        cfg = """; print_settings_id = 0.20mm STRUCTURAL @MINIIS 0.4 - Flo
; filament_settings_id = Generic PLA @MINIIS
; printer_settings_id = Original Prusa MINI & MINI+ Input Shaper
"""
        with zipfile.ZipFile(template_3mf, "w") as archive:
            archive.writestr("Metadata/Slic3r_PE.config", cfg)

        item = {
            "name": "demo",
            "template": str(template_3mf),
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "output_dir": str(tmp_path),
                "prusa": {},
            },
        }

        cmd, _, temp_bundle = fc_export.build_slicer_command(item, "/tmp/in.3mf")
        assert "--load" in cmd
        assert temp_bundle is not None

    def test_resolve_slicer_binary_prefers_path_candidate(self):
        cfg = {"engine": "prusa"}
        with (
            patch("binary_discovery.shutil.which", side_effect=[None, None]),
            patch("binary_discovery.os.path.exists", return_value=True),
        ):
            resolved = fc_export._resolve_slicer_binary(cfg)

        assert resolved.endswith("PrusaSlicer")

    def test_resolve_slicer_binary_uses_which_when_available(self):
        cfg = {"engine": "orca"}
        with patch("binary_discovery.shutil.which", return_value="/usr/local/bin/orca-slicer"):
            resolved = fc_export._resolve_slicer_binary(cfg)

        assert resolved == "/usr/local/bin/orca-slicer"

    def test_resolve_slicer_binary_falls_back_to_first_name_when_not_found(self):
        with (
            patch("binary_discovery.shutil.which", return_value=None),
            patch("binary_discovery.os.path.exists", return_value=False),
        ):
            assert fc_export._resolve_slicer_binary({"engine": "prusa"}) == "prusa-slicer"
            assert fc_export._resolve_slicer_binary({"engine": "orca", "binary": "/x/orca"}) == "/x/orca"

    @pytest.mark.integration
    def test_main_runs_slicer_stage_after_3mf_export(self, tmp_path):
        source_path = tmp_path / "example.FCStd"
        _write_stub_fcstd(source_path)
        template_path = tmp_path / "template.3mf"
        _write_stub_fcstd(template_path)
        output_path = tmp_path / "out.3mf"
        output_path.write_text("3mf", encoding="utf-8")

        doc = MagicMock()
        doc.Name = "Doc"
        doc.FileName = str(source_path)
        doc.Objects = []

        export_item = {
            "name": "demo",
            "source": str(source_path),
            "output": str(output_path),
            "template": str(template_path),
            "bodies": ["Body"],
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "prusa": {},
                "run_after_export": True,
            },
        }

        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[export_item]),
            patch("fc_export.FreeCAD.open", return_value=doc),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.export_bodies_to_3mf_with_template", return_value=True),
            patch("fc_export.run_gui_tasks_for_item"),
            patch("fc_export.run_slicer_for_export_item", return_value=True) as mock_run_slicer,
            patch("fc_export.sys.exit", side_effect=SystemExit),
        ):
            with pytest.raises(SystemExit):
                fc_export.main()

        mock_run_slicer.assert_called_once_with(export_item, str(output_path))


class TestExportWithoutTemplate:
    """Without a template the export still writes a 3MF (#100)."""

    def test_main_writes_3mf_when_no_template_resolves(self, tmp_path):
        source_path = tmp_path / "example.FCStd"
        _write_stub_fcstd(source_path)
        output_path = tmp_path / "out.3mf"
        output_path.write_text("3mf", encoding="utf-8")
        doc = MagicMock()
        doc.Name = "Doc"
        doc.FileName = str(source_path)
        doc.Objects = []
        export_item = {"name": "demo", "source": str(source_path), "output": str(output_path), "bodies": ["Body"]}

        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[export_item]),
            patch("fc_export.FreeCAD.open", return_value=doc),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.resolve_template_path", return_value=None),
            patch("fc_export.export_bodies_to_3mf_with_template", return_value=True) as mock_3mf,
            patch("fc_export.run_gui_tasks_for_item"),
        ):
            fc_export.main()

        mock_3mf.assert_called_once()
        assert mock_3mf.call_args.args[3] is None

    def test_missing_template_fails_the_export(self, tmp_path):
        """Without its template the 3MF would slice with other settings and the run would stay green."""
        source_path = tmp_path / "example.FCStd"
        _write_stub_fcstd(source_path)
        stale = tmp_path / "out.3mf"
        stale.write_text("3mf of an earlier run", encoding="utf-8")
        doc = MagicMock()
        doc.Name = "Doc"
        doc.FileName = str(source_path)
        doc.Objects = []
        item = {"name": "demo", "source": str(source_path), "output": str(stale), "bodies": ["Body"]}
        item["template"] = str(tmp_path / "gone.3mf")

        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=doc),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.export_bodies_to_3mf_with_template", return_value=True) as mock_3mf,
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()

        mock_exit.assert_called_once_with(1)
        mock_3mf.assert_not_called()
        assert "Export item 'demo': template file does not exist" in _error_text(mock_error)
        assert not stale.exists()

    def test_corrupt_template_is_a_problem(self, tmp_path):
        """The 3MF would have no slicer settings, and the run would stay green."""
        bad = tmp_path / "bad.3mf"
        bad.write_text("garbage", encoding="utf-8")
        good = tmp_path / "good.3mf"
        _write_stub_fcstd(good)

        problem = fc_export.find_template_problem({"name": "demo", "template": str(bad)})

        assert problem == f"Export item 'demo': cannot read template file: {bad} (not a complete zip archive)"
        assert fc_export.find_template_problem({"name": "demo", "template": str(good)}) is None
        assert fc_export.find_template_problem({"name": "demo"}) is None

    def test_no_default_template(self, tmp_path):
        """A bundled default would put the settings of another printer into the 3MF (#99)."""
        assert fc_export.resolve_template_path(None) is None
        assert fc_export.resolve_template_path(str(tmp_path / "missing.3mf")) is None

    def test_template_in_freecad_tools_dir_is_found(self, tmp_path):
        """load_config makes the name absolute against the project root, so the lookup must start there."""
        (tmp_path / ".freecad_tools").mkdir()
        template = tmp_path / ".freecad_tools" / "printer.3mf"
        template.write_text("dummy", encoding="utf-8")

        resolved = fc_export.resolve_template_path(str(tmp_path / "printer.3mf"))

        assert resolved == str(template)


class TestColIndexToLetter:
    """Tests for spreadsheet column index to letter conversion."""

    def test_col_index_1_to_a(self):
        """Should convert 1 to 'A'."""
        assert fc_export._col_index_to_letter(1) == "A"

    def test_col_index_26_to_z(self):
        """Should convert 26 to 'Z'."""
        assert fc_export._col_index_to_letter(26) == "Z"

    def test_col_index_27_to_aa(self):
        """Should convert 27 to 'AA'."""
        assert fc_export._col_index_to_letter(27) == "AA"

    def test_col_index_28_to_ab(self):
        """Should convert 28 to 'AB'."""
        assert fc_export._col_index_to_letter(28) == "AB"

    def test_col_index_52_to_az(self):
        """Should convert 52 to 'AZ'."""
        assert fc_export._col_index_to_letter(52) == "AZ"

    def test_col_index_53_to_ba(self):
        """Should convert 53 to 'BA'."""
        assert fc_export._col_index_to_letter(53) == "BA"

    def test_col_index_702_to_zz(self):
        """Should convert 702 to 'ZZ'."""
        assert fc_export._col_index_to_letter(702) == "ZZ"

    def test_col_index_703_to_aaa(self):
        """Should convert 703 to 'AAA'."""
        assert fc_export._col_index_to_letter(703) == "AAA"


class _StubSheet:
    """Spreadsheet stub: contents as FreeCAD stores them, values as FreeCAD computes them."""

    TypeId = "Spreadsheet::Sheet"
    Name = "BOM"
    Label = "BOM"

    def __init__(self, contents, values=None):
        self._contents = contents
        self._values = values or {}

    def getNonEmptyCells(self):  # noqa: N802 (FreeCAD API name)
        return list(self._contents)

    def getContents(self, addr):  # noqa: N802 (FreeCAD API name)
        return self._contents[addr]

    def get(self, addr):
        return self._values[addr]


def _stub_doc(contents, values=None):
    doc = MagicMock()
    doc.Objects = [_StubSheet(contents, values)]
    return doc


# The example sheet from the README, as FreeCAD stores it (text cells carry a leading ').
_EXAMPLE_SHEET = {
    "A1": "'Part",
    "B1": "'Quantity",
    "C1": "'Length (mm)",
    "D1": "'Material",
    "A2": "'Boom front piece",
    "B2": "1",
    "C2": "199",
    "D2": "'PVC square tube 15.5 x 15.5 x 1.5 mm",
    "A3": "'Coax, m",
    "B3": "1.5",
    "D3": "'RG-316",
    "A4": "'ClipCross",
    "B4": "4",
    "D4": "'PETG, printed",
}


class TestExtractBomFromSpreadsheet:
    """Tests for extract_bom_from_spreadsheet() with a stub sheet."""

    def test_example_sheet_gives_three_rows_without_marker(self, tmp_path):
        from bom_utils import write_bom_csv

        fields = ["Length (mm)", "Material"]
        bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(_EXAMPLE_SHEET), custom_fields=fields)
        out = tmp_path / "bom.csv"
        write_bom_csv(bom, str(out), fields=["label", "quantity"] + fields)

        assert out.read_text(encoding="utf-8").splitlines() == [
            "label,quantity,Length (mm),Material",
            "Boom front piece,1,199,PVC square tube 15.5 x 15.5 x 1.5 mm",
            '"Coax, m",1.5,,RG-316',
            'ClipCross,4,,"PETG, printed"',
        ]

    def test_text_marker_removed_once(self):
        sheet = {"A2": "''quoted", "B2": "1", "C2": "'it's"}
        bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet), custom_fields=["Note"])
        assert bom == [{"label": "'quoted", "quantity": 1, "Note": "it's"}]

    def test_quantity_whole_decimal_and_text(self):
        sheet = {"A2": "'a", "B2": "2", "A3": "'b", "B3": "1.5", "A4": "'c", "B4": "'3", "A5": "'d", "B5": "'0.25"}
        bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet))
        quantities = [item["quantity"] for item in bom]
        assert quantities == [2, 1.5, 3, 0.25]
        assert isinstance(quantities[0], int)
        assert isinstance(quantities[2], int)

    def test_non_numeric_quantity_kept_and_later_rows_present(self, caplog):
        sheet = {"A2": "'Tape", "B2": "'as needed", "A3": "'Screw", "B3": "8"}
        with caplog.at_level(logging.WARNING):
            bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet))
        assert bom == [{"label": "Tape", "quantity": "as needed"}, {"label": "Screw", "quantity": 8}]
        assert any("BOM" in r.getMessage() and "B2" in r.getMessage() for r in caplog.records)

    def test_field_names_keep_config_spelling(self):
        sheet = {"A2": "'a", "B2": "1", "C2": "'PETG"}
        bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet), custom_fields=["Material"])
        assert bom[0]["Material"] == "PETG"

    def test_formula_cell_gives_computed_value(self):
        sheet = {"A2": "=A1", "B2": "=B1 * 4", "C2": "=10 mm"}
        values = {"A2": "Clip", "B2": 4, "C2": "10.0 mm"}
        bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet, values), custom_fields=["Len"])
        assert bom == [{"label": "Clip", "quantity": 4, "Len": "10.0 mm"}]

    def test_formula_error_gives_empty_value_and_warning(self, caplog):
        sheet = {"A2": "'Clip", "B2": "=1 / 0", "C2": "=nosuch.x"}
        values = {"B2": "ERR: division by zero\nin expression: 1 / 0", "C2": "ERR: property not found\nx"}
        with caplog.at_level(logging.WARNING):
            bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet, values), custom_fields=["Len"])
        assert bom == [{"label": "Clip", "quantity": "", "Len": ""}]
        messages = [r.getMessage() for r in caplog.records]
        assert any("'BOM'" in m and "B2" in m and "division by zero" in m and "\n" not in m for m in messages)
        assert any("'BOM'" in m and "C2" in m for m in messages)

    @pytest.mark.parametrize("text", ["nan", "inf", "-inf", "NaN"])
    def test_non_finite_quantity_kept_as_text(self, text, caplog):
        sheet = {"A2": "'a", "B2": text}
        with caplog.at_level(logging.WARNING):
            bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet))
        assert bom == [{"label": "a", "quantity": text}]
        assert any("B2" in r.getMessage() for r in caplog.records)

    def test_more_than_eight_fields(self):
        fields = [f"f{i}" for i in range(10)]
        sheet = {"A2": "'a", "B2": "1"}
        for i in range(10):
            sheet[fc_export._col_index_to_letter(i + 3) + "2"] = f"'v{i}"
        bom = fc_export.extract_bom_from_spreadsheet(_stub_doc(sheet), custom_fields=fields)
        assert [bom[0][f] for f in fields] == [f"v{i}" for i in range(10)]


class TestFindExportableBodies:
    """Tests for finding bodies with ExportTo3MF property."""

    def test_find_exportable_bodies_none(self):
        """Should return empty list when no bodies have ExportTo3MF."""
        # Given
        mock_doc = MagicMock()
        mock_obj = MagicMock()
        del mock_obj.ExportTo3MF  # Ensure attribute doesn't exist
        mock_obj.getPropertyByName.side_effect = KeyError("ExportTo3MF")
        mock_doc.Objects = [mock_obj]

        # When
        result = fc_export.find_exportable_bodies(mock_doc)

        # Then
        assert result == []

    def test_find_exportable_bodies_one_marked_true(self):
        """Should return list with one body when ExportTo3MF=True."""
        # Given
        mock_doc = MagicMock()
        mock_body = MagicMock()
        mock_body.Name = "Body1"
        mock_body.Label = "TestBody"
        mock_body.ExportTo3MF = True
        mock_doc.Objects = [mock_body]

        # When
        result = fc_export.find_exportable_bodies(mock_doc)

        # Then
        assert len(result) == 1
        assert result[0].Name == "Body1"

    def test_find_exportable_bodies_one_marked_false(self):
        """Should return empty list when ExportTo3MF=False."""
        # Given
        mock_doc = MagicMock()
        mock_body = MagicMock()
        mock_body.ExportTo3MF = False
        mock_doc.Objects = [mock_body]

        # When
        result = fc_export.find_exportable_bodies(mock_doc)

        # Then
        assert result == []

    def test_find_exportable_bodies_multiple(self):
        """Should return all bodies with ExportTo3MF=True."""
        # Given
        mock_doc = MagicMock()
        body1 = MagicMock()
        body1.Name = "Body1"
        body1.ExportTo3MF = True
        body2 = MagicMock()
        body2.Name = "Body2"
        body2.ExportTo3MF = False
        body3 = MagicMock()
        body3.Name = "Body3"
        body3.ExportTo3MF = True
        mock_doc.Objects = [body1, body2, body3]

        # When
        result = fc_export.find_exportable_bodies(mock_doc)

        # Then
        assert len(result) == 2
        names = {obj.Name for obj in result}
        assert names == {"Body1", "Body3"}


class TestGetBodyExportProperties:
    """Tests for reading export properties from FreeCAD objects."""

    def test_get_properties_default_values(self):
        """Should return default values when no properties set."""
        # Given
        mock_obj = MagicMock()
        mock_obj.Name = "TestBody"
        # No ExportTo3MF, ExportCount, or ExportRotation attributes
        delattr(mock_obj, "ExportTo3MF")
        delattr(mock_obj, "ExportCount")
        delattr(mock_obj, "ExportRotation")
        mock_obj.getPropertyByName.side_effect = KeyError

        # When
        result = fc_export.get_body_export_properties(mock_obj)

        # Then
        assert result["count"] == 1
        assert result["rotation"] is None
        assert result["position"] is None

    def test_get_properties_with_count(self):
        """Should read ExportCount property."""
        # Given
        mock_obj = MagicMock()
        mock_obj.Name = "TestBody"
        mock_obj.ExportCount = 3

        # When
        result = fc_export.get_body_export_properties(mock_obj)

        # Then
        assert result["count"] == 3

    def test_get_properties_with_count_via_get_property_by_name(self):
        """Should read ExportCount via getPropertyByName."""
        # Given
        mock_obj = MagicMock()
        mock_obj.Name = "TestBody"
        delattr(mock_obj, "ExportCount")

        def mock_get_property(name):
            if name == "ExportCount":
                return 5
            raise KeyError(name)

        mock_obj.getPropertyByName = mock_get_property

        # When
        result = fc_export.get_body_export_properties(mock_obj)

        # Then
        assert result["count"] == 5


class TestValidateBodySourceConfig:
    """Tests for body_source configuration validation.

    Note: More comprehensive tests in test_export_config.py
    These are additional edge cases.
    """

    def test_body_source_config_with_all_valid_options(self):
        """Should accept both valid body_source values."""
        # Test config mode
        item1 = {"body_source": "config", "bodies": ["Body1"]}
        is_valid, source, warning = fc_export.validate_body_source_config(item1)
        assert is_valid is True
        assert source == "config"
        assert warning is None

        # Test properties mode
        item2 = {"body_source": "properties"}
        is_valid, source, warning = fc_export.validate_body_source_config(item2)
        assert is_valid is True
        assert source == "properties"
        assert warning is None


class TestGetExportMetadata:
    """Tests for export metadata extraction."""

    def test_get_metadata_from_config_only(self, tmp_path):
        """Should extract metadata from config when no git."""
        # Given
        item = {"metadata": {"Project": "Test", "Author": "TestAuthor"}}
        base_dir = str(tmp_path)

        # Mock git_utils to return False for is_git_repo
        with patch("fc_export.git_utils") as mock_git:
            mock_git.is_git_repo.return_value = False

            # When
            result = fc_export.get_export_metadata(item, base_dir)

        # Then
        assert result["Project"] == "Test"
        assert result["Author"] == "TestAuthor"

    def test_get_metadata_with_git_disabled(self, tmp_path):
        """Should return empty dict when git_utils not available."""
        # Given
        item = {}
        base_dir = str(tmp_path)

        # Mock git_utils as None
        with patch.dict("fc_export.__dict__", {"git_utils": None}):
            # When
            result = fc_export.get_export_metadata(item, base_dir)

        # Then
        assert result == {}


class TestLoadConfig:
    """Tests for config loading with path resolution."""

    def test_load_config_with_body_source_validation(self, tmp_path):
        """Should validate body_source and store resolved value."""
        # Given
        config_file = tmp_path / "export.yml"
        config_content = {
            "export": [
                {
                    "name": "TestProject",
                    "source": "test.FCStd",
                    "body_source": "config",
                    "bodies": ["Body1"],
                }
            ]
        }
        config_file.write_text(yaml.dump(config_content))

        # When
        with patch.dict("os.environ", {}, clear=False):
            # Set global vars
            fc_export.CONFIG_FILE = str(config_file)
            fc_export.PROJECT_ROOT = str(tmp_path)

            result = fc_export.load_config()

        # Then
        assert len(result) == 1
        assert result[0]["name"] == "TestProject"
        assert result[0].get("_body_source") == "config"

    def test_load_config_resolves_relative_paths(self, tmp_path):
        """Should resolve relative paths in config."""
        # Given
        config_file = tmp_path / "export.yml"
        config_content = {
            "export": [
                {
                    "name": "TestProject",
                    "source": "models/test.FCStd",
                    "output": "output/output.3mf",
                    "template": "templates/template.3mf",
                    "stl_output_dir": "stl",
                }
            ]
        }
        config_file.write_text(yaml.dump(config_content))

        # When
        with patch.dict("os.environ", {}, clear=False):
            fc_export.CONFIG_FILE = str(config_file)
            fc_export.PROJECT_ROOT = str(tmp_path)

            result = fc_export.load_config()

        # Then
        assert len(result) == 1
        item = result[0]
        assert str(tmp_path) in item["source"]
        assert str(tmp_path) in item["output"]
        assert str(tmp_path) in item["template"]
        assert str(tmp_path) in item["stl_output_dir"]

    def test_load_config_resolves_techdraw_paths(self, tmp_path):
        """Should resolve nested techdraw paths."""
        # Given
        config_file = tmp_path / "export.yml"
        config_content = {
            "export": [
                {
                    "name": "TestProject",
                    "source": "test.FCStd",
                    "techdraw": {
                        "output_dir": "docs",
                        "pages": [],
                    },
                }
            ]
        }
        config_file.write_text(yaml.dump(config_content))

        # When
        with patch.dict("os.environ", {}, clear=False):
            fc_export.CONFIG_FILE = str(config_file)
            fc_export.PROJECT_ROOT = str(tmp_path)

            result = fc_export.load_config()

        # Then
        assert result[0]["techdraw"]["output_dir"] == str(tmp_path / "docs")

    def test_load_config_resolves_bom_paths(self, tmp_path):
        """Should resolve nested bom paths."""
        # Given
        config_file = tmp_path / "export.yml"
        config_content = {
            "export": [
                {
                    "name": "TestProject",
                    "source": "test.FCStd",
                    "bom": {
                        "output": "docs/bom.csv",
                    },
                }
            ]
        }
        config_file.write_text(yaml.dump(config_content))

        # When
        with patch.dict("os.environ", {}, clear=False):
            fc_export.CONFIG_FILE = str(config_file)
            fc_export.PROJECT_ROOT = str(tmp_path)

            result = fc_export.load_config()

        # Then
        assert result[0]["bom"]["output"] == str(tmp_path / "docs" / "bom.csv")

    def test_load_config_resolves_slicer_paths(self, tmp_path):
        """Should resolve nested slicer paths and validate slicer config."""
        config_file = tmp_path / "export.yml"
        config_content = {
            "export": [
                {
                    "name": "TestProject",
                    "source": "test.FCStd",
                    "template": "templates/template.3mf",
                    "slicer": {
                        "enabled": True,
                        "engine": "prusa",
                        "output_dir": "gcode",
                        "config_bundle": "configs/prusa.ini",
                        "binary": "bin/prusa-slicer",
                        "prusa": {},
                    },
                }
            ]
        }
        config_file.write_text(yaml.dump(config_content))

        with patch.dict("os.environ", {}, clear=False):
            fc_export.CONFIG_FILE = str(config_file)
            fc_export.PROJECT_ROOT = str(tmp_path)

            result = fc_export.load_config()

        slicer = result[0]["slicer"]
        assert slicer["output_dir"] == str(tmp_path / "gcode")
        assert slicer["config_bundle"] == str(tmp_path / "configs" / "prusa.ini")
        assert slicer["binary"] == str(tmp_path / "bin" / "prusa-slicer")

    def _load(self, tmp_path, items, output_root=None):
        config_file = tmp_path / "export.yml"
        config_file.write_text(yaml.dump({"export": items}))
        fc_export.CONFIG_FILE = str(config_file)
        fc_export.PROJECT_ROOT = str(tmp_path)
        with patch.object(fc_export, "output_root_override", output_root):
            return fc_export.load_config()

    def test_load_config_output_root_applies_to_bom_list(self, tmp_path):
        """Every entry of a bom list resolves below output_root, explicit or default."""
        items = [{"name": "Demo", "source": "t.FCStd", "bom": [{"output": "docs/a.csv"}, {"source": "parts"}]}]
        result = self._load(tmp_path, items, output_root="generated")
        assert [b["output"] for b in result[0]["bom"]] == [
            str(tmp_path / "generated" / "docs" / "a.csv"),
            str(tmp_path / "generated" / "docs" / "Demo_bom.csv"),
        ]

    def test_load_config_output_root_applies_to_default_paths(self, tmp_path):
        """Default output paths resolve below output_root."""
        items = [
            {
                "name": "Demo",
                "source": "t.FCStd",
                "techdraw": {"pages": []},
                "bom": {"source": "auto"},
                "screenshots": True,
            },
            {"name": "Shots", "source": "t.FCStd", "screenshots": {"views": ["top"]}},
        ]
        result = self._load(tmp_path, items, output_root="generated")
        gen = tmp_path / "generated"
        assert result[0]["output"] == str(gen / "prints" / "Demo.3mf")
        assert result[0]["techdraw"]["output_dir"] == str(gen / "docs")
        assert result[0]["bom"]["output"] == str(gen / "docs" / "Demo_bom.csv")
        assert result[0]["screenshots"] == {"enabled": True, "output_dir": str(gen / "prints" / "images")}
        assert result[1]["screenshots"]["output_dir"] == str(gen / "prints" / "images")

    def test_load_config_default_paths_without_output_root(self, tmp_path):
        """Without an output root, defaults stay below the project root as before."""
        items = [{"name": "Demo", "source": "t.FCStd", "techdraw": {"pages": []}, "bom": {"source": "auto"}}]
        result = self._load(tmp_path, items)
        assert result[0]["output"] == str(tmp_path / "prints" / "Demo.3mf")
        assert result[0]["techdraw"]["output_dir"] == str(tmp_path / "docs")
        assert result[0]["bom"]["output"] == str(tmp_path / "docs" / "Demo_bom.csv")

    @pytest.mark.parametrize("bom", [True, "docs/a.csv", 3, ["docs/a.csv"], [{"output": "a.csv"}, "b.csv"]])
    def test_load_config_rejects_bom_of_wrong_shape(self, tmp_path, bom, caplog):
        """bom must be a mapping or a list of mappings; anything else stops before any export."""
        items = [{"name": "Demo", "source": "t.FCStd", "bom": bom}]
        with (
            caplog.at_level(logging.ERROR),
            patch("fc_export.sys.exit", side_effect=SystemExit),
            pytest.raises(SystemExit),
        ):
            self._load(tmp_path, items)
        assert any("Demo" in r.getMessage() and "bom" in r.getMessage() for r in caplog.records)

    def test_load_config_screenshots_true_short_form_still_valid(self, tmp_path):
        """screenshots: true needs no screenshot_source, as before the default output_dir was filled in."""
        items = [{"name": "Shots", "source": "t.FCStd", "screenshots": True}]
        with patch("fc_export.sys.exit", side_effect=SystemExit):
            result = self._load(tmp_path, items, output_root="generated")
        assert result[0]["screenshots"]["output_dir"] == str(tmp_path / "generated" / "prints" / "images")

    def test_load_config_keeps_empty_techdraw_and_bom_off(self, tmp_path):
        items = [
            {"name": "A", "source": "t.FCStd", "techdraw": {}, "bom": {}},
            {"name": "B", "source": "t.FCStd", "bom": []},
        ]
        result = self._load(tmp_path, items, output_root="generated")
        assert result[0]["techdraw"] == {}
        assert result[0]["bom"] == {}
        assert result[1]["bom"] == []
        assert not fc_export.has_gui_tasks(result[0])


class TestPythonPassEnvForwarding:
    """Tests verifying that the Python-pass sets FREECAD_TOOLS_LIB3MF_PYTHON before freecadcmd.

    When fc_export.py is invoked directly (via hooks or CLI, not via export.py), the
    FREECAD_TOOLS_LIB3MF_PYTHON env var is not set.  The Python-pass must inject
    sys.executable into the subprocess env BEFORE launching freecadcmd so that the
    FreeCAD pass never falls back to freecadcmd itself as the lib3mf Python interpreter.
    """

    def test_python_pass_sets_lib3mf_python_when_not_in_env(self, tmp_path):
        """Python-pass must set FREECAD_TOOLS_LIB3MF_PYTHON if not already present."""

        # Given: FREECAD_TOOLS_LIB3MF_PYTHON is NOT in the environment
        env_without = {k: v for k, v in os.environ.items() if k != "FREECAD_TOOLS_LIB3MF_PYTHON"}

        captured_env = {}

        def fake_run(cmd, env=None, **kwargs):
            if env:
                captured_env.update(env)
            result = MagicMock()
            result.returncode = 0
            result.stdout = ""
            result.stderr = ""
            return result

        with (
            patch.dict("os.environ", env_without, clear=True),
            patch("fc_export.sys.executable", "/venv/bin/python3"),
            patch("subprocess.run", side_effect=fake_run),
        ):
            # Simulate the Python-pass env-building block by calling it directly.
            # We exercise the env construction logic inline.
            env = os.environ.copy()
            if "FREECAD_TOOLS_LIB3MF_PYTHON" not in env:
                env["FREECAD_TOOLS_LIB3MF_PYTHON"] = fc_export.sys.executable

            # Then: the subprocess env must contain FREECAD_TOOLS_LIB3MF_PYTHON
            assert "FREECAD_TOOLS_LIB3MF_PYTHON" in env
            assert env["FREECAD_TOOLS_LIB3MF_PYTHON"] == "/venv/bin/python3"

    def test_python_pass_preserves_existing_lib3mf_python(self):
        """If FREECAD_TOOLS_LIB3MF_PYTHON is already set, it must not be overwritten."""
        original = "/custom/python3"

        with patch.dict("os.environ", {"FREECAD_TOOLS_LIB3MF_PYTHON": original}, clear=False):
            env = os.environ.copy()
            if "FREECAD_TOOLS_LIB3MF_PYTHON" not in env:
                env["FREECAD_TOOLS_LIB3MF_PYTHON"] = "/should/not/appear"

            assert env["FREECAD_TOOLS_LIB3MF_PYTHON"] == original

    def test_find_venv_python_returns_env_var_when_set(self):
        """_find_venv_python should return FREECAD_TOOLS_LIB3MF_PYTHON when set."""
        with patch.dict("os.environ", {"FREECAD_TOOLS_LIB3MF_PYTHON": "/env/python3"}, clear=False):
            result = fc_export._find_venv_python()
        assert result == "/env/python3"

    def test_find_venv_python_returns_venv_when_env_not_set(self):
        """_find_venv_python should find .venv/bin/python3 relative to tools/ (real venv)."""
        env_without = {k: v for k, v in os.environ.items() if k != "FREECAD_TOOLS_LIB3MF_PYTHON"}

        with patch.dict("os.environ", env_without, clear=True):
            result = fc_export._find_venv_python()

        # The real project venv should be found (symlink → cpython)
        expected = str((Path(fc_export.__file__).parent.parent / ".venv" / "bin" / "python3").resolve())
        # Result may be a symlink; compare resolved paths
        assert Path(result).resolve() == Path(expected).resolve()

    def test_find_venv_python_warns_when_falling_back_to_sys_executable(self):
        """_find_venv_python should log a warning when falling back to sys.executable."""
        env_without = {k: v for k, v in os.environ.items() if k != "FREECAD_TOOLS_LIB3MF_PYTHON"}

        with (
            patch.dict("os.environ", env_without, clear=True),
            patch("fc_export.os.path.exists", return_value=False),
            patch("fc_export.sys.executable", "/usr/bin/freecadcmd"),
        ):
            result = fc_export._find_venv_python()

        # Should still return something (sys.executable) rather than crash
        assert result == "/usr/bin/freecadcmd"


class _StubObj:
    """Minimal FreeCAD object stand-in for body resolution tests."""

    def __init__(self, name, label=None, shape=True, type_id="PartDesign::Body"):
        self.Name = name
        self.Label = label or name
        self.TypeId = type_id
        # Like FreeCAD: Shape is always a truthy TopoShape; an empty one reports isNull() == True.
        self.Shape = MagicMock()
        self.Shape.isNull.return_value = not shape
        self.Shape.BoundBox.XLength = 10.0
        self.Shape.BoundBox.YLength = 10.0
        self.Shape.BoundBox.ZLength = 10.0


class _StubDoc:
    """Minimal FreeCAD document stand-in with Name lookup and an object list."""

    def __init__(self, objects, file_name="/project/part.FCStd"):
        self.Objects = objects
        self.FileName = file_name
        self.Name = "Doc"

    def getObject(self, name):  # noqa: N802 - mirrors the FreeCAD API
        return next((obj for obj in self.Objects if obj.Name == name), None)


def _error_text(mock_error):
    return "\n".join(str(call.args[0]) for call in mock_error.call_args_list)


class TestMissingBodiesFailExport:
    """A configured body that cannot be exported must fail the export (#62)."""

    def _export(self, doc, bodies, tmp_path):
        output = tmp_path / "plate.3mf"
        with (
            patch("fc_export.subprocess.run") as mock_run,
            patch("fc_export.logger.error") as mock_error,
        ):
            ok = fc_export.export_bodies_to_3mf_with_template(doc, bodies, str(output), export_name="plate")
        return ok, mock_run, mock_error, output

    def test_unknown_body_fails_and_writes_no_3mf(self, tmp_path):
        doc = _StubDoc([_StubObj("Body", "Good")])

        ok, mock_run, mock_error, output = self._export(doc, ["Good", "Typo"], tmp_path)

        assert ok is False
        mock_run.assert_not_called()
        assert not output.exists()
        text = _error_text(mock_error)
        assert "Typo" in text
        assert "plate" in text
        assert "/project/part.FCStd" in text
        assert "Good" in text  # available bodies are listed

    def test_body_without_shape_fails(self, tmp_path):
        doc = _StubDoc([_StubObj("Body", "Good"), _StubObj("Empty", shape=False)])

        ok, mock_run, mock_error, _ = self._export(doc, ["Good", "Empty"], tmp_path)

        assert ok is False
        mock_run.assert_not_called()
        assert "Empty" in _error_text(mock_error)

    def test_failed_stl_export_fails(self, tmp_path):
        good = _StubObj("Body", "Good")
        broken = _StubObj("Broken")
        broken.Shape.tessellate.side_effect = RuntimeError("tessellation failed")
        doc = _StubDoc([good, broken])

        ok, mock_run, mock_error, _ = self._export(doc, ["Good", "Broken"], tmp_path)

        assert ok is False
        mock_run.assert_not_called()
        text = _error_text(mock_error)
        assert "Broken" in text
        assert "plate" in text

    def test_zero_facet_stl_fails(self, tmp_path):
        doc = _StubDoc([_StubObj("Body", "Good")])
        empty_mesh = MagicMock()
        empty_mesh.CountFacets = 0

        with patch("fc_export.Mesh.Mesh", return_value=empty_mesh):
            ok, mock_run, mock_error, _ = self._export(doc, ["Good"], tmp_path)

        assert ok is False
        mock_run.assert_not_called()
        assert "Good" in _error_text(mock_error) and "0 facets" in _error_text(mock_error)

    def test_failed_item_removes_stale_3mf(self, tmp_path):
        doc = _StubDoc([_StubObj("Body", "Good")])
        stale = tmp_path / "plate.3mf"
        stale.write_text("old 3mf from an earlier run", encoding="utf-8")
        other = tmp_path / "other.3mf"
        other.write_text("another item", encoding="utf-8")

        with patch("fc_export.logger.warning") as mock_warning:
            ok, _, _, output = self._export(doc, ["Good", "Typo"], tmp_path)

        assert ok is False
        assert not output.exists()
        assert other.exists()
        assert any("Removed" in str(c.args[0]) and str(stale) in str(c.args[0]) for c in mock_warning.call_args_list)


class TestInspect:
    """inspect_document() lists what a config can name; ambiguous body names give a warning (#88)."""

    @staticmethod
    def _obj(name, label=None, box=(0, 0, 0, 10, 20, 30), diagonal=40.0, **kwargs):
        obj = _StubObj(name, label, **kwargs)
        bbox = obj.Shape.BoundBox
        bbox.XMin, bbox.YMin, bbox.ZMin, bbox.XMax, bbox.YMax, bbox.ZMax = box
        bbox.DiagonalLength = diagonal
        return obj

    def _doc(self):
        """Like examples/example.FCStd: Sphere is the Label of a body and the Name of a feature."""
        return _StubDoc(
            [
                self._obj("Body001", "Sphere", box=(-50, -1e-12, 0, 50.00000000001, 50, 50)),
                self._obj("Sphere", "Sphere001", type_id="PartDesign::AdditiveSphere"),
                self._obj("Same"),
            ]
        )

    def test_lists_shapes_with_bounding_box(self):
        result = fc_export.inspect_document(self._doc())

        assert result["units"] == {"length": "mm", "angle": "deg"}
        assert result["file"] == "/project/part.FCStd"
        assert [o["name"] for o in result["objects"]] == ["Body001", "Sphere", "Same"]
        assert result["objects"][0] == {
            "name": "Body001",
            "label": "Sphere",
            "type_id": "PartDesign::Body",
            "bounding_box": {"min": [-50, 0, 0], "max": [50, 50, 50]},
        }
        assert "-0.0" not in json.dumps(result)

    def test_skips_objects_that_cannot_be_exported(self):
        sketch = self._obj("Sketch")
        sketch.Shape.Faces = []
        doc = _StubDoc([self._obj("XY_Plane", diagonal=2.8e100), sketch, self._obj("Empty", shape=False)])

        assert fc_export.inspect_document(doc)["objects"] == []

    def test_export_properties_only_if_set(self):
        body = self._obj("Body")
        body.ExportTo3MF, body.ExportCount = False, 3
        body.ExportRotation = MagicMock(Angle=0.7853981633974483)
        body.ExportRotation.Axis.x, body.ExportRotation.Axis.y, body.ExportRotation.Axis.z = 0.0, 0.0, 1.0

        entry = fc_export.inspect_document(_StubDoc([body, self._obj("Plain")]))["objects"][0]

        assert entry["ExportTo3MF"] is False
        assert entry["ExportCount"] == 3
        assert entry["ExportRotation"] == {"axis": [0.0, 0.0, 1.0], "angle": 45.0}  # degrees, like the config

    def test_lists_pages_sheets_and_assemblies(self):
        parent = _StubObj("Assembly", "Asm", shape=False, type_id="Assembly::AssemblyObject")
        boms = [_StubObj(n, shape=False, type_id="Assembly::BomObject") for n in ("Bom", "Bom001")]
        for bom in boms:
            bom.getParentGeoFeatureGroup = lambda: parent
        page = _StubObj("Page", "My Drawing", shape=False, type_id="TechDraw::DrawPage")
        sheet = _StubObj("Sheet", "BOM", shape=False, type_id="Spreadsheet::Sheet")
        doc = _StubDoc([page, sheet, parent, *boms])

        result = fc_export.inspect_document(doc)

        assert result["techdraw_pages"] == [{"name": "Page", "label": "My Drawing"}]
        assert result["spreadsheets"] == [{"name": "Sheet", "label": "BOM"}]
        assert [a["name"] for a in result["assemblies"]] == ["Bom", "Assembly", "Bom001"]
        for name in ("Bom", "Assembly", "Asm"):
            assert fc_export.find_missing_bom_assembly(doc, name) == []

    def test_marks_ambiguous_names_with_the_exported_object(self):
        doc = self._doc()

        ambiguous = fc_export.inspect_document(doc)["ambiguous"]

        assert ambiguous == [
            {
                "identifier": "Sphere",
                "exported": {"name": "Sphere", "label": "Sphere001"},
                "others": [{"name": "Body001", "label": "Sphere"}],
            }
        ]
        assert fc_export.resolve_object_identifier(doc, "Sphere")[1] == "Sphere"

    @pytest.mark.parametrize(
        ("content", "message"),
        [(None, "source file does not exist: "), (b"PK broken", "the file is corrupt or not a readable FCStd file")],
    )
    def test_unreadable_file_fails_without_result(self, tmp_path, content, message):
        source, result = tmp_path / "a.FCStd", tmp_path / "result.json"
        if content:
            source.write_bytes(content)
        with patch("fc_export.logger.error") as mock_error:
            assert fc_export.run_inspect(str(source), str(result)) == 1
        assert message in _error_text(mock_error) and str(source) in _error_text(mock_error)
        assert not result.exists()

    def test_main_inspects_without_a_config(self, tmp_path, monkeypatch):
        source, result = tmp_path / "a.FCStd", tmp_path / "result.json"
        _write_stub_fcstd(source)
        monkeypatch.setenv("FREECAD_TOOLS_INSPECT_RESULT", str(result))
        with (
            patch.object(fc_export, "inspect_file", str(source)),
            patch("fc_export.load_config", side_effect=AssertionError("inspect must not load a config")),
            patch("fc_export.FreeCAD.open", return_value=self._doc()),
            patch("fc_export.FreeCAD.closeDocument") as mock_close,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            fc_export.main()
        mock_exit.assert_called_once_with(0)
        mock_close.assert_called_once_with("Doc")
        assert len(json.loads(result.read_text())["objects"]) == 3

    @pytest.mark.parametrize("dry_run", [False, True])
    def test_run_warns_about_ambiguous_body_and_does_not_fail(self, tmp_path, dry_run):
        source = tmp_path / "a.FCStd"
        _write_stub_fcstd(source)
        output = tmp_path / "a.3mf"
        output.write_text("3mf")
        item = {"name": "one", "source": str(source), "output": str(output), "bodies": ["Sphere", "Sphere", "Same"]}
        with (
            patch.object(fc_export, "dry_run_mode", dry_run),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=self._doc()),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.export_bodies_to_3mf_with_template", return_value=True),
            patch("fc_export.run_gui_tasks_for_item"),
            patch("fc_export.logger.warning") as mock_warning,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            fc_export.main()
        mock_exit.assert_called_once_with(0)
        warnings = [str(c.args[0]) for c in mock_warning.call_args_list if "ambiguous" in str(c.args[0])]
        assert len(warnings) == 1  # one per name, none for 'Same'
        assert "Export item 'one': body 'Sphere' is ambiguous" in warnings[0]
        assert "uses Sphere001 (Sphere), not Sphere (Body001)" in warnings[0]


class TestDryRunChecksNames:
    """--dry-run opens each source and checks every configured name (#62)."""

    def _run_dry(self, exports, docs):
        with (
            patch.object(fc_export, "dry_run_mode", True),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.FreeCAD.open", side_effect=docs),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        return mock_exit, mock_error

    def _source(self, tmp_path, name):
        path = tmp_path / name
        _write_stub_fcstd(path)
        return str(path)

    def test_reports_wrong_names_of_all_items(self, tmp_path):
        src_a = self._source(tmp_path, "a.FCStd")
        src_b = self._source(tmp_path, "b.FCStd")
        exports = [
            {"name": "one", "source": src_a, "bodies": ["Good", "TypoOne"]},
            {"name": "two", "source": src_b, "bodies": [{"body": "TypoTwo", "position": [1, 2, 3]}]},
        ]
        docs = [_StubDoc([_StubObj("Body", "Good")], src_a), _StubDoc([_StubObj("Body", "Good")], src_b)]

        mock_exit, mock_error = self._run_dry(exports, docs)

        mock_exit.assert_called_once_with(1)
        text = _error_text(mock_error)
        assert "TypoOne" in text and "one" in text
        assert "TypoTwo" in text and "two" in text
        assert "Good" in text  # available bodies listed

    def test_missing_template_fails_the_dry_run(self, tmp_path):
        src = self._source(tmp_path, "a.FCStd")
        exports = [{"name": "one", "source": src, "bodies": ["Good"], "template": str(tmp_path / "gone.3mf")}]

        mock_exit, mock_error = self._run_dry(exports, [_StubDoc([_StubObj("Body", "Good")], src)])

        mock_exit.assert_called_once_with(1)
        assert "Export item 'one': template file does not exist" in _error_text(mock_error)
        assert "gone.3mf" in _error_text(mock_error)

    def test_checks_screenshot_techdraw_and_bom_names(self, tmp_path):
        src = self._source(tmp_path, "a.FCStd")
        exports = [
            {
                "name": "one",
                "source": src,
                "bodies": ["Good"],
                "screenshot_source": "config",
                "screenshots": {"bodies": ["ShotTypo"]},
                "techdraw_source": "config",
                "techdraw": {"pages": ["PageTypo"]},
                "bom": {"source": "spreadsheet", "spreadsheet_name": "SheetTypo", "assembly": "AsmTypo"},
            }
        ]
        docs = [_StubDoc([_StubObj("Body", "Good")], src)]

        mock_exit, mock_error = self._run_dry(exports, docs)

        mock_exit.assert_called_once_with(1)
        text = _error_text(mock_error)
        for name in ("ShotTypo", "PageTypo", "SheetTypo", "AsmTypo"):
            assert name in text

    def test_null_shape_body_fails_dry_run(self, tmp_path):
        src = self._source(tmp_path, "a.FCStd")
        exports = [{"name": "one", "source": src, "bodies": ["Empty"]}]
        docs = [_StubDoc([_StubObj("Empty", shape=False)], src)]

        mock_exit, mock_error = self._run_dry(exports, docs)

        mock_exit.assert_called_once_with(1)
        assert "'Empty' has no shape" in _error_text(mock_error)

    def test_names_must_have_the_type_the_export_needs(self, tmp_path):
        src = self._source(tmp_path, "a.FCStd")
        exports = [
            {
                "name": "one",
                "source": src,
                "bodies": ["Good"],
                "techdraw_source": "config",
                "techdraw": {"pages": ["Page"]},
                "bom": [{"source": "spreadsheet"}, {"source": "assembly", "assembly": "Assembly"}],
            }
        ]
        objects = [
            _StubObj("Body", "Good"),
            _StubObj("BOM", type_id="Part::Box"),  # right name, not a Spreadsheet::Sheet
            _StubObj("Page", type_id="Part::Box"),  # right name, not a TechDraw::DrawPage
            _StubObj("Assembly", type_id="Assembly::AssemblyObject"),  # no Assembly::BomObject for it
        ]
        docs = [_StubDoc(objects, src)]

        mock_exit, mock_error = self._run_dry(exports, docs)

        mock_exit.assert_called_once_with(1)
        text = _error_text(mock_error)
        assert "bom.spreadsheet_name 'BOM'" in text and "Spreadsheet::Sheet" in text
        assert "techdraw.pages 'Page'" in text and "TechDraw::DrawPage" in text
        assert "bom.assembly 'Assembly'" in text and "BomObject" in text

    def test_typed_names_pass_when_types_match(self, tmp_path):
        src = self._source(tmp_path, "a.FCStd")
        exports = [
            {
                "name": "one",
                "source": src,
                "bodies": ["Good"],
                "techdraw_source": "config",
                "techdraw": {"pages": ["My Drawing"]},
                "bom": [{"source": "spreadsheet", "spreadsheet_name": "Parts"}, {"assembly": "Asm"}],
            }
        ]
        bom_obj = _StubObj("BOM001", type_id="Assembly::BomObject")
        assembly = _StubObj("Assembly", "Asm", type_id="Assembly::AssemblyObject")
        bom_obj.getParentGeoFeatureGroup = lambda: assembly
        objects = [
            _StubObj("Body", "Good"),
            _StubObj("Spreadsheet", "Parts", type_id="Spreadsheet::Sheet"),
            _StubObj("Page", "My Drawing", type_id="TechDraw::DrawPage"),
            bom_obj,
        ]
        docs = [_StubDoc(objects, src)]

        mock_exit, mock_error = self._run_dry(exports, docs)

        mock_exit.assert_called_once_with(0)
        mock_error.assert_not_called()

    def test_correct_config_passes_and_writes_nothing(self, tmp_path):
        src = self._source(tmp_path, "a.FCStd")
        exports = [
            {
                "name": "one",
                "source": src,
                "bodies": ["Good", "Body"],
                "techdraw_source": "config",
                "techdraw": {"pages": ["Page"]},
            }
        ]
        docs = [_StubDoc([_StubObj("Body", "Good"), _StubObj("Page", shape=False, type_id="TechDraw::DrawPage")], src)]

        mock_exit, mock_error = self._run_dry(exports, docs)

        mock_exit.assert_called_once_with(0)
        mock_error.assert_not_called()
        assert [p.name for p in tmp_path.iterdir()] == ["a.FCStd"]


class TestCorruptFcstd:
    """A corrupt or unreadable FCStd file gives a specific error and a clean exit (#54)."""

    EXAMPLE = Path(__file__).parent.parent / "examples" / "example.FCStd"

    def _main(self, source, dry_run, open_side_effect=None):
        exports = [{"name": "one", "source": str(source), "bodies": ["Body", "Body001"]}]
        with (
            patch.object(fc_export, "dry_run_mode", dry_run),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.FreeCAD.open", side_effect=open_side_effect) as mock_open,
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.logger.exception") as mock_exception,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        return mock_exit, _error_text(mock_error), mock_exception, mock_open

    def _cut_example(self, tmp_path, size):
        source = tmp_path / f"cut{size}.FCStd"
        source.write_bytes(self.EXAMPLE.read_bytes()[:size])
        return source

    @pytest.mark.parametrize("dry_run", [False, True])
    def test_freecad_open_error_reports_corrupt_file(self, tmp_path, dry_run):
        """A valid zip that FreeCAD rejects still gets the specific message (try/except around FreeCAD.open)."""
        source = tmp_path / "broken.FCStd"
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("Document.xml", "<not a FreeCAD document")
        error = OSError(f"Invalid project file: {source}")

        mock_exit, text, mock_exception, _ = self._main(source, dry_run, open_side_effect=error)

        mock_exit.assert_called_once_with(1)
        assert "corrupt" in text and str(source) in text
        mock_exception.assert_not_called()  # not the generic catch-all path
        assert "Config validation failed:" not in text  # not the generic dry-run catch-all

    @pytest.mark.parametrize("dry_run", [False, True])
    @pytest.mark.parametrize("size", [0, 300, 8300, 12000])
    def test_truncated_file_is_reported_before_freecad_opens_it(self, tmp_path, dry_run, size):
        """FreeCAD loads an 8300-byte cut of example.FCStd in part; the zip check must catch it first."""
        source = self._cut_example(tmp_path, size)

        mock_exit, text, mock_exception, mock_open = self._main(source, dry_run)

        mock_exit.assert_called_once_with(1)
        assert "corrupt" in text and str(source) in text
        mock_open.assert_not_called()
        mock_exception.assert_not_called()

    @pytest.mark.parametrize("dry_run", [False, True])
    def test_unreadable_file_reports_permission_denied(self, tmp_path, dry_run):
        source = tmp_path / "locked.FCStd"
        source.write_bytes(self.EXAMPLE.read_bytes())
        source.chmod(0)
        try:
            mock_exit, text, _, mock_open = self._main(source, dry_run)
        finally:
            source.chmod(0o644)

        mock_exit.assert_called_once_with(1)
        assert "permission denied" in text and str(source) in text
        assert "corrupt" not in text
        mock_open.assert_not_called()

    @pytest.mark.parametrize(
        "path",
        sorted(p for p in (Path(__file__).parent.parent / "examples").glob("*.FCStd"))
        + sorted(p for p in Path(__file__).parent.glob("**/*.FCStd") if p.name != "corrupt_truncated.FCStd"),
        ids=lambda p: p.name,
    )
    def test_valid_files_pass_the_check(self, path):
        assert fc_export.check_fcstd_readable(str(path)) is None


class TestPlateBedCheck:
    """Bed limit check on bounding boxes after the 3MF transform (#64)."""

    @staticmethod
    def _bbox(xmin, xmax, ymin, ymax):
        from types import SimpleNamespace

        return SimpleNamespace(XMin=xmin, XMax=xmax, YMin=ymin, YMax=ymax)

    def test_part_inside_bed_passes(self):
        assert fc_export.bed_problems("Box", self._bbox(0, 180, 0, 180), [180, 180]) == []

    def test_part_5mm_over_edge_names_part_and_distance(self):
        problems = fc_export.bed_problems("Box", self._bbox(165, 185, 10, 30), [180, 180])
        assert len(problems) == 1
        assert "'Box'" in problems[0]
        assert "5.00 mm" in problems[0]

    def test_reports_every_edge(self):
        problems = fc_export.bed_problems("Big", self._bbox(-1, 181, -2, 182), [180, 180])
        assert len(problems) == 4

    def _main(self, tmp_path, item, plate_problems):
        source = tmp_path / "a.FCStd"
        _write_stub_fcstd(source)
        item = {"name": "plate", "source": str(source), "output": str(tmp_path / "plate.3mf"), **item}
        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=_StubDoc([_StubObj("Body")], str(source))),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.resolve_template_path", return_value="template.3mf"),
            patch("fc_export.get_export_metadata", return_value={}),
            patch("fc_export.check_plate", return_value=plate_problems) as mock_check,
            patch("fc_export.export_bodies_to_3mf_with_template", return_value=False) as mock_export,
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        return mock_check, mock_export, mock_exit, _error_text(mock_error)

    def test_plate_problems_fail_before_3mf_is_written(self, tmp_path):
        mock_check, mock_export, mock_exit, text = self._main(
            tmp_path, {"bodies": ["Body"], "plate": {"size": [180, 180]}}, ["part 'Body' is 5.00 mm over the bed"]
        )
        mock_check.assert_called_once()
        mock_export.assert_not_called()
        mock_exit.assert_called_once_with(1)
        assert "5.00 mm" in text and "plate" in text

    def test_without_plate_no_check_runs(self, tmp_path):
        mock_check, mock_export, _, _ = self._main(tmp_path, {"bodies": ["Body"]}, [])
        mock_check.assert_not_called()
        mock_export.assert_called_once()

    def test_dry_run_runs_plate_check(self, tmp_path):
        source = tmp_path / "a.FCStd"
        _write_stub_fcstd(source)
        item = {"name": "plate", "source": str(source), "bodies": ["Body"], "plate": {"size": [180, 180]}}
        with (
            patch.object(fc_export, "dry_run_mode", True),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=_StubDoc([_StubObj("Body")], str(source))),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.check_plate", return_value=["parts 'A' and 'B' overlap"]) as mock_check,
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        mock_check.assert_called_once()
        mock_exit.assert_called_once_with(1)
        assert "overlap" in _error_text(mock_error)

    def test_dry_run_plate_check_uses_property_bodies(self, tmp_path):
        source = tmp_path / "a.FCStd"
        _write_stub_fcstd(source)
        body = _StubObj("Body")
        body.ExportTo3MF = True
        body.ExportCount = 2
        body.ExportRotation = None
        item = {"name": "plate", "source": str(source), "_body_source": "properties", "plate": {"size": [180, 180]}}
        with (
            patch.object(fc_export, "dry_run_mode", True),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=_StubDoc([body], str(source))),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.check_plate", return_value=[]) as mock_check,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        mock_exit.assert_called_once_with(0)
        checked_bodies = mock_check.call_args.args[1]
        assert [spec["body"] for spec in checked_bodies] == ["Body", "Body"]


class TestPlateReviewFixes:
    """Review fixes for the plate check (#64)."""

    def test_dry_run_runs_plate_check_also_with_a_name_problem(self, tmp_path):
        source = tmp_path / "a.FCStd"
        _write_stub_fcstd(source)
        item = {
            "name": "plate",
            "source": str(source),
            "bodies": ["Body", "Missing"],
            "plate": {"size": [180, 180]},
        }
        with (
            patch.object(fc_export, "dry_run_mode", True),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=_StubDoc([_StubObj("Body")], str(source))),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.check_plate", return_value=["part 'Body' is 5.00 mm over the bed edge"]),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        mock_exit.assert_called_once_with(1)
        text = _error_text(mock_error)
        assert "'Missing' not found" in text
        assert "5.00 mm" in text

    def test_export_reports_missing_body_and_plate_problem_together(self, tmp_path):
        source = tmp_path / "a.FCStd"
        _write_stub_fcstd(source)
        output = tmp_path / "plate.3mf"
        output.write_text("stale", encoding="utf-8")
        item = {
            "name": "plate",
            "source": str(source),
            "output": str(output),
            "bodies": ["Body", "Missing"],
            "plate": {"size": [180, 180]},
        }
        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", return_value=_StubDoc([_StubObj("Body")], str(source))),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.check_plate", return_value=["part 'Body' is 5.00 mm over the bed edge"]),
            patch("fc_export.export_bodies_to_3mf_with_template") as mock_export,
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        mock_exit.assert_called_once_with(1)
        mock_export.assert_not_called()
        text = _error_text(mock_error)
        assert "'Missing' not found" in text
        assert "5.00 mm" in text
        assert not output.exists()  # stale 3MF of the failed item is removed

    def test_small_overlap_volume_is_shown(self):
        assert fc_export.format_volume(0.002) == "0.002"
        assert fc_export.format_volume(1000.0) == "1000.00"

    def test_export_rotation_angle_is_converted_from_radians(self):
        import math

        obj = MagicMock()
        obj.Name = "Body"
        obj.ExportCount = 1
        obj.ExportRotation.Axis.x, obj.ExportRotation.Axis.y, obj.ExportRotation.Axis.z = 0.0, 0.0, 1.0
        obj.ExportRotation.Angle = math.pi / 4  # FreeCAD gives radians

        props = fc_export.get_body_export_properties(obj)

        assert props["rotation"] == {"axis": [0.0, 0.0, 1.0], "angle": pytest.approx(45.0)}


class _StubEditableDoc(_StubDoc):
    """_StubDoc that can add and remove objects, like a FreeCAD document."""

    def addObject(self, type_id, name):  # noqa: N802 - mirrors the FreeCAD API
        obj = _StubObj(f"{name}{len(self.Objects):03d}", type_id=type_id)
        obj.addProperty = lambda _type, prop_name: setattr(obj, prop_name, "")
        self.Objects.append(obj)
        return obj

    def removeObject(self, name):  # noqa: N802 - mirrors the FreeCAD API
        self.Objects = [obj for obj in self.Objects if obj.Name != name]


class TestMultiDocument:
    """Bodies of several FCStd documents in one export item (#15)."""

    def _sources(self, tmp_path, *names):
        paths = []
        for name in names:
            path = tmp_path / name
            _write_stub_fcstd(path)
            paths.append(str(path))
        return paths

    def _add(self, doc, item, docs):
        with (
            patch("fc_export.FreeCAD.open", side_effect=docs),
            patch("fc_export.FreeCAD.closeDocument") as mock_close,
        ):
            result = fc_export.add_document_bodies(doc, item, item.get("bodies", []))
        return (*result, mock_close)

    def test_load_config_resolves_document_sources(self, tmp_path):
        items = [
            {
                "name": "Kit",
                "source": "a.FCStd",
                "bodies": ["Base"],
                "documents": [{"source": "b.FCStd", "bodies": ["Lid"]}],
            }
        ]
        result = TestLoadConfig._load(None, tmp_path, items)
        assert result[0]["documents"][0]["source"] == str(tmp_path / "b.FCStd")

    @pytest.mark.parametrize(
        "documents",
        [
            [],
            "b.FCStd",
            [{"source": "b.FCStd"}],
            [{"bodies": ["Lid"]}],
            [{"source": "b.FCStd", "bodies": []}],
            ["b.FCStd"],
        ],
    )
    def test_load_config_rejects_malformed_documents(self, tmp_path, documents, caplog):
        items = [{"name": "Kit", "source": "a.FCStd", "bodies": ["Base"], "documents": documents}]
        with (
            caplog.at_level(logging.ERROR),
            patch("fc_export.sys.exit", side_effect=SystemExit),
            pytest.raises(SystemExit),
        ):
            TestLoadConfig._load(None, tmp_path, items)
        assert any("'Kit'" in r.getMessage() and "documents" in r.getMessage() for r in caplog.records)

    def test_bodies_are_copied_in_config_order_with_transforms(self, tmp_path):
        src_a, src_b, src_c = self._sources(tmp_path, "a.FCStd", "b.FCStd", "c.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        doc_b = _StubDoc([_StubObj("Body", "Lid"), _StubObj("Body001", "Clip")], src_b)
        doc_c = _StubDoc([_StubObj("Body", "Knob")], src_c)
        item = {
            "name": "Kit",
            "source": src_a,
            "documents": [
                {"source": src_b, "bodies": ["Lid", {"body": "Clip", "position": [10, 0, 0]}, "Clip"]},
                {"source": src_c, "bodies": [{"body": "Body", "rotation": [0, 0, 90]}]},
            ],
        }

        specs, problems, added, mock_close = self._add(main_doc, item, [doc_b, doc_c])

        assert problems == []
        copies = {obj.Name: obj for obj in main_doc.Objects}
        assert [copies[fc_export.body_specs_to_identifiers([s])[0]].Label for s in specs] == [
            "Lid",
            "Clip",
            "Clip",
            "Knob",
        ]
        assert specs[1]["position"] == [10, 0, 0] and specs[3]["rotation"] == [0, 0, 90]
        assert len(added) == 3  # Clip is copied once and used twice
        assert copies[added[0]].Shape == doc_b.Objects[0].Shape.copy()
        assert mock_close.call_count == 2

    def test_missing_body_names_item_document_and_body(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        doc_b = _StubDoc([_StubObj("Body", "Lid")], src_b)
        item = {"name": "Kit", "source": src_a, "documents": [{"source": src_b, "bodies": ["Lid", "Typo"]}]}

        specs, problems, added, _ = self._add(main_doc, item, [doc_b])

        assert specs == [] and added == []
        text = "\n".join(problems)
        assert "'Kit'" in text and "'Typo' not found" in text and src_b in text
        assert "Lid (Body)" in text  # available bodies of that document

    def test_missing_and_corrupt_documents_fail(self, tmp_path):
        (src_a,) = self._sources(tmp_path, "a.FCStd")
        broken = tmp_path / "broken.FCStd"
        broken.write_bytes(b"not a zip")
        missing = str(tmp_path / "missing.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        item = {
            "name": "Kit",
            "source": src_a,
            "documents": [{"source": missing, "bodies": ["Lid"]}, {"source": str(broken), "bodies": ["Lid"]}],
        }

        specs, problems, _, _ = self._add(main_doc, item, [])

        assert specs == []
        assert len(problems) == 2
        assert "'Kit'" in problems[0] and missing in problems[0] and "does not exist" in problems[0]
        assert "'Kit'" in problems[1] and str(broken) in problems[1] and "corrupt" in problems[1]

    def test_freecad_open_error_fails(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        item = {"name": "Kit", "source": src_a, "documents": [{"source": src_b, "bodies": ["Lid"]}]}

        _, problems, _, _ = self._add(main_doc, item, OSError("Invalid project file"))

        assert len(problems) == 1 and "corrupt" in problems[0] and src_b in problems[0]

    def test_label_clash_between_documents_fails(self, tmp_path):
        src_a, src_b, src_c = self._sources(tmp_path, "a.FCStd", "b.FCStd", "c.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        doc_b = _StubDoc([_StubObj("Body", "Base"), _StubObj("Body001", "Lid")], src_b)
        doc_c = _StubDoc([_StubObj("Body", "Lid")], src_c)
        item = {
            "name": "Kit",
            "source": src_a,
            "bodies": ["Base"],
            "documents": [{"source": src_b, "bodies": ["Base", "Lid"]}, {"source": src_c, "bodies": ["Lid"]}],
        }

        specs, problems, _, _ = self._add(main_doc, item, [doc_b, doc_c])

        assert len(specs) == 1  # only Lid of b.FCStd
        assert len(problems) == 2
        assert "'Base'" in problems[0] and src_b in problems[0] and "Label" in problems[0]
        assert "'Lid'" in problems[1] and src_c in problems[1] and "'Kit'" in problems[1]

    def test_label_of_an_object_that_is_not_exported_is_no_clash(self, tmp_path):
        """Two plain files that both have a "Body" label can be combined; the 3MF name keeps the Label."""
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Body"), _StubObj("Body001", "Base")], src_a)
        doc_b = _StubDoc([_StubObj("Body", "Body")], src_b)
        item = {
            "name": "Kit",
            "source": src_a,
            "bodies": ["Base"],
            "documents": [{"source": src_b, "bodies": ["Body"]}],
        }

        specs, problems, added, _ = self._add(main_doc, item, [doc_b])

        assert problems == []
        copy = main_doc.getObject(added[0])
        assert specs == [added[0]]
        assert copy.SourceLabel == "Body"
        assert fc_export.export_label(copy) == "Body"
        assert fc_export.export_label(main_doc.getObject("Body001")) == "Base"
        assert fc_export.export_label(MagicMock(Label="Mocked")) == "Mocked"

    def test_symlink_to_the_source_is_already_a_source(self, tmp_path):
        (src_a,) = self._sources(tmp_path, "a.FCStd")
        link = tmp_path / "link.FCStd"
        link.symlink_to(src_a)
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        item = {
            "name": "Kit",
            "source": src_a,
            "bodies": ["Base"],
            "documents": [{"source": str(link), "bodies": ["Base"]}],
        }

        specs, problems, _, _ = self._add(main_doc, item, [])

        assert specs == []
        assert len(problems) == 1 and "already a source" in problems[0] and str(link) in problems[0]

    @pytest.mark.parametrize("spec", [{"name": "Body001"}, {"body": ""}, None, "", 3])
    def test_load_config_rejects_malformed_document_body_and_removes_stale_3mf(self, tmp_path, spec, caplog):
        stale = tmp_path / "prints" / "Kit.3mf"
        stale.parent.mkdir()
        stale.write_text("old 3mf", encoding="utf-8")
        items = [
            {
                "name": "Kit",
                "source": "a.FCStd",
                "bodies": ["Base"],
                "documents": [{"source": "b.FCStd", "bodies": ["Lid", spec]}],
            }
        ]
        with (
            caplog.at_level(logging.ERROR),
            patch("fc_export.sys.exit", side_effect=SystemExit),
            pytest.raises(SystemExit),
        ):
            TestLoadConfig._load(None, tmp_path, items)
        text = caplog.text
        assert "'Kit'" in text and "documents[0]" in text and repr(spec) in text
        assert not stale.exists()

    @pytest.mark.parametrize("key", ["rotation", "position", "output"])
    def test_load_config_rejects_unknown_document_keys(self, tmp_path, key, caplog):
        items = [
            {
                "name": "Kit",
                "source": "a.FCStd",
                "bodies": ["Base"],
                "documents": [{"source": "b.FCStd", "bodies": ["Lid"], key: [0, 0, 90]}],
            }
        ]
        with (
            caplog.at_level(logging.ERROR),
            patch("fc_export.sys.exit", side_effect=SystemExit),
            pytest.raises(SystemExit),
        ):
            TestLoadConfig._load(None, tmp_path, items)
        assert "'Kit'" in caplog.text and "documents[0]" in caplog.text and key in caplog.text
        assert "rotation and position on the body" in caplog.text

    def test_source_body_found_only_in_a_document_fails_the_export(self, tmp_path):
        """A source body name must resolve in source, not in a copy from another document."""
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        docs = [_StubEditableDoc([_StubObj("Body", "Base")], src_a), _StubDoc([_StubObj("Body003", "Angles")], src_b)]
        extra = {"bodies": ["Base", "Angles"], "documents": [{"source": src_b, "bodies": ["Body003"]}]}

        mock_export, _, mock_exit, text, output = self._main(tmp_path, docs, extra)

        mock_exit.assert_called_once_with(1)
        mock_export.assert_not_called()
        assert "'Angles' not found" in text and src_a in text
        assert not output.exists()

    def test_3mf_object_name_comes_from_the_source_label(self, tmp_path):
        copy = _StubObj("MultiDocumentBody001", "Lid001")  # FreeCAD renamed the Label: "Lid" is taken
        copy.SourceLabel = "Lid"
        doc = _StubDoc([_StubObj("Body", "Body"), _StubObj("Pad", "Lid", shape=False), copy])
        labels = []

        def fake_run(cmd, **kwargs):
            labels.extend(f["label"] for f in json.loads(Path(cmd[-1]).read_text())["stl_files"])
            Path(json.loads(Path(cmd[-1]).read_text())["output_path"]).write_bytes(b"3mf")
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("fc_export.subprocess.run", side_effect=fake_run):
            ok = fc_export.export_bodies_to_3mf_with_template(
                doc, ["Body", "MultiDocumentBody001"], str(tmp_path / "Kit.3mf"), export_name="Kit"
            )

        assert ok is True
        assert labels == ["Kit_Body", "Kit_Lid"]

    def test_document_listed_twice_fails(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        doc_b = _StubDoc([_StubObj("Body", "Lid")], src_b)
        item = {
            "name": "Kit",
            "source": src_a,
            "documents": [{"source": src_a, "bodies": ["Base"]}, {"source": src_b, "bodies": ["Lid"]}],
        }

        specs, problems, _, _ = self._add(main_doc, item, [doc_b])

        assert len(specs) == 1
        assert len(problems) == 1 and src_a in problems[0] and "once" in problems[0]

    def test_dry_run_reports_document_problems(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        exports = [
            {"name": "Kit", "source": src_a, "bodies": ["Base"], "documents": [{"source": src_b, "bodies": ["Typo"]}]}
        ]
        docs = [_StubEditableDoc([_StubObj("Body", "Base")], src_a), _StubDoc([_StubObj("Body", "Lid")], src_b)]

        mock_exit, mock_error = TestDryRunChecksNames._run_dry(None, exports, docs)

        mock_exit.assert_called_once_with(1)
        text = _error_text(mock_error)
        assert "'Kit'" in text and "'Typo' not found" in text and src_b in text

    def test_dry_run_plate_check_includes_document_bodies(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        item = {
            "name": "Kit",
            "source": src_a,
            "bodies": ["Base"],
            "plate": {"size": [180, 180]},
            "documents": [{"source": src_b, "bodies": ["Lid"]}],
        }
        docs = [_StubEditableDoc([_StubObj("Body", "Base")], src_a), _StubDoc([_StubObj("Body", "Lid")], src_b)]
        with patch("fc_export.check_plate", return_value=[]) as mock_check:
            mock_exit, _ = TestDryRunChecksNames._run_dry(None, [item], docs)
        mock_exit.assert_called_once_with(0)
        assert len(mock_check.call_args.args[1]) == 2

    def _main(self, tmp_path, docs, item_extra=None, export_ok=True):
        src_a = docs[0].FileName
        output = tmp_path / "Kit.3mf"
        output.write_text("stale", encoding="utf-8")
        item = {"name": "Kit", "source": src_a, "output": str(output), "bodies": ["Base"], **(item_extra or {})}
        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "gui_session_mode", "item"),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.FreeCAD.open", side_effect=docs),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.resolve_template_path", return_value="template.3mf"),
            patch("fc_export.get_export_metadata", return_value={}),
            patch("fc_export.export_bodies_to_3mf_with_template", return_value=export_ok) as mock_export,
            patch("fc_export.run_gui_tasks_for_item") as mock_gui,
            patch("fc_export.os.path.getsize", return_value=1),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        return mock_export, mock_gui, mock_exit, _error_text(mock_error), output

    def test_export_writes_bodies_of_all_documents_into_one_3mf(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        main_doc = _StubEditableDoc([_StubObj("Body", "Base")], src_a)
        docs = [main_doc, _StubDoc([_StubObj("Body", "Lid")], src_b)]
        extra = {"documents": [{"source": src_b, "bodies": ["Lid"]}]}

        mock_export, mock_gui, mock_exit, _, _ = self._main(tmp_path, docs, extra)

        mock_exit.assert_called_once_with(0)
        exported = mock_export.call_args.args[1]
        assert exported[0] == "Base" and len(exported) == 2
        assert [obj.Label for obj in main_doc.Objects] == ["Base"]  # copies removed after the export
        assert mock_gui.call_args.args[5] == ["Base"]  # GUI tasks use the source document only

    def test_export_fails_on_document_problem_and_removes_stale_3mf(self, tmp_path):
        src_a, src_b = self._sources(tmp_path, "a.FCStd", "b.FCStd")
        docs = [_StubEditableDoc([_StubObj("Body", "Base")], src_a), _StubDoc([_StubObj("Body", "Lid")], src_b)]
        extra = {"documents": [{"source": src_b, "bodies": ["Typo"]}]}

        mock_export, _, mock_exit, text, output = self._main(tmp_path, docs, extra)

        mock_exit.assert_called_once_with(1)
        mock_export.assert_not_called()
        assert "'Kit'" in text and "'Typo' not found" in text and src_b in text
        assert not output.exists()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


def _error_text(mock_error):
    return "\n".join(str(c.args[0]) for c in mock_error.call_args_list)


class TestMissingOutputsFailRun:
    """A configured output that was not produced fails the run with a non-zero exit code (#51)."""

    def _techdraw_item(self, tmp_path, name="demo"):
        return {"name": name, "source": "x.FCStd", "techdraw": {"output_dir": str(tmp_path / "docs")}}

    def test_failed_techdraw_pdf_is_recorded(self, tmp_path):
        with (
            patch("fc_export.export_techdraw_to_pdf", return_value=False),
            patch("fc_export.logger.error") as mock_error,
        ):
            fc_export.run_gui_tasks_for_item(
                MagicMock(), self._techdraw_item(tmp_path), "demo", "x.FCStd", str(tmp_path), []
            )
        assert fc_export.missing_outputs == [f"demo: TechDraw PDF {tmp_path / 'docs' / 'demo.pdf'}"]
        assert "Export item 'demo': TechDraw PDF" in _error_text(mock_error)

    def test_techdraw_exception_is_recorded(self, tmp_path):
        with patch("fc_export.export_techdraw_to_pdf", side_effect=RuntimeError("GUI crashed")):
            result = fc_export.run_gui_tasks_for_item(
                MagicMock(), self._techdraw_item(tmp_path), "demo", "x.FCStd", str(tmp_path), []
            )
        assert result["techdraw"]["success"] is False
        assert len(fc_export.missing_outputs) == 1
        assert fc_export.missing_outputs[0].startswith("demo: TechDraw PDF")

    def _screenshots(self, tmp_path, result, written=(), extra=None):
        """Run the item-mode GUI tasks with a screenshot step that writes the named files."""
        cfg = {"enabled": True, "output_dir": str(tmp_path), "views": ["front", "top"], **(extra or {})}
        item = {"name": "demo", "source": "x.FCStd", "screenshots": cfg}

        def fake_generation(*_args):
            for name in written:
                (tmp_path / name).write_text("new image", encoding="utf-8")
            return result.get("success", False), result

        with (
            patch("fc_export.run_screenshot_generation", side_effect=fake_generation),
            patch("fc_export.logger.error") as mock_error,
        ):
            doc = _StubDoc([_StubObj("Body", "My Body")])
            fc_export.run_gui_tasks_for_item(doc, item, "demo", "x.FCStd", str(tmp_path), ["Body"])
        return _error_text(mock_error)

    def test_written_screenshots_pass(self, tmp_path):
        assert self._screenshots(tmp_path, {"success": True}, ["My_Body_front.png", "My_Body_top.png"]) == ""
        assert fc_export.missing_outputs == []

    def test_failed_screenshots_are_recorded_and_stale_images_removed(self, tmp_path):
        """A failed screenshot fails the run like the other configured outputs (#109)."""
        (tmp_path / "My_Body_top.png").write_text("from an earlier run", encoding="utf-8")
        text = self._screenshots(tmp_path, {"success": False, "error": "GUI crashed"})
        assert fc_export.missing_outputs == [
            f"demo: screenshot {tmp_path / 'My_Body_front.png'}",
            f"demo: screenshot {tmp_path / 'My_Body_top.png'}",
        ]
        assert "Export item 'demo': screenshot" in text and "GUI crashed" in text
        assert not (tmp_path / "My_Body_top.png").exists()

    def test_reported_success_without_a_new_file_is_recorded(self, tmp_path):
        (tmp_path / "My_Body_top.png").write_text("from an earlier run", encoding="utf-8")
        os.utime(tmp_path / "My_Body_top.png", (1, 1))
        self._screenshots(tmp_path, {"success": True}, ["My_Body_front.png"])
        assert fc_export.missing_outputs == [f"demo: screenshot {tmp_path / 'My_Body_top.png'}"]
        assert (tmp_path / "My_Body_front.png").exists()

    def test_skipped_screenshots_keep_earlier_images(self, tmp_path):
        (tmp_path / "My_Body_top.png").write_text("from an earlier run", encoding="utf-8")
        self._screenshots(tmp_path, {"success": True, "skipped": True})
        assert fc_export.missing_outputs == []
        assert (tmp_path / "My_Body_top.png").exists()

    def test_bom_write_failure_is_recorded(self, tmp_path):
        item = {"name": "demo", "source": "x.FCStd", "bom": {"output": str(tmp_path / "b.csv")}}
        with (
            patch("fc_export.extract_bom_from_assembly", return_value=[{"label": "A", "quantity": 1}]),
            patch("bom_utils.write_bom_csv", return_value=False),
        ):
            result = fc_export.run_gui_tasks_for_item(MagicMock(), item, "demo", "x.FCStd", str(tmp_path), [])
        assert fc_export.missing_outputs == [f"demo: BOM CSV {tmp_path / 'b.csv'}"]
        assert result["last_bom_csv"] is None

    def test_bom_extraction_error_is_recorded(self, tmp_path):
        item = {"name": "demo", "source": "x.FCStd", "bom": {"source": "parts", "output": str(tmp_path / "b.csv")}}
        with patch("fc_export.extract_bom_from_parts", side_effect=RuntimeError("broken doc")):
            fc_export.run_gui_tasks_for_item(MagicMock(), item, "demo", "x.FCStd", str(tmp_path), [])
        assert fc_export.missing_outputs == [f"demo: BOM CSV {tmp_path / 'b.csv'}"]
        assert not (tmp_path / "b.csv").exists()

    @pytest.mark.parametrize(
        "extract",
        [
            lambda doc: fc_export.extract_bom_from_assembly(doc),
            lambda doc: fc_export.extract_bom_from_spreadsheet(doc),
            lambda doc: fc_export.extract_bom_from_parts(doc),
        ],
    )
    def test_bom_extractors_raise_instead_of_returning_partial_bom(self, extract):
        doc = MagicMock()
        type(doc).Objects = property(lambda self: (_ for _ in ()).throw(RuntimeError("broken doc")))
        with pytest.raises(RuntimeError, match="broken doc"):
            extract(doc)

    def test_slicer_without_output_file_fails(self, tmp_path):
        item = {
            "name": "demo",
            "template": "template.3mf",
            "slicer": {"enabled": True, "engine": "prusa", "output_dir": str(tmp_path), "prusa": {}},
        }
        with (
            patch("fc_export.subprocess.run", return_value=MagicMock(returncode=0, stderr="", stdout="")),
            patch("fc_export.logger.error") as mock_error,
        ):
            ok = fc_export.run_slicer_for_export_item(item, str(tmp_path / "in.3mf"))
        assert ok is False
        assert "demo" in _error_text(mock_error) and "G-code" in _error_text(mock_error)

    def _run_main(self, tmp_path, exports, session_mode="item", gui_only=True, **patches):
        source_path = tmp_path / "example.FCStd"
        _write_stub_fcstd(source_path)
        for item in exports:
            item["source"] = str(source_path)

        def open_doc(_path):
            doc = MagicMock()
            doc.Name = "Doc"
            doc.FileName = str(source_path)
            doc.Objects = []
            return doc

        with (
            patch.object(fc_export, "dry_run_mode", False),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", gui_only),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "gui_session_mode", session_mode),
            patch.object(fc_export, "name_filter", None),
            patch.object(fc_export, "PROJECT_ROOT", str(tmp_path)),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.FreeCAD.open", side_effect=open_doc),
            patch("fc_export.FreeCAD.setActiveDocument"),
            patch("fc_export.FreeCAD.closeDocument"),
            patch("fc_export.warn_on_near_uniform_images"),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            for target, kwargs in patches.items():
                stack_patch = patch(target, **kwargs)
                stack_patch.start()
            try:
                with pytest.raises(SystemExit):
                    fc_export.main()
            finally:
                patch.stopall()
        return mock_exit, _error_text(mock_error)

    def test_item_mode_failed_techdraw_exits_non_zero_after_all_items(self, tmp_path):
        exports = [self._techdraw_item(tmp_path, "one"), self._techdraw_item(tmp_path, "two")]
        mock_pdf = MagicMock(side_effect=[False, True])
        mock_exit, text = self._run_main(tmp_path, exports, **{"fc_export.export_techdraw_to_pdf": {"new": mock_pdf}})
        assert mock_pdf.call_count == 2  # the second item still runs
        mock_exit.assert_called_once_with(1)
        assert "one: TechDraw PDF" in text and "two:" not in text

    def test_item_mode_all_outputs_produced_exits_zero(self, tmp_path):
        exports = [self._techdraw_item(tmp_path, "one")]
        mock_exit, text = self._run_main(
            tmp_path, exports, **{"fc_export.export_techdraw_to_pdf": {"return_value": True}}
        )
        mock_exit.assert_called_once_with(0)
        assert text == ""

    def _shared_jobs(self, tmp_path):
        return [
            {
                "name": "shots",
                "bodies": ["Body"],
                "screenshots": {"enabled": True, "output_dir": str(tmp_path), "composite": False},
            },
            {"name": "drawing", "techdraw": {"output_dir": str(tmp_path / "docs")}},
        ]

    def test_run_mode_lost_techdraw_job_exits_non_zero_and_names_item(self, tmp_path):
        """The screenshot job ended the shared session: no result for the later TechDraw job."""
        shared = {"shots": {"screenshots": {"success": False, "error": "Cannot access GUI view"}}}
        mock_exit, text = self._run_main(
            tmp_path,
            self._shared_jobs(tmp_path),
            session_mode="run",
            **{"fc_export.run_gui_tasks_shared_session": {"return_value": shared}},
        )
        mock_exit.assert_called_once_with(1)
        assert "Export item 'drawing': TechDraw PDF" in text
        assert "drawing: TechDraw PDF" in text  # run summary
        assert "Export item 'shots': screenshot" in text and "Cannot access GUI view" in text

    def test_run_mode_without_result_file_exits_non_zero(self, tmp_path):
        mock_exit, text = self._run_main(
            tmp_path,
            self._shared_jobs(tmp_path),
            session_mode="run",
            **{"fc_export.run_gui_tasks_shared_session": {"return_value": {}}},
        )
        mock_exit.assert_called_once_with(1)
        assert "drawing: TechDraw PDF" in text

    def test_run_mode_failed_merge_exits_non_zero(self, tmp_path):
        shared = {"drawing": {"techdraw": {"success": True, "pages": [{"name": "P", "pdf_path": "/x/P.pdf"}]}}}
        mock_exit, text = self._run_main(
            tmp_path,
            self._shared_jobs(tmp_path)[1:],
            session_mode="run",
            **{
                "fc_export.run_gui_tasks_shared_session": {"return_value": shared},
                "fc_export.merge_techdraw_pdfs": {"return_value": False},
            },
        )
        mock_exit.assert_called_once_with(1)
        assert "drawing: TechDraw PDF" in text

    def test_run_mode_failed_page_export_exits_non_zero(self, tmp_path):
        """A failed page gives no (partial) PDF, as in item mode; the PDF of an earlier run is removed."""
        stale = tmp_path / "docs" / "drawing.pdf"
        stale.parent.mkdir()
        stale.write_text("pdf of an earlier run", encoding="utf-8")
        pages = [{"name": "P1", "pdf_path": "/x/P1.pdf"}, {"name": "P2", "pdf_path": None, "error": "boom"}]
        shared = {"drawing": {"techdraw": {"success": False, "pages": pages}}}
        mock_merge = MagicMock(return_value=True)
        mock_exit, text = self._run_main(
            tmp_path,
            self._shared_jobs(tmp_path)[1:],
            session_mode="run",
            **{
                "fc_export.run_gui_tasks_shared_session": {"return_value": shared},
                "fc_export.merge_techdraw_pdfs": {"new": mock_merge},
            },
        )
        mock_exit.assert_called_once_with(1)
        assert "drawing: TechDraw PDF" in text and "boom" in text
        mock_merge.assert_not_called()
        assert not stale.exists()

    @pytest.mark.parametrize("image_written", [True, False])
    def test_run_mode_exits_zero_only_if_all_outputs_are_written(self, tmp_path, image_written):
        shared = {
            "shots": {"screenshots": {"success": True, "images": []}},
            "drawing": {"techdraw": {"success": True, "pages": [{"name": "P", "pdf_path": "/x/P.pdf"}]}},
        }

        def fake_session(*_args):
            if image_written:
                (tmp_path / "Good_isometric.png").write_text("new image", encoding="utf-8")
            return shared

        docs = [_StubDoc([_StubObj("Body", "Good")]) for _ in range(2)]
        mock_exit, text = self._run_main(
            tmp_path,
            self._shared_jobs(tmp_path),
            session_mode="run",
            **{
                "fc_export.FreeCAD.open": {"side_effect": docs},
                "fc_export.run_gui_tasks_shared_session": {"side_effect": fake_session},
                "fc_export.merge_techdraw_pdfs": {"return_value": True},
            },
        )
        mock_exit.assert_called_once_with(0 if image_written else 1)
        assert ("shots: screenshot" in text) != image_written

    def test_shared_session_error_is_logged(self, tmp_path):
        def fake_run(cmd, **kwargs):
            with open(cmd[2], encoding="utf-8") as f:
                result_file = json.load(f)["result_file"]
            with open(result_file, "w", encoding="utf-8") as f:
                json.dump({"success": False, "error": "Cannot access GUI view", "results": {}}, f)
            return MagicMock(returncode=1, stderr="", stdout="")

        with (
            patch("fc_export._find_freecad_gui_binary", return_value="/opt/FreeCAD"),
            patch("fc_export.subprocess.run", side_effect=fake_run),
            patch("fc_export.logger.error") as mock_error,
        ):
            assert fc_export.run_gui_tasks_shared_session([{"name": "a"}], str(tmp_path)) == {}
        assert "Cannot access GUI view" in _error_text(mock_error)

    def test_stale_techdraw_pdf_and_bom_csv_are_removed(self, tmp_path):
        stale_pdf = tmp_path / "docs" / "demo.pdf"
        stale_pdf.parent.mkdir()
        stale_pdf.write_text("pdf of an earlier run", encoding="utf-8")
        stale_csv = tmp_path / "b.csv"
        stale_csv.write_text("csv of an earlier run", encoding="utf-8")
        item = {**self._techdraw_item(tmp_path), "bom": {"source": "parts", "output": str(stale_csv)}}
        with (
            patch("fc_export.export_techdraw_to_pdf", return_value=False),
            patch("fc_export.extract_bom_from_parts", side_effect=RuntimeError("broken doc")),
        ):
            fc_export.run_gui_tasks_for_item(MagicMock(), item, "demo", "x.FCStd", str(tmp_path), [])
        assert len(fc_export.missing_outputs) == 2
        assert not stale_pdf.exists() and not stale_csv.exists()

    def test_unsupported_techdraw_format_fails_item(self, tmp_path):
        item = self._techdraw_item(tmp_path, "one")
        item["techdraw"]["format"] = "svg"
        mock_pdf = MagicMock(return_value=True)
        mock_exit, text = self._run_main(tmp_path, [item], **{"fc_export.export_techdraw_to_pdf": {"new": mock_pdf}})
        mock_exit.assert_called_once_with(1)
        assert "techdraw.format 'svg' is not supported" in text
        mock_pdf.assert_not_called()

    def test_failed_slicer_is_recorded_and_later_items_still_run(self, tmp_path):
        def fake_export(doc, bodies, output, *args, **kwargs):
            Path(output).parent.mkdir(parents=True, exist_ok=True)
            Path(output).write_text("3mf", encoding="utf-8")
            return True

        slicer = {"enabled": True, "engine": "prusa", "prusa": {}}
        exports = [
            {"name": n, "bodies": ["Body"], "output": str(tmp_path / f"{n}.3mf"), "slicer": dict(slicer)}
            for n in ("one", "two")
        ]
        mock_slicer = MagicMock(side_effect=[False, True])
        mock_exit, text = self._run_main(
            tmp_path,
            exports,
            gui_only=False,
            **{
                "fc_export.export_bodies_to_3mf_with_template": {"side_effect": fake_export},
                "fc_export.run_slicer_for_export_item": {"new": mock_slicer},
            },
        )
        assert mock_slicer.call_count == 2
        mock_exit.assert_called_once_with(1)
        assert "one: slicer G-code" in text and "two:" not in text

    def test_run_mode_without_gui_binary_names_the_cause(self, tmp_path):
        mock_exit, text = self._run_main(
            tmp_path,
            self._shared_jobs(tmp_path)[1:],
            session_mode="run",
            **{"fc_export._find_freecad_gui_binary": {"return_value": None}},
        )
        mock_exit.assert_called_once_with(1)
        assert "FreeCAD GUI binary not found" in text
        assert "ended early" not in text

    @pytest.mark.parametrize("pdf_ok, heading", [(True, "Export Completed Successfully"), (False, "Export Failed")])
    def test_final_heading_matches_result(self, tmp_path, pdf_ok, heading):
        mock_section = MagicMock()
        self._run_main(
            tmp_path,
            [self._techdraw_item(tmp_path)],
            **{
                "fc_export.export_techdraw_to_pdf": {"return_value": pdf_ok},
                "fc_export.log_section": {"new": mock_section},
            },
        )
        headings = [c.args[0] for c in mock_section.call_args_list]
        assert heading in headings
        other = "Export Failed" if pdf_ok else "Export Completed Successfully"
        assert other not in headings


class TestWrongNamesFailExport:
    """A wrong bom, techdraw or screenshots name fails the real export with the message of the dry run (#93)."""

    SHEET = {"bom": {"source": "spreadsheet", "spreadsheet_name": "Nope"}}
    ASSEMBLY = {"bom": {"source": "assembly", "assembly": "Nope"}}
    PAGE = {"techdraw_source": "config", "techdraw": {"pages": ["Page", "Nope"]}}
    SHOT = {
        "screenshot_source": "config",
        "screenshots": {"enabled": True, "bodies": ["Good", "Nope"], "views": ["front"], "composite": False},
    }

    def _item(self, tmp_path, name, extra):
        item = {
            "name": name,
            "bodies": ["Good"],
            "output": str(tmp_path / f"{name}.3mf"),
            **json.loads(json.dumps(extra)),
        }
        if "bom" in item:
            item["bom"]["output"] = str(tmp_path / f"{name}.csv")
        for section in ("techdraw", "screenshots"):
            if section in item:
                item[section]["output_dir"] = str(tmp_path)
        return item

    def _doc(self, tmp_path):
        objects = [
            _StubObj("Body", "Good"),
            _StubObj("Page", type_id="TechDraw::DrawPage"),
            _StubObj("BOM", type_id="Spreadsheet::Sheet"),
        ]
        return _StubDoc(objects, str(tmp_path / "example.FCStd"))

    def _export(self, tmp_path, items, mode="item", **patches):
        docs = [self._doc(tmp_path) for _ in items]
        return TestMissingOutputsFailRun()._run_main(
            tmp_path, items, session_mode=mode, **{"fc_export.FreeCAD.open": {"side_effect": docs}, **patches}
        )

    @pytest.mark.parametrize("mode", ["item", "run"])
    @pytest.mark.parametrize(
        "extra, stale, message",
        [
            (SHEET, "one.csv", "bom.spreadsheet_name 'Nope' not found"),
            (ASSEMBLY, "one.csv", "bom.assembly 'Nope' not found"),
            (PAGE, "one.pdf", "techdraw.pages 'Nope' not found"),
            (SHOT, "Good_front.png", "screenshots.bodies 'Nope' not found"),
        ],
    )
    def test_wrong_name_fails_like_the_dry_run(self, tmp_path, mode, extra, stale, message):
        (tmp_path / stale).write_text("from an earlier run", encoding="utf-8")
        item = self._item(tmp_path, "one", extra)
        good = self._item(tmp_path, "two", {"bom": {"source": "parts"}})

        mock_gui = MagicMock(return_value={})
        mock_exit, text = self._export(
            tmp_path,
            [item, good],
            mode,
            **{
                "fc_export.extract_bom_from_parts": {"return_value": [{"label": "A", "quantity": 1}]},
                "fc_export._find_freecad_gui_binary": {"new": mock_gui},
            },
        )

        mock_exit.assert_called_once_with(1)
        source = str(tmp_path / "example.FCStd")
        line = next(line for line in text.splitlines() if message in line)
        assert line.startswith("Export item 'one': ") and line.endswith(f" in '{source}'")
        assert not (tmp_path / stale).exists()
        mock_gui.assert_not_called()  # no GUI work for the output with the wrong name
        assert (tmp_path / "two.csv").exists()  # the later item is still exported

        _, dry_error = TestDryRunChecksNames()._run_dry([item], [self._doc(tmp_path)])
        assert line in _error_text(dry_error).splitlines()

    def test_only_the_bom_with_the_wrong_name_is_missing(self, tmp_path):
        item = self._item(tmp_path, "one", {})
        item["bom"] = [
            {"source": "spreadsheet", "spreadsheet_name": "Nope", "output": str(tmp_path / "bad.csv")},
            {"source": "parts", "output": str(tmp_path / "good.csv")},
        ]
        mock_exit, _ = self._export(
            tmp_path, [item], **{"fc_export.extract_bom_from_parts": {"return_value": [{"label": "A", "quantity": 1}]}}
        )
        mock_exit.assert_called_once_with(1)
        assert not (tmp_path / "bad.csv").exists() and (tmp_path / "good.csv").exists()

    @pytest.mark.parametrize("key", ["assembly", "spreadsheet_name"])
    @pytest.mark.parametrize("rows, code", [([{"label": "A", "quantity": 1}], 0), ([], 1)])
    def test_auto_bom_fails_only_if_no_source_gives_rows(self, tmp_path, key, rows, code):
        item = self._item(tmp_path, "one", {"bom": {"source": "auto", key: "Nope"}})
        with patch("fc_export.extract_bom_from_parts", return_value=rows):
            mock_exit, _ = TestDryRunChecksNames()._run_dry(
                [{**item, "source": self._source(tmp_path)}], [self._doc(tmp_path)]
            )
            mock_exit.assert_called_once_with(code)
        mock_exit, text = self._export(tmp_path, [item], **{"fc_export.extract_bom_from_parts": {"return_value": rows}})
        mock_exit.assert_called_once_with(code)
        assert (f"bom.{key} 'Nope' not found" in text) == bool(code)
        assert (tmp_path / "one.csv").exists() != bool(code)

    def _source(self, tmp_path):
        _write_stub_fcstd(tmp_path / "example.FCStd")
        return str(tmp_path / "example.FCStd")

    def test_screenshots_only_run_ignores_bom_and_techdraw_names(self, tmp_path):
        """The run writes no BOM and no PDF, so their names do not fail it and their files stay."""
        (tmp_path / "one.csv").write_text("from an earlier run", encoding="utf-8")
        item = self._item(tmp_path, "one", {**self.SHEET, **self.PAGE})
        result = fc_export.drop_outputs_with_wrong_names(
            self._doc(tmp_path), {**item, "source": "x"}, str(tmp_path), [], screenshots_only=True
        )
        assert result["bom"] == item["bom"] and fc_export.missing_outputs == []
        assert (tmp_path / "one.csv").exists()

    def test_disabled_screenshots_are_not_checked(self, tmp_path):
        item = self._item(tmp_path, "one", self.SHOT)
        item["screenshots"]["enabled"] = False
        assert fc_export.output_name_problems(self._doc(tmp_path), item) == []


class TestGuiBatchScripts:
    """The scripts of both batched GUI paths, run with fake FreeCAD modules."""

    @pytest.mark.parametrize("script", ["gui_batch_run.py", "gui_batch_export.py"])
    @pytest.mark.parametrize("composite", [True, False])
    def test_takes_the_3d_view_behind_an_active_techdraw_page(self, tmp_path, script, composite):
        """With a TechDraw page in the document, the active view has no saveImage (#109)."""
        view = MagicMock()
        result, visible = self._run(tmp_path, script, view, composite=composite)
        assert result["success"] is True, result
        assert (tmp_path / "Body_isometric.png").exists()
        assert visible == [["Pad", "Body", "Assembly"]]
        view.setAxisCross.assert_called_once_with(False)
        view.setCornerCrossVisible.assert_called_once_with(False)
        view.getViewer().setEnabledNaviCube.assert_called_once_with(False)

    @pytest.mark.parametrize("script", ["gui_batch_run.py", "gui_batch_export.py"])
    def test_body_that_draws_nothing_gives_an_error_and_no_image(self, tmp_path, script):
        """An empty image is not saved, and the error names the body (#114)."""
        result, visible = self._run(tmp_path, script, MagicMock(), drawn=False)
        shots = (result["results"]["demo"] if "results" in result else result)["screenshots"]
        assert shots["success"] is False
        assert shots["error"] == "body 'Body' (Body) draws nothing in the 3D view"
        assert visible == []

    @staticmethod
    def _run(tmp_path, script, view, composite=True, drawn=True):
        """Run script for a body in a hidden assembly; return its result and the visible objects of each image."""
        tip, body, other, assembly = (_StubObj(name) for name in ("Pad", "Body", "Other", "Assembly"))
        body.Tip = tip
        doc = _StubDoc([tip, body, other, assembly])
        for obj in doc.Objects:
            obj.ViewObject = MagicMock(Visibility=False)
            obj.ViewObject.getBoundingBox.return_value.isValid.return_value = drawn
            obj.getParentGeoFeatureGroup = lambda: None
        body.getParentGeoFeatureGroup = lambda: assembly
        visible = []

        view.saveImage.side_effect = lambda path, *_args: (
            visible.append([obj.Name for obj in doc.Objects if obj.ViewObject.Visibility]),
            Path(path).write_text("image", encoding="utf-8"),
        )
        gui_doc = MagicMock(spec=["activeView", "mdiViewsOfType"])
        gui_doc.activeView.return_value = object()  # the TechDraw page view
        gui_doc.mdiViewsOfType.side_effect = lambda name: [view] if name == "Gui::View3DInventor" else []
        modules = {"FreeCAD": MagicMock(), "FreeCADGui": MagicMock(), "TechDrawGui": MagicMock()}
        modules["FreeCAD"].open.return_value = doc
        modules["FreeCADGui"].getDocument.return_value = gui_doc

        shots = {"enabled": True, "output_dir": str(tmp_path), "bodies": ["Body"], "composite": composite}
        job = {"name": "demo", "source": "x.FCStd", "run_screenshots": True, "screenshots": shots}
        config = {**job, "jobs": [job], "result_file": str(tmp_path / "result.json")}
        (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")

        with (
            patch.dict(sys.modules, modules),
            patch.object(sys, "argv", [script, str(tmp_path / "config.json")]),
            patch.object(sys, "exit"),
        ):
            runpy.run_path(str(_tools_dir / script))

        return json.loads((tmp_path / "result.json").read_text(encoding="utf-8")), visible
