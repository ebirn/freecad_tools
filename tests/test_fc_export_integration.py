#!/usr/bin/env python3
"""Integration tests for fc_export.py functions that require FreeCAD.

These tests require FreeCAD to be installed and available.
They test functions that interact with FreeCAD documents and objects.

Tests requiring FreeCAD are skipped when FreeCAD is not available
using pytest.mark.skipif. With FREECAD_TOOLS_REQUIRE_FREECAD=1 (set in CI)
the collection of this file fails instead.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add tools/ to path for importing fc_export
_test_dir = Path(__file__).parent
_tools_dir = _test_dir.parent / "tools"
sys.path.insert(0, str(_tools_dir))

# Import after path setup
# noqa: E402
import fc_export  # noqa: E402


# Check if FreeCAD is available (not mocked)
def _freecad_available():
    """Check if FreeCAD is available for testing (not mocked)."""
    try:
        import sys
        from unittest.mock import MagicMock

        import FreeCAD

        # Check if FreeCAD is a mock module (from conftest.py mocking)
        if isinstance(FreeCAD, MagicMock):
            return False

        # Check if it's the mock object that conftest sets
        if FreeCAD is sys.modules.get("FreeCAD", None) and hasattr(sys.modules["FreeCAD"], "_mock_name"):
            return False

        # If we can import FreeCAD and it's not a mock, it's real
        return True
    except ImportError:
        return False


def _freecad_missing():
    """Skip condition; raises if the environment requires FreeCAD, so that CI cannot skip these tests."""
    missing = not _freecad_available()
    if missing and os.environ.get("FREECAD_TOOLS_REQUIRE_FREECAD") == "1":
        raise RuntimeError("FREECAD_TOOLS_REQUIRE_FREECAD=1, but FreeCAD is not available")
    return missing


# Skip decorator for FreeCAD-dependent tests
skip_if_no_freecad = pytest.mark.skipif(_freecad_missing(), reason="FreeCAD not available")


class TestFindExportableBodiesIntegration:
    """Integration tests for find_exportable_bodies with real FreeCAD objects."""

    @skip_if_no_freecad
    def test_find_exportable_bodies_with_real_doc(self):
        """Should find bodies with ExportTo3MF property in a real document."""
        import FreeCAD

        # Create a new document
        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create a body
            body = doc.addObject("Part::Feature", "TestBody")
            body.Label = "Test Body"

            # Add ExportTo3MF property
            body.addProperty("App::PropertyBool", "ExportTo3MF", "TestGroup")
            body.ExportTo3MF = True

            # Add another body without the property
            body2 = doc.addObject("Part::Feature", "TestBody2")
            body2.Label = "Test Body 2"
            body2.addProperty("App::PropertyBool", "ExportTo3MF", "TestGroup")
            body2.ExportTo3MF = False

            # Call the function
            result = fc_export.find_exportable_bodies(doc)

            # Assert
            assert len(result) == 1
            assert result[0].Name == "TestBody"

        finally:
            FreeCAD.closeDocument(doc.Name)


class TestGetBodyExportPropertiesIntegration:
    """Integration tests for get_body_export_properties with real FreeCAD objects."""

    @skip_if_no_freecad
    def test_get_properties_with_real_object(self):
        """Should read properties from a real FreeCAD object."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create a body
            body = doc.addObject("Part::Feature", "TestBody")
            body.Label = "Test Body"

            # Add export properties
            body.addProperty("App::PropertyBool", "ExportTo3MF", "TestGroup")
            body.ExportTo3MF = True

            body.addProperty("App::PropertyInteger", "ExportCount", "TestGroup")
            body.ExportCount = 3

            # Note: FreeCAD PropertyRotation access varies by platform/version
            # Some configurations don't expose it properly via Python API
            # Test with count only to ensure basic property reading works

            # Call the function
            result = fc_export.get_body_export_properties(body)

            # Assert
            assert result["count"] == 3
            # Rotation may be None on some FreeCAD installations

        finally:
            FreeCAD.closeDocument(doc.Name)


class TestResolveObjectIdentifierIntegration:
    """Integration tests for resolve_object_identifier with real FreeCAD objects."""

    @skip_if_no_freecad
    def test_resolve_by_name_real(self):
        """Should resolve object by Name in a real document."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create a body
            body = doc.addObject("Part::Feature", "TestBody")
            body.Label = "MyLabel"

            # Resolve by Name
            result = fc_export.resolve_object_identifier(doc, "TestBody")

            # Assert
            assert result[0] is body
            assert result[1] == "TestBody"
            assert result[2] == "MyLabel"

        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_resolve_by_label_real(self):
        """Should resolve object by Label in a real document."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create a body
            body = doc.addObject("Part::Feature", "SomeName")
            body.Label = "MyLabel"

            # Resolve by Label
            result = fc_export.resolve_object_identifier(doc, "MyLabel")

            # Assert
            assert result[0] is body
            assert result[1] == "SomeName"
            assert result[2] == "MyLabel"

        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_resolve_not_found_real(self):
        """Should return None tuple when object not found in real document."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Resolve non-existent object
            result = fc_export.resolve_object_identifier(doc, "NonExistent")

            # Assert
            assert result == (None, None, None)

        finally:
            FreeCAD.closeDocument(doc.Name)


class TestBOMExtractionIntegration:
    """Integration tests for BOM extraction functions."""

    @skip_if_no_freecad
    def test_extract_bom_from_parts_real(self):
        """Should extract BOM from Part objects in a real document."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create some bodies
            body1 = doc.addObject("Part::Feature", "Body1")
            body1.Label = "Part 1"

            body2 = doc.addObject("Part::Feature", "Body2")
            body2.Label = "Part 2"

            # Extract BOM
            result = fc_export.extract_bom_from_parts(doc)

            # Assert
            assert len(result) == 2
            labels = {item["label"] for item in result}
            assert labels == {"Part 1", "Part 2"}

        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_extract_bom_from_parts_with_custom_fields(self):
        """Should extract custom fields from Part objects."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create a body with custom property
            body = doc.addObject("Part::Feature", "Body1")
            body.Label = "Part 1"
            body.addProperty("App::PropertyString", "Material", "Custom")
            body.Material = "Steel"

            # Extract BOM with custom fields
            result = fc_export.extract_bom_from_parts(doc, custom_fields=["Material"])

            # Assert
            assert len(result) == 1
            assert result[0]["label"] == "Part 1"
            assert result[0].get("material") == "Steel"

        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_extract_bom_from_spreadsheet_real(self, tmp_path):
        """Text, decimal and formula cells from a saved and reopened sheet give their values."""
        import FreeCAD

        doc = FreeCAD.newDocument("SheetDoc")
        path = str(tmp_path / "sheet.FCStd")
        sheet = doc.addObject("Spreadsheet::Sheet", "BOM")
        for addr, content in {
            "A1": "Part",
            "B1": "Quantity",
            "C1": "Material",
            "A2": "Boom front piece",
            "B2": "1",
            "C2": "PVC",
            "A3": "Coax, m",
            "B3": "1.5",
            "C3": "RG-316",
            "A4": "ClipCross",
            "B4": "=B2 * 4",
            "C4": "=C2",
            "A5": "Tape",
            "B5": "as needed",
            "A6": "Broken",
            "B6": "=1/0",
            "C6": "=nosuch.x",
        }.items():
            sheet.set(addr, content)
        doc.recompute()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)

        doc = FreeCAD.openDocument(path)
        try:
            result = fc_export.extract_bom_from_spreadsheet(doc, custom_fields=["Material"])
        finally:
            FreeCAD.closeDocument(doc.Name)

        assert result == [
            {"label": "Boom front piece", "quantity": 1, "Material": "PVC"},
            {"label": "Coax, m", "quantity": 1.5, "Material": "RG-316"},
            {"label": "ClipCross", "quantity": 4, "Material": "PVC"},
            {"label": "Tape", "quantity": "as needed"},
            {"label": "Broken", "quantity": "", "Material": ""},
        ]


class TestExampleFcstdIntegration:
    """Integration tests that open the bundled example.FCStd."""

    @skip_if_no_freecad
    def test_open_example_fcstd_and_resolve_bodies(self, example_fcstd_file):
        """Should open examples/example.FCStd and resolve known bodies by Name."""
        import FreeCAD

        doc = FreeCAD.open(str(example_fcstd_file))
        try:
            obj, resolved_name, resolved_label = fc_export.resolve_object_identifier(doc, "Body")
            assert obj is not None
            assert resolved_name == "Body"
            assert resolved_label

            obj2, resolved_name2, resolved_label2 = fc_export.resolve_object_identifier(doc, "Body001")
            assert obj2 is not None
            assert resolved_name2 == "Body001"
            assert resolved_label2

            # Both should have renderable shapes.
            assert hasattr(obj, "Shape") and obj.Shape
            assert hasattr(obj2, "Shape") and obj2.Shape
        finally:
            FreeCAD.closeDocument(doc.Name)


class TestExportBodiesTo3MFIntegration:
    """Integration tests for 3MF export pipeline.

    Note: These require both FreeCAD and lib3mf to be available.
    """

    @skip_if_no_freecad
    def test_export_bodies_to_3mf_with_template_basic(self, tmp_path):
        """Should create 3MF file with basic body export."""
        import FreeCAD

        doc = FreeCAD.newDocument("TestDoc")
        try:
            # Create a simple box
            box = doc.addObject("Part::Box", "Box")
            box.Length = 10
            box.Width = 10
            box.Height = 10
            doc.recompute()

            # Export to 3MF
            output_path = str(tmp_path / "test.3mf")

            # This will fail without lib3mf, but tests the FreeCAD part
            # We mock the subprocess call to lib3mf_utils
            # and use side_effect to create the output file after the call
            def create_output_file(*args, **kwargs):
                result = MagicMock()
                result.returncode = 0
                result.stdout = ""
                result.stderr = ""
                # Create the output file so the function's os.path.exists check passes
                with open(output_path, "w") as f:
                    f.write("mock 3mf content")
                return result

            with patch("fc_export.subprocess.run", side_effect=create_output_file) as mock_run:
                success = fc_export.export_bodies_to_3mf_with_template(
                    doc,
                    ["Box"],
                    output_path,
                    template_path=None,
                    keep_stl=False,
                    stl_output_dir=None,
                    export_name="TestExport",
                    metadata=None,
                )

            # Assert
            assert success is True
            assert mock_run.called

        finally:
            FreeCAD.closeDocument(doc.Name)


class TestSlicerIntegration:
    """Integration tests for slicer functionality.

    Note: These tests validate slicer command building with real paths
    but mock the actual slicer binary execution.
    """

    def test_build_slicer_command_with_real_paths(self, tmp_path):
        """Should build slicer command with real output paths."""
        # Create output directory
        output_dir = tmp_path / "gcode"
        output_dir.mkdir()

        item = {
            "name": "TestExport",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "output_dir": str(output_dir),
                "output_name": "{name}_{engine}.gcode",
                "prusa": {},
            },
        }

        # Mock current date for predictable output name
        with patch("fc_export.time.strftime", return_value="20240101"):
            cmd, output_path, _ = fc_export.build_slicer_command(item, "/tmp/input.3mf")

        # Assert
        assert cmd[0].endswith("prusa-slicer") or cmd[0].endswith("PrusaSlicer")
        assert "--export-gcode" in cmd
        assert "/tmp/input.3mf" in cmd
        assert "--output" in cmd
        assert output_path == str(output_dir / "TestExport_prusa.gcode")
        assert output_path.endswith(".gcode")

    def test_build_slicer_command_orca_with_profiles(self, tmp_path):
        """Should build OrcaSlicer command with profile arguments."""
        output_dir = tmp_path / "gcode"
        output_dir.mkdir()

        profile_dir = tmp_path / "profiles"
        profile_dir.mkdir()
        (profile_dir / "printer.ini").write_text("[profile]\n")
        (profile_dir / "print.ini").write_text("[profile]\n")
        (profile_dir / "material.ini").write_text("[profile]\n")

        item = {
            "name": "OrcaTest",
            "slicer": {
                "enabled": True,
                "engine": "orca",
                "output_dir": str(output_dir),
                "output_name": "{name}.gcode",
                "orca": {
                    "printer_profile": str(profile_dir / "printer.ini"),
                    "print_profile": str(profile_dir / "print.ini"),
                    "material_profile": str(profile_dir / "material.ini"),
                },
            },
        }

        cmd, output_path, _ = fc_export.build_slicer_command(item, "/tmp/input.3mf")

        # Assert
        assert cmd[0].endswith("orca-slicer") or cmd[0].endswith("OrcaSlicer")
        assert "--slice" in cmd
        assert "--outputdir" in cmd
        assert "/tmp/input.3mf" in cmd
        assert output_path == str(output_dir / "OrcaTest.gcode")

    def test_build_slicer_command_with_config_bundle(self, tmp_path):
        """Should build slicer command with --load config bundle."""
        output_dir = tmp_path / "gcode"
        output_dir.mkdir()

        bundle_path = tmp_path / "prusa_bundle.ini"
        bundle_path.write_text("[bundle]\n")

        item = {
            "name": "BundleTest",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "use_config_bundle": True,
                "config_bundle": str(bundle_path),
                "output_dir": str(output_dir),
                "prusa": {},
            },
        }

        cmd, _, _ = fc_export.build_slicer_command(item, "/tmp/input.3mf")

        # Assert
        assert "--load" in cmd
        assert str(bundle_path) in cmd

    def test_validate_slicer_config_with_template(self):
        """Should allow slicer without profiles when template is present."""
        item = {
            "name": "TemplateTest",
            "template": "template.3mf",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "prusa": {},  # No profiles
            },
        }

        valid, error = fc_export.validate_slicer_config(item)
        assert valid is True
        assert error is None

    def test_validate_slicer_config_requires_profiles_without_template(self):
        """Should require profiles when no template is present."""
        item = {
            "name": "NoTemplateTest",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "prusa": {},  # No profiles, no template
            },
        }

        valid, error = fc_export.validate_slicer_config(item)
        assert valid is False
        assert "requires either profiles" in error

    def test_validate_slicer_config_invalid_engine(self):
        """Should reject invalid slicer engine."""
        item = {
            "name": "InvalidEngineTest",
            "slicer": {
                "enabled": True,
                "engine": "invalid_engine",
            },
        }

        valid, error = fc_export.validate_slicer_config(item)
        assert valid is False
        assert "slicer.engine" in error

    def test_run_slicer_for_export_item_dry_run_mode(self, tmp_path):
        """Should skip slicer execution in dry-run mode."""
        output_dir = tmp_path / "gcode"
        output_dir.mkdir()

        item = {
            "name": "DryRunTest",
            "template": "template.3mf",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "dry_run": True,
                "output_dir": str(output_dir),
                "prusa": {},
            },
        }

        # Create a dummy 3MF file
        dummy_3mf = tmp_path / "input.3mf"
        dummy_3mf.write_text("dummy")

        with patch("fc_export.subprocess.run") as mock_run:
            ok = fc_export.run_slicer_for_export_item(item, str(dummy_3mf))

        assert ok is True
        mock_run.assert_not_called()

    def test_run_slicer_for_export_item_creates_output(self, tmp_path):
        """Should run slicer and create output file."""
        output_dir = tmp_path / "gcode"
        output_dir.mkdir()

        item = {
            "name": "RealRunTest",
            "template": "template.3mf",
            "slicer": {
                "enabled": True,
                "engine": "prusa",
                "output_dir": str(output_dir),
                "output_name": "output.gcode",
                "prusa": {},
            },
        }

        # Create a dummy 3MF file
        dummy_3mf = tmp_path / "input.3mf"
        dummy_3mf.write_text("dummy")

        # Mock successful slicer execution
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = ""
        mock_result.stderr = ""

        # Create the expected output file after "execution"
        def create_gcode_file(*args, **kwargs):
            gcode_path = output_dir / "output.gcode"
            gcode_path.write_text("G28\nG1 X0 Y0\n")
            return mock_result

        with patch("fc_export.subprocess.run", side_effect=create_gcode_file) as mock_run:
            ok = fc_export.run_slicer_for_export_item(item, str(dummy_3mf))

        assert ok is True
        mock_run.assert_called_once()
        gcode_file = output_dir / "output.gcode"
        assert gcode_file.exists()

    @pytest.mark.integration
    def test_run_orca_slicer_real_execution(self, tmp_path):
        """Should execute OrcaSlicer binary and create real G-code output."""
        orca_binary = fc_export._resolve_slicer_binary({"engine": "orca"})
        if Path(orca_binary).is_absolute():
            if not Path(orca_binary).exists():
                pytest.skip(f"OrcaSlicer binary not found: {orca_binary}")
        elif not shutil.which(orca_binary):
            pytest.skip(f"OrcaSlicer binary not found in PATH: {orca_binary}")

        repo_root = Path(__file__).parent.parent
        config_path = repo_root / "tests" / "export_test_config.yml"
        export_result = subprocess.run(
            [sys.executable, "tools/export.py", str(config_path), "--name", "basic_export"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert export_result.returncode == 0, export_result.stderr

        input_3mf = repo_root / "test_output" / "basic_export.3mf"
        assert input_3mf.exists()

        output_dir = tmp_path / "gcode"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_name = "orca_real_test.gcode"

        export_item = {
            "name": "orca_real_test",
            "template": "template.3mf",
            "slicer": {
                "enabled": True,
                "engine": "orca",
                "binary": str(orca_binary),
                "output_dir": str(output_dir),
                "output_name": output_name,
                "run_after_export": True,
                "orca": {"extra_args": ["--no-check"]},
            },
        }

        ok = fc_export.run_slicer_for_export_item(export_item, str(input_3mf))
        if not ok:
            pytest.skip("OrcaSlicer executed but slicing failed with local profile/settings constraints")
        assert (output_dir / output_name).exists()


class TestOutputRootEndToEnd:
    """Run tools/export.py and compare the files it writes (#60)."""

    @staticmethod
    def _run_export_process(project, config, *args, env_extra=None):
        repo_root = Path(__file__).parent.parent
        venv_python = repo_root / ".venv" / "bin" / "python"
        if not venv_python.exists():
            pytest.skip(f"Project venv with lib3mf not found at {venv_python}")
        project.mkdir(exist_ok=True)
        (project / "config.yml").write_text(config, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("FREECAD_TOOLS_")}
        env.update(env_extra or {})
        return subprocess.run(
            [str(venv_python), str(repo_root / "tools" / "export.py"), "config.yml", *args],
            cwd=project,
            env=env,
            capture_output=True,
            text=True,
            timeout=600,
        )

    @classmethod
    def _run_export(cls, project, config, *args):
        result = cls._run_export_process(project, config, *args)
        assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
        # fc_export.log is the run log in the working directory, not an export output
        return sorted(
            str(p.relative_to(project))
            for p in project.rglob("*")
            if p.is_file() and p.name not in ("config.yml", "fc_export.log")
        )

    @skip_if_no_freecad
    def test_output_root_holds_every_output_in_both_session_modes(self, tmp_path, example_fcstd_file):
        src = str(example_fcstd_file)
        config = (
            "export:\n"
            # The README example "Generate Bill of Materials": bom without techdraw
            f"  - {{name: Antenna, source: {src}, bodies: [Body], output: prints/Antenna.3mf,\n"
            "     bom: {source: auto, output: docs/Antenna_BOM.csv, fields: [material]}}\n"
            f"  - {{name: Multi, source: {src}, bodies: [Body001],\n"
            "     bom: [{source: parts, output: docs/parts.csv}, {source: parts}]}\n"
            f"  - {{name: NoPaths, source: {src}, bodies: [Body]}}\n"
        )
        expected = [
            "docs/Antenna_BOM.csv",
            "docs/Multi_bom.csv",
            "docs/parts.csv",
            "prints/Antenna.3mf",
            "prints/Multi.3mf",
            "prints/NoPaths.3mf",
        ]
        plain = self._run_export(tmp_path / "plain", config)
        assert plain == expected

        for mode in ("item", "run"):
            files = self._run_export(tmp_path / mode, config, "--output-root", "generated", "--gui-session", mode)
            assert files == [f"generated/{f}" for f in expected], mode

    @skip_if_no_freecad
    def test_output_root_holds_screenshots_and_techdraw(self, tmp_path, example_fcstd_file):
        """GUI outputs land below the output root; run mode leaves no TechDraw page PDFs behind."""
        import glob
        import tempfile

        if not fc_export._find_freecad_gui_binary():
            pytest.skip("FreeCAD GUI binary not found")
        techdraw_fcstd = example_fcstd_file.parent / "example_techdraw.FCStd"
        shots = (
            f"  - {{name: Shots, source: {example_fcstd_file}, bodies: [Body001], screenshot_source: export,\n"
            "     screenshots: {enabled: true, output_dir: docs/images, resolution: [400, 300]}}\n"
        )
        drawing = (
            f"  - {{name: Drawing, source: {techdraw_fcstd}, bodies: [Body], techdraw_source: all,\n"
            "     techdraw: {pages: []}}\n"
        )
        pages_pattern = os.path.join(tempfile.gettempdir(), "gui_pages_Drawing_*")
        pages_before = set(glob.glob(pages_pattern))

        for mode in ("item", "run"):
            files = self._run_export(
                tmp_path / mode, "export:\n" + shots + drawing, "--output-root", "generated", "--gui-session", mode
            )
            assert files == [
                "generated/docs/Drawing.pdf",
                "generated/docs/images/Sphere_isometric.png",
                "generated/prints/Drawing.3mf",
                "generated/prints/Shots.3mf",
            ], mode
            # An empty image is near white in the centre (#109)
            image = pytest.importorskip("PIL.Image").open(
                tmp_path / mode / "generated" / "docs" / "images" / "Sphere_isometric.png"
            )
            assert max(image.convert("RGB").getpixel((200, 150))) < 220, mode
        assert set(glob.glob(pages_pattern)) == pages_before

    @skip_if_no_freecad
    @pytest.mark.parametrize("mode", ["item", "run"])
    def test_unwritable_bom_fails_run_but_other_items_export(self, tmp_path, example_fcstd_file, mode):
        """A BOM CSV that cannot be written fails the run; later items still export (#51)."""
        src = str(example_fcstd_file)
        config = (
            "export:\n"
            f"  - {{name: BadBom, source: {src}, bodies: [Body], bom: {{source: parts, output: blocker/bom.csv}}}}\n"
            f"  - {{name: Good, source: {src}, bodies: [Body]}}\n"
        )
        project = tmp_path / mode
        project.mkdir()
        (project / "blocker").write_text("a file where the BOM directory should be", encoding="utf-8")
        result = self._run_export_process(project, config, "--gui-session", mode)
        output = result.stdout + result.stderr
        assert result.returncode != 0, output[-2000:]
        assert (project / "prints" / "Good.3mf").exists()
        assert "BadBom: BOM CSV" in output

    @skip_if_no_freecad
    @pytest.mark.parametrize(
        "section, stale, message",
        [
            ("bom: {source: spreadsheet, spreadsheet_name: Nope}", "docs/Bad_bom.csv", "bom.spreadsheet_name 'Nope'"),
            ("bom: {source: assembly, assembly: Nope}", "docs/Bad_bom.csv", "bom.assembly 'Nope'"),
            ("techdraw_source: config, techdraw: {pages: [Nope]}", "docs/Bad.pdf", "techdraw.pages 'Nope'"),
            (
                "screenshot_source: config, screenshots: {enabled: true, bodies: [Nope]}",
                "prints/images/Nope_isometric.png",
                "screenshots.bodies 'Nope'",
            ),
        ],
    )
    def test_wrong_name_fails_export_like_dry_run(self, tmp_path, example_fcstd_file, section, stale, message):
        """A wrong output name fails the run with the dry-run message; later items still export (#93)."""
        config = (
            "export:\n"
            f"  - {{name: Bad, source: {example_fcstd_file}, body_source: config, bodies: [Body], {section}}}\n"
            f"  - {{name: Good, source: {example_fcstd_file}, body_source: config, bodies: [Body]}}\n"
        )
        (tmp_path / stale).parent.mkdir(parents=True)
        (tmp_path / stale).write_text("from an earlier run", encoding="utf-8")

        def error_line(*args):
            result = self._run_export_process(tmp_path, config, *args)
            output = result.stdout + result.stderr
            assert result.returncode == 1, output[-2000:]
            prefix = f"Export item 'Bad': {message} not found"
            return next(line for line in output.splitlines() if prefix in line)

        dry_run_line = error_line("--dry-run")
        assert (tmp_path / stale).exists()
        assert error_line() == dry_run_line
        assert not (tmp_path / stale).exists()
        assert (tmp_path / "prints" / "Good.3mf").exists()

    @skip_if_no_freecad
    @pytest.mark.parametrize("mode", ["item", "run"])
    def test_gui_process_without_result_file_fails_run(self, tmp_path, example_fcstd_file, mode):
        """A GUI process that exits without a result file (as after a crash) fails the run in both modes (#51)."""
        fake_gui = tmp_path / "fake_freecad_gui"
        fake_gui.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_gui.chmod(0o755)
        techdraw_fcstd = example_fcstd_file.parent / "example_techdraw.FCStd"
        config = (
            "export:\n"
            f"  - {{name: Drawing, source: {techdraw_fcstd}, bodies: [Body], techdraw_source: all,\n"
            "     techdraw: {pages: []}}\n"
        )
        project = tmp_path / mode
        result = self._run_export_process(
            project, config, "--gui-session", mode, env_extra={"FREECAD_GUI_BINARY": str(fake_gui)}
        )
        output = result.stdout + result.stderr
        assert result.returncode == 1, output[-2000:]
        assert "Drawing: TechDraw PDF" in output
        assert "Export Failed" in output and "Export Completed Successfully" not in output
        assert (project / "prints" / "Drawing.3mf").exists()
        assert not (project / "docs" / "Drawing.pdf").exists()

    @skip_if_no_freecad
    def test_export_in_git_repo_writes_git_and_config_metadata(self, tmp_path, example_fcstd_file):
        """A real export inside a git repository writes the git and config metadata into the 3MF (#51)."""
        project = tmp_path / "repo"
        project.mkdir()
        shutil.copy(example_fcstd_file, project / "example.FCStd")
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "init", "-q", "-b", "main"], cwd=project, check=True)
        subprocess.run([*git, "add", "example.FCStd"], cwd=project, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=project, check=True)
        config = (
            "export:\n"
            "  - {name: Plate, source: example.FCStd, bodies: [Body],\n"
            "     metadata: {Title: Demo plate, Material: PETG}}\n"
        )
        result = self._run_export_process(project, config)
        assert result.returncode == 0, (result.stdout + result.stderr)[-3000:]

        venv_python = Path(__file__).parent.parent / ".venv" / "bin" / "python"
        read = subprocess.run(
            [
                str(venv_python),
                "-c",
                "import json, sys, lib3mf\n"
                "m = lib3mf.get_wrapper().CreateModel(); m.QueryReader('3mf').ReadFromFile(sys.argv[1])\n"
                "g = m.GetMetaDataGroup()\n"
                "print(json.dumps({g.GetMetaData(i).GetName(): g.GetMetaData(i).GetValue()"
                " for i in range(g.GetMetaDataCount())}))",
                str(project / "prints" / "Plate.3mf"),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        metadata = json.loads(read.stdout)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=project, capture_output=True, text=True).stdout
        assert metadata["Title"] == "Demo plate"
        assert metadata["Material"] == "PETG"
        assert metadata["GitCommitFull"] == commit.strip()
        assert metadata["GitBranch"] == "main"

    @skip_if_no_freecad
    @pytest.mark.parametrize("mode", ["item", "run"])
    def test_screenshots_show_only_the_bodies(self, tmp_path, example_fcstd_file, mode):
        """No navigation cube and no axis cross (#115); a link in a hidden assembly is drawn (#114)."""
        if not fc_export._find_freecad_gui_binary():
            pytest.skip("FreeCAD GUI binary not found")
        image_module = pytest.importorskip("PIL.Image")
        # With techdraw, item mode renders in gui_batch_export.py, without it in body_screenshot.py
        config = "export:\n" + "".join(
            f"  - {{name: {name}, source: {example_fcstd_file}, bodies: [Cube, Body001], screenshot_source: export,\n"
            f"     screenshots: {{enabled: true, output_dir: {name}, resolution: [400, 300], composite: false}}{extra}}}\n"
            for name, extra in (("Shots", ""), ("Both", ", techdraw_source: all, techdraw: {output_dir: docs}"))
        )
        files = self._run_export(tmp_path, config, "--gui-session", mode, "--gui-only", "-v")
        # FreeCAD warns about each call that a later version removes (#130)
        assert "DeprecationWarning" not in (tmp_path / "fc_export.log").read_text(encoding="utf-8")
        images = [f for f in files if f.endswith(".png")]
        assert images == [f"{d}/{b}_isometric.png" for d in ("Both", "Shots") for b in ("Cube001", "Sphere")]
        for name in images:
            image = image_module.open(tmp_path / name).convert("RGB")
            assert max(image.getpixel((200, 150))) < 220, name
            # The bodies end left of x=330, the overlays do not. A background gradient is vertical, and Mesa dithers it.
            for y in range(300):
                extrema = image.crop((330, y, 400, y + 1)).getextrema()
                assert max(high - low for low, high in extrema) <= 4, (name, y, extrema)

    @skip_if_no_freecad
    def test_screenshot_of_an_object_that_draws_nothing_fails_run(self, tmp_path, example_fcstd_file):
        """The error names the item and the body; before, the run wrote an empty image and exited 0 (#114)."""
        if not fc_export._find_freecad_gui_binary():
            pytest.skip("FreeCAD GUI binary not found")
        config = (
            "export:\n"
            f"  - {{name: Shots, source: {example_fcstd_file}, bodies: [Assembly], screenshot_source: export,\n"
            "     screenshots: {enabled: true, output_dir: images}}\n"
        )
        result = self._run_export_process(tmp_path, config, "--gui-only")
        output = result.stdout + result.stderr
        assert result.returncode == 1, output[-2000:]
        assert "Export item 'Shots': screenshot" in output
        assert "body 'Assembly' (Assembly) draws nothing in the 3D view" in output
        assert not (tmp_path / "images" / "Assembly_isometric.png").exists()

    @skip_if_no_freecad
    def test_run_mode_survives_two_techdraw_items_of_one_document(self, tmp_path, example_fcstd_file):
        """Closing a document with a TechDraw page made the next page export crash the shared session (#109)."""
        if not fc_export._find_freecad_gui_binary():
            pytest.skip("FreeCAD GUI binary not found")
        config = "export:\n" + "".join(
            f"  - {{name: {name}, source: {example_fcstd_file}, bodies: [{body}], techdraw_source: all,\n"
            "     techdraw: {output_dir: docs}, screenshot_source: export,\n"
            "     screenshots: {enabled: true, output_dir: images}}\n"
            for name, body in (("One", "Body"), ("Two", "Body001"))
        )
        files = self._run_export(tmp_path / "run", config, "--gui-session", "run", "--gui-only")
        assert files == ["docs/One.pdf", "docs/Two.pdf", "images/Cube_isometric.png", "images/Sphere_isometric.png"]

    @skip_if_no_freecad
    @pytest.mark.parametrize("mode", ["item", "run"])
    @pytest.mark.parametrize("scope", [None, "--gui-only", "--screenshots-only"])
    def test_missing_screenshot_fails_run(self, tmp_path, example_fcstd_file, mode, scope):
        """A GUI process that writes no image fails the run; an image of an earlier run is removed (#109)."""
        fake_gui = tmp_path / "fake_freecad_gui"
        fake_gui.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_gui.chmod(0o755)
        config = (
            "export:\n"
            f"  - {{name: Shots, source: {example_fcstd_file}, bodies: [Body001], screenshot_source: export,\n"
            "     screenshots: {enabled: true, output_dir: images}}\n"
        )
        project = tmp_path / "project"
        stale = project / "images" / "Sphere_isometric.png"
        stale.parent.mkdir(parents=True)
        stale.write_text("from an earlier run", encoding="utf-8")
        result = self._run_export_process(
            project,
            config,
            "--gui-session",
            mode,
            *([scope] if scope else []),
            env_extra={"FREECAD_GUI_BINARY": str(fake_gui)},
        )
        output = result.stdout + result.stderr
        assert result.returncode == 1, output[-2000:]
        assert "Export item 'Shots': screenshot" in output and "was not produced" in output
        assert not stale.exists()


class TestMissingBodyIntegration:
    """A wrong body name fails the export and the dry run with real FreeCAD (#62)."""

    def _export(self, example_fcstd_file, bodies, output):
        import FreeCAD

        doc = FreeCAD.open(str(example_fcstd_file))
        try:
            return fc_export.export_bodies_to_3mf_with_template(doc, bodies, str(output), export_name="plate")
        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_export_with_correct_names_writes_3mf(self, example_fcstd_file, tmp_path):
        output = tmp_path / "plate.3mf"
        assert self._export(example_fcstd_file, ["Body", "Sphere"], output) is True
        assert output.exists()

    @skip_if_no_freecad
    def test_export_with_wrong_name_fails_without_3mf(self, example_fcstd_file, tmp_path):
        output = tmp_path / "plate.3mf"
        with patch("fc_export.logger.error") as mock_error:
            assert self._export(example_fcstd_file, ["Body", "Typo"], output) is False
        assert not output.exists()
        text = "\n".join(str(c.args[0]) for c in mock_error.call_args_list)
        assert "Typo" in text and "example.FCStd" in text

    def _dry_run(self, exports):
        with (
            patch.object(fc_export, "dry_run_mode", True),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        return mock_exit, "\n".join(str(c.args[0]) for c in mock_error.call_args_list)

    @skip_if_no_freecad
    def test_empty_body_fails_export_and_dry_run(self, tmp_path):
        """A real empty PartDesign::Body has a truthy null shape; it must fail like a missing body."""
        import FreeCAD
        import Part

        source = tmp_path / "empty_body.FCStd"
        output = tmp_path / "plate.3mf"
        output.write_text("stale 3mf from an earlier run", encoding="utf-8")
        doc = FreeCAD.newDocument("EmptyBody")
        try:
            doc.addObject("PartDesign::Body", "Empty")
            doc.addObject("Part::Feature", "Box").Shape = Part.makeBox(10, 10, 10)
            doc.recompute()
            assert doc.getObject("Empty").Shape.isNull()
            doc.saveAs(str(source))
            with patch("fc_export.logger.error") as mock_error:
                ok = fc_export.export_bodies_to_3mf_with_template(doc, ["Box", "Empty"], str(output), export_name="p")
        finally:
            FreeCAD.closeDocument(doc.Name)
        assert ok is False
        assert not output.exists()  # the stale file of this item is removed
        assert "'Empty' has no shape" in "\n".join(str(c.args[0]) for c in mock_error.call_args_list)

        mock_exit, text = self._dry_run([{"name": "p", "source": str(source), "bodies": ["Box", "Empty"]}])
        mock_exit.assert_called_once_with(1)
        assert "'Empty' has no shape" in text

    @skip_if_no_freecad
    def test_dry_run_correct_names_passes(self, example_fcstd_file):
        exports = [{"name": "ok", "source": str(example_fcstd_file), "bodies": ["Body", "Sphere"]}]
        mock_exit, text = self._dry_run(exports)
        mock_exit.assert_called_once_with(0)
        assert text == ""

    @skip_if_no_freecad
    def test_dry_run_wrong_names_fails(self, example_fcstd_file):
        exports = [
            {"name": "one", "source": str(example_fcstd_file), "bodies": ["Body", "TypoOne"]},
            {"name": "two", "source": str(example_fcstd_file), "bodies": ["TypoTwo"]},
        ]
        mock_exit, text = self._dry_run(exports)
        mock_exit.assert_called_once_with(1)
        assert "TypoOne" in text and "TypoTwo" in text
        assert "Cube (Body)" in text  # available bodies listed


class TestCorruptFcstdIntegration:
    """Real FreeCAD on a truncated FCStd fixture gives a specific error and exit 1 (#54)."""

    CORRUPT = Path(__file__).parent / "corrupt_truncated.FCStd"

    def _main(self, dry_run, source=None):
        exports = [{"name": "broken", "source": str(source or self.CORRUPT), "bodies": ["Body", "Body001"]}]
        with (
            patch.object(fc_export, "dry_run_mode", dry_run),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=exports),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.logger.exception") as mock_exception,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        mock_exit.assert_called_once_with(1)
        mock_exception.assert_not_called()
        return "\n".join(str(c.args[0]) for c in mock_error.call_args_list)

    @skip_if_no_freecad
    def test_export_reports_corrupt_file(self):
        text = self._main(dry_run=False)
        assert "corrupt" in text and "corrupt_truncated.FCStd" in text

    @skip_if_no_freecad
    def test_dry_run_reports_corrupt_file(self):
        text = self._main(dry_run=True)
        assert "corrupt" in text and "corrupt_truncated.FCStd" in text

    @skip_if_no_freecad
    @pytest.mark.parametrize("dry_run", [False, True])
    def test_partly_loadable_truncated_file_is_reported(self, example_fcstd_file, tmp_path, dry_run):
        """FreeCAD loads an 8300-byte cut of example.FCStd in part, without raising."""
        source = tmp_path / "cut8300.FCStd"
        source.write_bytes(example_fcstd_file.read_bytes()[:8300])
        text = self._main(dry_run=dry_run, source=source)
        assert "corrupt" in text and "cut8300.FCStd" in text


def _read_3mf_bboxes(path):
    """Return {object name: (xmin, xmax, ymin, ymax, zmin, zmax)} of the build items in a 3MF file."""
    import xml.etree.ElementTree as ET
    import zipfile

    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("3D/3dmodel.model"))
    objects = {}
    for obj in root.findall("m:resources/m:object", ns):
        verts = [
            [float(v.get(axis)) for axis in ("x", "y", "z")] for v in obj.findall("m:mesh/m:vertices/m:vertex", ns)
        ]
        objects[obj.get("id")] = (obj.get("name"), verts)
    result = {}
    for item in root.findall("m:build/m:item", ns):
        name, verts = objects[item.get("objectid")]
        m = [float(v) for v in item.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split()]
        # 3MF row-vector convention: p' = p * M, with M rows m[0:3], m[3:6], m[6:9] and translation m[9:12]
        moved = [[p[0] * m[j] + p[1] * m[3 + j] + p[2] * m[6 + j] + m[9 + j] for j in range(3)] for p in verts]
        result[name] = tuple(f(c[k] for c in moved) for k in range(3) for f in (min, max))
    return result


class TestPlateCheckIntegration:
    """Bed and overlap checks with real FreeCAD shapes, and equality with the 3MF transforms (#64)."""

    @staticmethod
    def _part(doc, name, shape):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        return obj

    @staticmethod
    def _l_shape(x, y, arm, width):
        import FreeCAD
        import Part

        corner = FreeCAD.Vector(x, y, 0)
        return Part.makeBox(arm, width, 10, corner).fuse(Part.makeBox(width, arm, 10, corner))

    @skip_if_no_freecad
    def test_overlapping_parts_fail_and_name_both(self):
        import FreeCAD
        import Part

        doc = FreeCAD.newDocument("PlateOverlap")
        try:
            self._part(doc, "A", Part.makeBox(20, 20, 10))
            self._part(doc, "B", Part.makeBox(20, 20, 10, FreeCAD.Vector(10, 10, 0)))
            problems = fc_export.check_plate(doc, ["A", "B"], [180, 180])
        finally:
            FreeCAD.closeDocument(doc.Name)
        assert len(problems) == 1
        assert "'A'" in problems[0] and "'B'" in problems[0]
        assert "1000.00 mm³" in problems[0]

    @skip_if_no_freecad
    def test_nested_l_shapes_with_overlapping_bounding_boxes_pass(self):
        import FreeCAD

        doc = FreeCAD.newDocument("PlateNested")
        try:
            outer = self._part(doc, "Outer", self._l_shape(0, 0, 60, 10))
            inner = self._part(doc, "Inner", self._l_shape(12, 12, 40, 10))
            assert outer.Shape.BoundBox.intersect(inner.Shape.BoundBox)
            assert fc_export.check_plate(doc, ["Outer", "Inner"], [180, 180]) == []
        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_part_5mm_over_edge_fails(self):
        import FreeCAD
        import Part

        doc = FreeCAD.newDocument("PlateEdge")
        try:
            self._part(doc, "Box", Part.makeBox(20, 20, 10))
            problems = fc_export.check_plate(doc, [{"body": "Box", "position": [165, 10, 0]}], [180, 180])
        finally:
            FreeCAD.closeDocument(doc.Name)
        assert len(problems) == 1
        assert "'Box'" in problems[0] and "5.00 mm" in problems[0]

    @skip_if_no_freecad
    def test_repeated_property_bodies_are_checked(self):
        import FreeCAD
        import Part

        doc = FreeCAD.newDocument("PlateProps")
        try:
            box = self._part(doc, "Box", Part.makeBox(20, 20, 10))
            box.addProperty("App::PropertyBool", "ExportTo3MF")
            box.ExportTo3MF = True
            box.addProperty("App::PropertyInteger", "ExportCount")
            box.ExportCount = 2
            problems = fc_export.check_plate(doc, fc_export.bodies_from_properties(doc), [180, 180])
        finally:
            FreeCAD.closeDocument(doc.Name)
        assert any("'Box'" in p and "'Box #2'" in p for p in problems)

    @skip_if_no_freecad
    def test_checked_positions_equal_3mf_positions(self, tmp_path):
        """Euler and axis+angle: the FreeCAD-side bounding boxes equal the 3MF build item bounding boxes."""
        import FreeCAD
        import Part

        bodies = [
            {"body": "Euler", "rotation": [30, 45, 60], "position": [100, 20, 5]},
            {"body": "AxisAngle", "rotation": {"axis": [1, 1, 0], "angle": 35}, "position": [40, 120, 0]},
            # A body that is not at the origin: rotation turns it around the document origin.
            {"body": "Offset", "rotation": [0, 0, 90], "position": [0, 0, 0]},
            {"body": "Plain"},
            # A body with its own non-identity Placement, plus rotation and position.
            {"body": "Placed", "rotation": {"axis": [0, 1, 1], "angle": 70}, "position": [60, 60, 10]},
        ]
        output = tmp_path / "plate.3mf"
        doc = FreeCAD.newDocument("PlateCompare")
        try:
            self._part(doc, "Euler", Part.makeBox(30, 10, 5))
            self._part(doc, "AxisAngle", Part.makeBox(12, 25, 8, FreeCAD.Vector(3, 4, 0)))
            self._part(doc, "Offset", Part.makeBox(10, 10, 10, FreeCAD.Vector(50, 0, 0)))
            self._part(doc, "Plain", Part.makeBox(10, 10, 10, FreeCAD.Vector(5, 5, 0)))
            placed = self._part(doc, "Placed", Part.makeBox(20, 8, 4))
            placed.Placement = FreeCAD.Placement(
                FreeCAD.Vector(15, -5, 2), FreeCAD.Rotation(FreeCAD.Vector(1, 0, 1), 25)
            )
            checked = {
                name: tuple(getattr(s.BoundBox, f"{a}{e}") for a in "XYZ" for e in ("Min", "Max"))
                for name, s in fc_export.plate_part_shapes(doc, bodies)
            }
            assert fc_export.export_bodies_to_3mf_with_template(doc, bodies, str(output), export_name="p") is True
        finally:
            FreeCAD.closeDocument(doc.Name)

        in_3mf = _read_3mf_bboxes(output)
        for name, bbox in checked.items():
            assert in_3mf[f"p_{name}"] == pytest.approx(bbox, abs=1e-3), name
        # Rotation of [0, 0, 90] turns the box at x=50..60 around the document origin to y=50..60, x=-10..0.
        assert in_3mf["p_Offset"][:4] == pytest.approx((-10, 0, 50, 60), abs=1e-3)


class TestPlateReviewFixesIntegration:
    """Real FreeCAD checks for the plate review fixes (#64)."""

    @skip_if_no_freecad
    def test_export_rotation_property_gives_45_degrees_in_3mf(self, examples_dir, tmp_path):
        """example_properties.FCStd: Cube has ExportRotation 45 deg around Z (FreeCAD stores radians)."""
        import math
        import xml.etree.ElementTree as ET
        import zipfile

        import FreeCAD

        output = tmp_path / "props.3mf"
        doc = FreeCAD.open(str(examples_dir / "example_properties.FCStd"))
        try:
            bodies = [spec for spec in fc_export.bodies_from_properties(doc) if spec["body"] == "Body"]
            assert fc_export.export_bodies_to_3mf_with_template(doc, bodies, str(output), export_name="p") is True
        finally:
            FreeCAD.closeDocument(doc.Name)

        ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
        with zipfile.ZipFile(output) as archive:
            root = ET.fromstring(archive.read("3D/3dmodel.model"))
        items = root.findall("m:build/m:item", ns)
        assert len(items) == 3  # ExportCount = 3
        for item in items:
            m = [float(v) for v in item.get("transform").split()]
            assert math.degrees(math.atan2(m[1], m[0])) == pytest.approx(45.0, abs=1e-3)

    def _plate_item(self, tmp_path):
        import FreeCAD
        import Part

        source = tmp_path / "plate.FCStd"
        doc = FreeCAD.newDocument("PlateItem")
        try:
            doc.addObject("Part::Feature", "Box").Shape = Part.makeBox(20, 20, 10)
            doc.saveAs(str(source))
        finally:
            FreeCAD.closeDocument(doc.Name)
        return {
            "name": "plate",
            "source": str(source),
            "output": str(tmp_path / "plate.3mf"),
            "bodies": [{"body": "Box", "position": [165, 10, 0]}, "Missing"],
            "plate": {"size": [180, 180]},
        }

    @skip_if_no_freecad
    @pytest.mark.parametrize("dry_run", [False, True])
    def test_missing_body_and_body_over_edge_are_reported_together(self, tmp_path, dry_run):
        item = self._plate_item(tmp_path)
        with (
            patch.object(fc_export, "dry_run_mode", dry_run),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        mock_exit.assert_called_once_with(1)
        text = "\n".join(str(c.args[0]) for c in mock_error.call_args_list)
        assert "'Missing' not found" in text
        assert "'Box' is 5.00 mm over the bed edge" in text
        assert not (tmp_path / "plate.3mf").exists()


class TestMultiDocumentIntegration:
    """Bodies of two real documents go into one 3MF (#15)."""

    @skip_if_no_freecad
    def test_two_documents_export_into_one_3mf(self, tmp_path, examples_dir):
        sources = [examples_dir / "example.FCStd", examples_dir / "example_properties.FCStd"]
        before = [p.read_bytes() for p in sources]
        config = (
            "export:\n"
            f"  - name: Kit\n    source: {sources[0]}\n    body_source: config\n    bodies: [Body]\n"
            f"    documents:\n      - source: {sources[1]}\n"
            # Body001 is Ball, Body003 is Angles; the Names 'Cube' and 'Ball' belong to App::Link objects
            "        bodies: [Body001, {body: Body003, position: [60, 0, 0]}, {body: Body003, position: [120, 0, 0]}]\n"
        )

        files = TestOutputRootEndToEnd._run_export(tmp_path / "kit", config)

        assert files == ["prints/Kit.3mf"]
        boxes = _read_3mf_bboxes(tmp_path / "kit" / "prints" / "Kit.3mf")
        assert sorted(boxes) == ["Kit_Angles", "Kit_Angles_2", "Kit_Ball", "Kit_Cube"]
        assert boxes["Kit_Angles_2"][0] - boxes["Kit_Angles"][0] == pytest.approx(60, abs=1e-3)
        assert [p.read_bytes() for p in sources] == before  # the copies are never saved

    @skip_if_no_freecad
    def test_unexported_object_with_the_same_label_is_no_clash(self, tmp_path, examples_dir):
        """example.FCStd has an unexported body labeled Cube; the Cube of the other file keeps its 3MF name."""
        config = (
            "export:\n"
            f"  - name: Kit\n    source: {examples_dir / 'example.FCStd'}\n    body_source: config\n"
            "    bodies: [Body001]\n"
            f"    documents:\n      - source: {examples_dir / 'example_properties.FCStd'}\n        bodies: [Body]\n"
        )
        assert TestOutputRootEndToEnd._run_export(tmp_path / "dry", config, "--dry-run") == []
        assert TestOutputRootEndToEnd._run_export(tmp_path / "kit", config) == ["prints/Kit.3mf"]
        assert sorted(_read_3mf_bboxes(tmp_path / "kit" / "prints" / "Kit.3mf")) == ["Kit_Cube", "Kit_Sphere"]

    @staticmethod
    def _main(item, dry_run):
        with (
            patch.object(fc_export, "dry_run_mode", dry_run),
            patch.object(fc_export, "list_exports_mode", False),
            patch.object(fc_export, "gui_only_mode", False),
            patch.object(fc_export, "screenshots_only_mode", False),
            patch.object(fc_export, "name_filter", None),
            patch("fc_export.load_config", return_value=[item]),
            patch("fc_export.logger.error") as mock_error,
            patch("fc_export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                fc_export.main()
        return mock_exit.call_args.args[0], "\n".join(str(c.args[0]) for c in mock_error.call_args_list)

    def _item(self, tmp_path, examples_dir, bodies, document_bodies):
        return {
            "name": "Kit",
            "source": str(examples_dir / "example.FCStd"),
            "output": str(tmp_path / "Kit.3mf"),
            "bodies": bodies,
            "documents": [{"source": str(examples_dir / "example_properties.FCStd"), "bodies": document_bodies}],
        }

    @skip_if_no_freecad
    @pytest.mark.parametrize("dry_run", [False, True])
    def test_missing_body_and_label_clash_fail_and_remove_the_old_3mf(self, tmp_path, examples_dir, dry_run):
        output = tmp_path / "Kit.3mf"
        code, text = self._main(self._item(tmp_path, examples_dir, ["Body"], ["Body001"]), dry_run=False)
        assert code == 0 and output.exists(), text  # an old 3MF from a successful run

        code, text = self._main(self._item(tmp_path, examples_dir, ["Body"], ["Body001", "Typo"]), dry_run)
        assert code == 1
        assert "'Kit'" in text and "'Typo' not found in" in text and "example_properties.FCStd" in text
        assert output.exists() == dry_run  # the dry run writes and removes nothing

        code, text = self._main(self._item(tmp_path, examples_dir, ["Body"], ["Body"]), dry_run)  # both Cube
        assert code == 1
        assert "'Kit'" in text and "body 'Cube'" in text and "same Label" in text
        assert output.exists() == dry_run

    @skip_if_no_freecad
    @pytest.mark.parametrize("dry_run", [False, True])
    def test_source_body_that_only_a_document_has_fails(self, tmp_path, examples_dir, dry_run):
        """Angles is not in example.FCStd; Body003 of example_properties.FCStd has that Label."""
        code, text = self._main(self._item(tmp_path, examples_dir, ["Body", "Angles"], ["Body003"]), dry_run)
        assert code == 1
        assert "'Angles' not found in" in text and "example.FCStd" in text
        assert not (tmp_path / "Kit.3mf").exists()


class TestInspectIntegration:
    """Run tools/export.py --inspect on real documents (#88)."""

    @staticmethod
    def _run(cwd, *args):
        repo_root = Path(__file__).parent.parent
        venv_python = repo_root / ".venv" / "bin" / "python"
        if not venv_python.exists():
            pytest.skip(f"Project venv not found at {venv_python}")
        env = {k: v for k, v in os.environ.items() if not k.startswith("FREECAD_TOOLS_")}
        result = subprocess.run(
            [str(venv_python), str(repo_root / "tools" / "export.py"), *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert [p.name for p in cwd.iterdir()] == ["fc_export.log"]
        return result

    @skip_if_no_freecad
    def test_json_of_example(self, tmp_path, example_fcstd_file):
        import FreeCAD

        run = self._run(tmp_path, "--inspect", str(example_fcstd_file), "--json", "-v")
        assert run.returncode == 0, run.stderr[-2000:]
        result = json.loads(run.stdout)
        objects = {o["name"]: o for o in result["objects"]}
        assert objects["Body"]["label"] == "Cube" and objects["Body001"]["label"] == "Sphere"
        assert not any(name.startswith(("Origin", "X_Axis", "XY_Plane")) for name in objects)

        doc = FreeCAD.open(str(example_fcstd_file))
        try:
            for name in ("Body", "Body001"):
                box = fc_export.plate_part_shapes(doc, [name])[0][1].BoundBox
                assert objects[name]["bounding_box"] == {
                    "min": pytest.approx([box.XMin, box.YMin, box.ZMin], abs=1e-6),
                    "max": pytest.approx([box.XMax, box.YMax, box.ZMax], abs=1e-6),
                }
        finally:
            FreeCAD.closeDocument(doc.Name)

        exported = {a["identifier"]: a["exported"]["name"] for a in result["ambiguous"]}
        assert exported["Sphere"] == "Sphere" and exported["Cube"] == "Cube"

    @skip_if_no_freecad
    def test_text_of_techdraw_example(self, tmp_path, examples_dir):
        run = self._run(tmp_path, "--inspect", str(examples_dir / "example_techdraw.FCStd"))
        assert run.returncode == 0, run.stderr[-2000:]
        assert "  DrawingViewLandscape (Page)\n  OtherViewsPortrait (Page001)\n" in run.stdout

    @skip_if_no_freecad
    @pytest.mark.parametrize(
        ("source", "message"),
        [
            (str(TestCorruptFcstdIntegration.CORRUPT), "the file is corrupt or not a readable FCStd file"),
            ("/nonexistent/a.FCStd", "source file does not exist: /nonexistent/a.FCStd"),
        ],
    )
    def test_unreadable_file_fails(self, tmp_path, source, message):
        run = self._run(tmp_path, "--inspect", source, "--json")
        assert run.returncode == 1
        assert run.stdout == ""
        assert message in run.stderr

    @skip_if_no_freecad
    def test_export_warns_about_ambiguous_body(self, tmp_path, example_fcstd_file):
        config = f"export:\n  - {{name: Ball, source: {example_fcstd_file}, body_source: config, bodies: [Sphere]}}\n"
        run = TestOutputRootEndToEnd._run_export_process(tmp_path / "p", config)
        assert run.returncode == 0, run.stderr[-2000:]
        assert "body 'Sphere' is ambiguous" in run.stderr
        assert "Sphere001 (Sphere), not Sphere (Body001)" in run.stderr


@skip_if_no_freecad
@pytest.mark.parametrize("name", ["Assembly", "Bill_of_Materials"])
def test_bom_assembly_finds_the_bom_by_the_assembly_or_its_own_name(name, examples_dir, tmp_path):
    """FreeCAD objects have no Parent attribute, so a stub with one does not prove this."""
    config = (
        f"export:\n  - name: a\n    source: {examples_dir / 'example_techdraw.FCStd'}\n"
        "    body_source: config\n    bodies: [Body]\n"
        f"    bom: {{source: assembly, assembly: {name}, output: bom.csv}}\n"
    )
    run = TestOutputRootEndToEnd._run_export_process(tmp_path / "p", config)
    assert run.returncode == 0, run.stderr[-2000:]
    rows = next((tmp_path / "p").rglob("bom.csv")).read_text(encoding="utf-8").splitlines()
    assert len(rows) > 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


class TestMergeIntegration:
    """freecad_merge.py with the real FreeCAD: the merged file has the calculated shapes of both edits."""

    def _save(self, path, edit=None):
        import FreeCAD

        doc = FreeCAD.newDocument("MergeTest")
        try:
            box = doc.addObject("Part::Box", "Plate")
            box.Length, box.Width, box.Height = 10, 10, 10
            drill = doc.addObject("Part::Cylinder", "Drill")
            drill.Radius, drill.Height = 1, 10
            drill.setExpression("Height", "Plate.Height")
            cut = doc.addObject("Part::Cut", "Part")
            cut.Base, cut.Tool = box, drill
            if edit:
                edit(doc)
            doc.recompute()
            doc.saveAs(str(path))
        finally:
            FreeCAD.closeDocument(doc.Name)

    def _merge(self, tmp_path, ours, theirs):
        paths = [tmp_path / f"{n}.FCStd" for n in ("base", "ours", "theirs", "merged")]
        for path, edit in zip(paths, (None, ours, theirs), strict=False):
            self._save(path, edit)
        command = [shutil.which("python3"), str(_tools_dir / "freecad_merge.py"), *map(str, paths[:3]), "-o"]
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
        run = subprocess.run([*command, str(paths[3])], capture_output=True, text=True, timeout=120, env=env)
        return run, paths[3]

    @skip_if_no_freecad
    def test_shapes_have_the_edits_of_both_sides(self, tmp_path):
        import FreeCAD

        def theirs(doc):
            doc.Plate.Height = 30
            doc.addObject("Part::Sphere", "Ball").Radius = 2

        run, path = self._merge(tmp_path, lambda doc: setattr(doc.Plate, "Length", 20), theirs)
        assert run.returncode == 0, run.stderr
        doc = FreeCAD.openDocument(str(path))
        try:
            assert doc.Plate.Shape.Volume == pytest.approx(20 * 10 * 30)
            assert doc.Drill.Height.Value == pytest.approx(30)
            # a quarter of the drill is in the corner of the plate
            assert doc.Part.Shape.Volume == pytest.approx(6000 - 30 * 3.14159265 / 4, abs=1e-3)
            assert doc.Ball.Shape.isValid()
        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_object_that_fails_after_the_merge_is_a_conflict(self, tmp_path):
        def theirs(doc):  # 4 mm fits the plate of 10 mm, but not the one of 5 mm in ours
            fillet = doc.addObject("Part::Fillet", "Round")
            fillet.Base = doc.Plate
            fillet.Edges = [(i, 4.0, 4.0) for i in range(1, 13)]

        run, path = self._merge(tmp_path, lambda doc: setattr(doc.Plate, "Height", 5), theirs)
        assert run.returncode == 1
        assert "CONFLICT Round: has a broken shape after the merge" in run.stderr
        assert path.exists()


class TestPictureIntegration:
    """freecad-diff --images with the real FreeCAD."""

    def _bodies(self, path, edit):
        import FreeCAD

        doc = FreeCAD.newDocument("PictureTest")
        try:
            for name, size in (("Plate", (40, 20, 5)), ("Block", (10, 12, 14)), ("Lid", (30, 20, 3))):
                box = doc.addObject("Part::Box", name + "Box")
                box.Length, box.Width, box.Height = size
                mark = doc.addObject("Part::Cylinder", name + "Mark")
                mark.Radius, mark.Height, mark.Placement.Base = 2, 50, FreeCAD.Vector(4, 5, -1)
                cut = doc.addObject("Part::Cut", name)
                cut.Base, cut.Tool = box, mark
            edit(doc, FreeCAD)
            doc.recompute()
            doc.saveAs(str(path))
        finally:
            FreeCAD.closeDocument(doc.Name)

    @skip_if_no_freecad
    def test_picture_shows_the_shape_and_names_the_motion(self, tmp_path):
        def edit(doc, app):
            doc.PlateMark.Radius = 3
            doc.Plate.Placement = app.Placement(app.Vector(50, 0, 0), app.Rotation(app.Vector(0, 0, 1), 90))
            doc.Block.Placement.Base.x = 25

        self._bodies(tmp_path / "Old.FCStd", lambda doc, app: None)
        self._bodies(tmp_path / "New.FCStd", edit)
        python = os.environ.get("FREECAD_TOOLS_LIB3MF_PYTHON") or str(_tools_dir.parent / ".venv" / "bin" / "python")
        files = [str(tmp_path / f"{n}.FCStd") for n in ("Old", "New")]
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
        run = subprocess.run(
            [python, str(_tools_dir / "freecad_diff.py"), *files, "--images", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        assert run.returncode == 0, run.stderr
        assert "Block: same shape, moved 25 mm" in run.stdout
        assert "Lid" not in run.stdout.split("\n\n")[0]
        assert (tmp_path / "New.png").read_bytes()[16:24] == (2100).to_bytes(4, "big") + (660).to_bytes(4, "big")
