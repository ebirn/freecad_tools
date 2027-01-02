#!/usr/bin/env python3
"""Unit tests for lib3mf_utils.py."""

import json
import locale
import struct
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add tools/ to path
_test_dir = Path(__file__).parent
_tools_dir = _test_dir.parent / "tools"
sys.path.insert(0, str(_tools_dir))


def create_minimal_binary_stl(file_path: Path, triangles: list) -> None:
    """Create a minimal binary STL file for testing.

    Args:
        file_path: Path to write STL file
        triangles: List of [(x1,y1,z1), (x2,y2,z2), (x3,y3,z3)] vertex tuples
    """
    with open(file_path, "wb") as f:
        # Write 80-byte header
        header = b"Tests STL file                                    "
        f.write(header.ljust(80, b" "))

        # Write triangle count
        f.write(struct.pack("<I", len(triangles)))

        # Write triangles
        for tri in triangles:
            # Write normal (ignored but required)
            f.write(struct.pack("<fff", 0.0, 0.0, 1.0))

            # Write 3 vertices
            for x, y, z in tri:
                f.write(struct.pack("<fff", x, y, z))

            # Write attribute byte count
            f.write(struct.pack("<H", 0))


class TestConvertSTLToLib3MFMesh:
    """Tests for convert_stl_to_lib3mf_mesh function."""

    def test_raises_on_missing_file(self, tmp_path):
        """Should raise FileNotFoundError when STL doesn't exist."""
        # Given
        import lib3mf_utils

        missing_file = str(tmp_path / "nonexistent.stl")
        mock_mesh = MagicMock()

        # When/Then
        with pytest.raises(FileNotFoundError):
            lib3mf_utils.convert_stl_to_lib3mf_mesh(missing_file, mock_mesh)

    def test_parses_single_triangle_stl(self, tmp_path):
        """Should parse STL with single triangle."""
        # Given
        import lib3mf_utils

        stl_path = tmp_path / "single_tri.stl"
        create_minimal_binary_stl(stl_path, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])

        mock_mesh = MagicMock()
        mock_mesh.AddVertex = MagicMock()
        mock_mesh.AddTriangle = MagicMock()

        # Mock lib3mf.Position
        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_pos = MagicMock()
            mock_pos.Coordinates = [0.0, 0.0, 0.0]
            mock_lib3mf.Position.return_value = mock_pos

            # When
            metrics = lib3mf_utils.convert_stl_to_lib3mf_mesh(str(stl_path), mock_mesh)

            # Then
            # Should have 3 unique vertices for the triangle
            assert mock_mesh.AddVertex.call_count >= 3
            # Should return metrics dict
            assert isinstance(metrics, dict)
            assert "vertex_count" in metrics
            assert "triangle_count" in metrics
            assert metrics["vertex_count"] >= 3

    def test_deduplicates_vertices(self, tmp_path):
        """Should deduplicate identical vertices."""
        # Given
        import lib3mf_utils

        # Triangle with shared vertices (all vertices at same position = degenerate but tests dedup)
        stl_path = tmp_path / "degenerate.stl"
        create_minimal_binary_stl(stl_path, [[(0, 0, 0), (0, 0, 0), (0, 0, 0)]])

        mock_mesh = MagicMock()
        mock_mesh.AddVertex = MagicMock()
        mock_mesh.AddTriangle = MagicMock()

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_pos = MagicMock()
            mock_pos.Coordinates = [0.0, 0.0, 0.0]
            mock_lib3mf.Position.return_value = mock_pos

            # When
            metrics = lib3mf_utils.convert_stl_to_lib3mf_mesh(str(stl_path), mock_mesh)

            # Then - vertices should be deduplicated to 1
            assert mock_mesh.AddVertex.call_count == 1
            # Should return metrics dict
            assert isinstance(metrics, dict)
            assert metrics["vertex_count"] == 1


class TestAddMetadataToModel:
    """Tests for add_metadata_to_model function."""

    def test_does_nothing_without_metadata(self):
        """Should do nothing when metadata is None or empty."""
        # Given
        import lib3mf_utils

        mock_model = MagicMock()
        mock_model.GetMetaDataGroup = MagicMock()

        # When
        lib3mf_utils.add_metadata_to_model(mock_model, None)
        lib3mf_utils.add_metadata_to_model(mock_model, {})

        # Then
        mock_model.GetMetaDataGroup.assert_not_called()

    def test_adds_metadata_items(self):
        """Should add metadata items to model."""
        # Given
        import lib3mf_utils

        mock_model = MagicMock()
        mock_metadata_group = MagicMock()
        mock_model.GetMetaDataGroup.return_value = mock_metadata_group

        metadata = {
            "Project": "TestProject",
            "Version": "1.0",
        }

        # When
        lib3mf_utils.add_metadata_to_model(mock_model, metadata)

        # Then
        assert mock_metadata_group.AddMetaData.call_count == 2


class Test3MFCreateFromSTLs:
    """Tests for create_3mf_from_stls function."""

    @patch("lib3mf_utils.get_wrapper")
    def test_creates_3mf_file(self, mock_get_wrapper, tmp_path):
        """Should create a valid 3MF file."""
        # Given
        from unittest.mock import MagicMock

        import lib3mf_utils

        mock_wrapper = MagicMock()
        mock_model = MagicMock()
        mock_writer = MagicMock()

        mock_wrapper.CreateModel.return_value = mock_model
        mock_model.QueryWriter.return_value = mock_writer

        mock_get_wrapper.return_value = mock_wrapper

        # Create test STL file
        stl_file = tmp_path / "test.stl"
        create_minimal_binary_stl(stl_file, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])

        output_file = tmp_path / "output.3mf"
        stl_files = [("TestMesh", str(stl_file))]

        # Mock STL conversion to avoid actual lib3mf calls and return metrics
        mock_metrics = {"vertex_count": 3, "triangle_count": 1, "file_size": 148}
        # Mock Path.stat to return a fake file size (for output_file_size in metrics)
        mock_stat = MagicMock()
        mock_stat.st_size = 500
        with (
            patch.object(lib3mf_utils, "convert_stl_to_lib3mf_mesh", return_value=mock_metrics),
            patch("lib3mf_utils.Path") as mock_path,
        ):
            mock_path_instance = MagicMock()
            mock_path_instance.stat.return_value = mock_stat
            mock_path.return_value = mock_path_instance

            # When
            success, metrics = lib3mf_utils.create_3mf_from_stls(stl_files, str(output_file))

            # Then
            assert success is True
            assert "total_vertex_count" in metrics
            assert "total_triangle_count" in metrics
            assert metrics["total_vertex_count"] == 3
            assert metrics["total_triangle_count"] == 1
            assert metrics["output_file_size"] == 500
            mock_model.AddMeshObject.assert_called_once()
            mock_writer.WriteToFile.assert_called_once_with(str(output_file))

    @patch("lib3mf_utils.get_wrapper")
    def test_handles_template(self, mock_get_wrapper, tmp_path):
        """Should handle optional template file."""
        # Given
        from unittest.mock import MagicMock

        import lib3mf_utils

        mock_wrapper = MagicMock()
        mock_model = MagicMock()
        mock_writer = MagicMock()

        mock_wrapper.CreateModel.return_value = mock_model
        mock_model.QueryWriter.return_value = mock_writer
        mock_get_wrapper.return_value = mock_wrapper

        # Create test STL
        stl_file = tmp_path / "test.stl"
        create_minimal_binary_stl(stl_file, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])

        # Create template (just the 3MF structure)
        template_file = tmp_path / "template.3mf"
        output_file = tmp_path / "output.3mf"
        stl_files = [("TestMesh", str(stl_file))]

        # Mock STL conversion to return metrics
        mock_metrics = {"vertex_count": 3, "triangle_count": 1, "file_size": 148}
        # Mock Path.stat for output file size
        mock_stat = MagicMock()
        mock_stat.st_size = 500
        # When - template path is passed
        with (
            patch.object(lib3mf_utils, "convert_stl_to_lib3mf_mesh", return_value=mock_metrics),
            patch("lib3mf_utils.Path") as mock_path,
        ):
            mock_path_instance = MagicMock()
            mock_path_instance.stat.return_value = mock_stat
            mock_path.return_value = mock_path_instance

            success, metrics = lib3mf_utils.create_3mf_from_stls(
                stl_files, str(output_file), template_path=str(template_file)
            )

        # Then - template parameter is accepted
        assert success is True
        assert "total_vertex_count" in metrics
        assert metrics["total_vertex_count"] == 3
        assert metrics["output_file_size"] == 500


class TestCreateFromJsonConfig:
    """Tests for create_from_json_config function."""

    def test_raises_on_missing_file(self):
        """Should raise error when config file doesn't exist."""
        # Given
        import lib3mf_utils

        # When/Then
        with pytest.raises(FileNotFoundError):
            lib3mf_utils.create_from_json_config("/nonexistent/config.json")

    def test_rejects_empty_output_path(self, tmp_path):
        """Should reject config without output_path."""
        # Given

        import lib3mf_utils

        config_file = tmp_path / "no_output.json"
        config_file.write_text('{"stl_files": []}')

        # When/Then
        success, metrics = lib3mf_utils.create_from_json_config(str(config_file))
        assert success is False

    def test_rejects_empty_stl_files(self, tmp_path):
        """Should reject config without stl_files."""
        # Given
        import lib3mf_utils

        config_file = tmp_path / "no_stl.json"
        config_file.write_text('{"output_path": "output.3mf"}')

        # When/Then
        success, metrics = lib3mf_utils.create_from_json_config(str(config_file))
        assert success is False

    def test_parses_valid_config(self, tmp_path):
        """Should parse valid JSON configuration."""
        # Given
        import lib3mf_utils

        config_file = tmp_path / "valid.json"
        config = {
            "output_path": str(tmp_path / "output.3mf"),
            "stl_files": [{"label": "Mesh1", "path": "/fake/path.stl"}],
        }
        config_file.write_text(json.dumps(config))

        # When/Then - should attempt to create (will fail on missing STL but validates JSON parsing)
        success, metrics = lib3mf_utils.create_from_json_config(str(config_file))
        assert success is False  # Fails because STL doesn't exist, but JSON was valid


class TestSTLCreation:
    """Tests for STL file creation helper."""

    def test_create_minimal_binary_stl(self, tmp_path):
        """Should create valid binary STL."""
        # Given
        stl_file = tmp_path / "triangle.stl"
        triangles = [
            [(0, 0, 0), (1, 0, 0), (0, 1, 0)],
            [(1, 0, 0), (1, 1, 0), (0, 1, 0)],
        ]

        # When
        create_minimal_binary_stl(stl_file, triangles)

        # Then
        assert stl_file.exists()

        # Verify structure
        with open(stl_file, "rb") as f:
            header = f.read(80)
            assert len(header) == 80

            tri_count = struct.unpack("<I", f.read(4))[0]
            assert tri_count == 2

            # Read triangles
            for _ in range(tri_count):
                struct.unpack("<fff", f.read(12))  # normal (ignored)
                for _ in range(3):
                    struct.unpack("<fff", f.read(12))  # vertex (ignored)
                struct.unpack("<H", f.read(2))  # attribute (ignored)


class TestAxisAngleTransform:
    """Tests for axis+angle rotation transform creation (mock-based).

    NOTE: lib3mf Transform.Fields is column-major 4x3: Fields[col][row].
    Mock shape must be [[0]*3 for _ in range(4)] to match real lib3mf.
    Translation lives at Fields[3][0..2], NOT Fields[row][3].
    """

    def test_create_euler_transform_with_axis_angle_dict(self):
        """Should create transform from axis+angle dict format."""
        # Given
        import lib3mf_utils

        rotation = {"axis": [0, 0, 1], "angle": 90}  # 90 deg around Z

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_transform = MagicMock()
            mock_transform.Fields = [[0] * 3 for _ in range(4)]  # 4 cols x 3 rows
            mock_lib3mf.Transform.return_value = mock_transform

            # When
            result = lib3mf_utils.create_euler_transform(rotation)

            # Then
            assert result is not None
            assert mock_lib3mf.Transform.called

    def test_create_euler_transform_with_euler_list(self):
        """Should still create transform from Euler list (backward compat)."""
        # Given
        import lib3mf_utils

        rotation = [45, 0, 0]  # Euler X rotation

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_transform = MagicMock()
            mock_transform.Fields = [[0] * 3 for _ in range(4)]
            mock_lib3mf.Transform.return_value = mock_transform

            # When
            result = lib3mf_utils.create_euler_transform(rotation)

            # Then
            assert result is not None

    def test_create_euler_transform_with_none_rotation(self):
        """Should create identity transform when rotation is None."""
        # Given
        import lib3mf_utils

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_transform = MagicMock()
            mock_transform.Fields = [[0] * 3 for _ in range(4)]
            mock_lib3mf.Transform.return_value = mock_transform

            # When
            result = lib3mf_utils.create_euler_transform(None, position=[10, 20, 30])

            # Then
            assert result is not None
            # Identity rotation columns (diagonal)
            assert mock_transform.Fields[0][0] == 1
            assert mock_transform.Fields[1][1] == 1
            assert mock_transform.Fields[2][2] == 1
            # Translation in Fields[3] (column-major)
            assert mock_transform.Fields[3][0] == 10
            assert mock_transform.Fields[3][1] == 20
            assert mock_transform.Fields[3][2] == 30

    def test_axis_angle_zero_axis_uses_default(self):
        """Should use default Z-axis when axis is zero length."""
        # Given
        import lib3mf_utils

        rotation = {"axis": [0, 0, 0], "angle": 45}

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_transform = MagicMock()
            mock_transform.Fields = [[0] * 3 for _ in range(4)]
            mock_lib3mf.Transform.return_value = mock_transform

            # When - should not crash, use default axis
            result = lib3mf_utils.create_euler_transform(rotation)

            # Then
            assert result is not None

    def test_axis_angle_normalizes_axis(self):
        """Should normalize axis vector."""
        # Given
        import lib3mf_utils

        # Non-unit axis
        rotation = {"axis": [2, 0, 0], "angle": 180}

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_transform = MagicMock()
            mock_transform.Fields = [[0] * 3 for _ in range(4)]
            mock_lib3mf.Transform.return_value = mock_transform

            # When
            result = lib3mf_utils.create_euler_transform(rotation)

            # Then - should handle non-normalized axis
            assert result is not None

    def test_create_euler_transform_with_invalid_dict_format(self):
        """Should handle invalid dict rotation format gracefully."""
        # Given
        import lib3mf_utils

        rotation = {"invalid": "format"}

        with patch.object(lib3mf_utils, "lib3mf") as mock_lib3mf:
            mock_transform = MagicMock()
            mock_transform.Fields = [[0] * 3 for _ in range(4)]
            mock_lib3mf.Transform.return_value = mock_transform

            # When - should not crash
            result = lib3mf_utils.create_euler_transform(rotation)

            # Then - should return identity transform
            assert result is not None


class TestQualityMetrics:
    """Tests for quality metrics functions (vertex/triangle counting, 3MF validation)."""

    def test_convert_stl_returns_metrics(self, tmp_path):
        """Should return vertex/triangle/file_size metrics."""
        import lib3mf_utils

        # Create test STL file with 1 triangle
        stl_path = tmp_path / "test.stl"
        create_minimal_binary_stl(stl_path, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])

        mock_mesh = MagicMock()
        mock_mesh.AddVertex = MagicMock()
        mock_mesh.AddTriangle = MagicMock()

        with patch.object(lib3mf_utils, "lib3mf"):
            # When
            metrics = lib3mf_utils.convert_stl_to_lib3mf_mesh(str(stl_path), mock_mesh)

            # Then
            assert isinstance(metrics, dict)
            assert "vertex_count" in metrics
            assert "triangle_count" in metrics
            assert "file_size" in metrics
            assert metrics["vertex_count"] == 3
            assert metrics["triangle_count"] == 1
            assert metrics["file_size"] > 0

    def test_validate_3mf_file_valid(self, tmp_path):
        """Should validate a real 3MF file."""
        import lib3mf_utils

        # Use the example 3MF file
        example_3mf = Path(__file__).parent.parent / "examples" / "example.3mf"
        if example_3mf.exists():
            result = lib3mf_utils.validate_3mf_file(str(example_3mf))
            assert result["is_valid"] is True
            assert result["has_model"] is True
            assert result["file_size"] > 0

    def test_validate_3mf_file_missing(self, tmp_path):
        """Should handle missing file."""
        import lib3mf_utils

        result = lib3mf_utils.validate_3mf_file("/nonexistent/file.3mf")
        assert result["is_valid"] is False
        assert result["file_size"] == 0

    def test_validate_3mf_file_not_zip(self, tmp_path):
        """Should handle non-ZIP file."""
        import lib3mf_utils

        # Create a fake file
        fake_file = tmp_path / "fake.3mf"
        fake_file.write_text("not a zip file")

        result = lib3mf_utils.validate_3mf_file(str(fake_file))
        assert result["is_valid"] is False
        assert result["error"] is not None

    def test_create_3mf_from_stls_returns_metrics(self, tmp_path):
        """Should return quality metrics when creating 3MF from STL files."""
        import lib3mf_utils

        # Mock the lib3mf wrapper
        with patch("lib3mf_utils.get_wrapper") as mock_get_wrapper:
            mock_wrapper = MagicMock()
            mock_model = MagicMock()
            mock_writer = MagicMock()

            mock_wrapper.CreateModel.return_value = mock_model
            mock_model.QueryWriter.return_value = mock_writer

            mock_get_wrapper.return_value = mock_wrapper

            # Create test STL file
            stl_file = tmp_path / "test.stl"
            create_minimal_binary_stl(stl_file, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])

            output_file = tmp_path / "output.3mf"
            stl_files = [("TestMesh", str(stl_file))]

            # Mock STL conversion metrics and Path.stat
            mock_stl_metrics = {"vertex_count": 3, "triangle_count": 1, "file_size": 148}
            mock_stat = MagicMock()
            mock_stat.st_size = 500
            with (
                patch.object(lib3mf_utils, "convert_stl_to_lib3mf_mesh", return_value=mock_stl_metrics),
                patch.object(lib3mf_utils, "create_euler_transform", return_value=MagicMock()),
                patch("lib3mf_utils.Path") as mock_path,
            ):
                mock_path_instance = MagicMock()
                mock_path_instance.stat.return_value = mock_stat
                mock_path.return_value = mock_path_instance

                # When
                success, metrics = lib3mf_utils.create_3mf_from_stls(stl_files, str(output_file))

                # Then
                assert success is True
                assert "total_vertex_count" in metrics
                assert "total_triangle_count" in metrics
                assert "output_file_size" in metrics
                assert metrics["total_vertex_count"] == 3
                assert metrics["total_triangle_count"] == 1
                assert metrics["output_file_size"] == 500

    def test_create_3mf_from_stls_falls_back_to_identity_on_transform_error(self, tmp_path):
        """Should retry AddBuildItem with identity transform on transform errors."""
        import lib3mf_utils

        with patch("lib3mf_utils.get_wrapper") as mock_get_wrapper:
            mock_wrapper = MagicMock()
            mock_model = MagicMock()
            mock_writer = MagicMock()
            mock_mesh = MagicMock()

            mock_wrapper.CreateModel.return_value = mock_model
            mock_model.QueryWriter.return_value = mock_writer
            mock_model.AddMeshObject.return_value = mock_mesh
            mock_get_wrapper.return_value = mock_wrapper

            # First AddBuildItem call fails, second succeeds
            mock_model.AddBuildItem.side_effect = [Exception("invalid index"), None]

            stl_file = tmp_path / "test.stl"
            create_minimal_binary_stl(stl_file, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])
            output_file = tmp_path / "output.3mf"
            stl_files = [("TestMesh", str(stl_file))]

            mock_stl_metrics = {"vertex_count": 3, "triangle_count": 1, "file_size": 148}
            mock_stat = MagicMock()
            mock_stat.st_size = 500

            with (
                patch.object(lib3mf_utils, "convert_stl_to_lib3mf_mesh", return_value=mock_stl_metrics),
                patch.object(lib3mf_utils, "create_euler_transform", return_value=MagicMock()),
                patch("lib3mf_utils.Path") as mock_path,
            ):
                mock_path_instance = MagicMock()
                mock_path_instance.stat.return_value = mock_stat
                mock_path.return_value = mock_path_instance

                success, _metrics = lib3mf_utils.create_3mf_from_stls(
                    stl_files,
                    str(output_file),
                    transforms=[{"rotation": [45, 0, 0], "position": [1, 2, 3]}],
                )

            assert success is True
            assert mock_model.AddBuildItem.call_count == 2

    def test_create_3mf_from_stls_uses_identity_when_transform_build_fails(self, tmp_path):
        """Should continue export when create_euler_transform raises."""
        import lib3mf_utils

        with patch("lib3mf_utils.get_wrapper") as mock_get_wrapper:
            mock_wrapper = MagicMock()
            mock_model = MagicMock()
            mock_writer = MagicMock()
            mock_mesh = MagicMock()

            mock_wrapper.CreateModel.return_value = mock_model
            mock_model.QueryWriter.return_value = mock_writer
            mock_model.AddMeshObject.return_value = mock_mesh
            mock_get_wrapper.return_value = mock_wrapper

            stl_file = tmp_path / "test.stl"
            create_minimal_binary_stl(stl_file, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])
            output_file = tmp_path / "output.3mf"
            stl_files = [("TestMesh", str(stl_file))]

            mock_stl_metrics = {"vertex_count": 3, "triangle_count": 1, "file_size": 148}
            mock_stat = MagicMock()
            mock_stat.st_size = 500

            with (
                patch.object(lib3mf_utils, "convert_stl_to_lib3mf_mesh", return_value=mock_stl_metrics),
                patch.object(lib3mf_utils, "create_euler_transform", side_effect=Exception("invalid index")),
                patch("lib3mf_utils.Path") as mock_path,
            ):
                mock_path_instance = MagicMock()
                mock_path_instance.stat.return_value = mock_stat
                mock_path.return_value = mock_path_instance

                success, _metrics = lib3mf_utils.create_3mf_from_stls(
                    stl_files,
                    str(output_file),
                    transforms=[{"rotation": [45, 0, 0], "position": [1, 2, 3]}],
                )

            assert success is True
            mock_model.AddBuildItem.assert_called_once()


class TestTransformFieldsLayout:
    """Tests verifying lib3mf Transform Fields use correct column-major layout.

    lib3mf Transform.Fields is a 4x3 matrix (column-major):
      Fields[0][0..2] = X-axis column (rotation col 0)
      Fields[1][0..2] = Y-axis column (rotation col 1)
      Fields[2][0..2] = Z-axis column (rotation col 2)
      Fields[3][0..2] = Translation (x, y, z)

    Fields[i] has exactly 3 elements (j = 0, 1, 2 only).
    Translation MUST be written to Fields[3], NOT Fields[*][3].
    """

    def test_identity_with_position_uses_fields3_for_translation(self):
        """Translation must be written to Fields[3][0..2], not Fields[*][3]."""
        import lib3mf_utils

        # When: identity rotation with explicit position
        result = lib3mf_utils.create_euler_transform(None, position=[10.0, 20.0, 30.0])

        # Then: translation in Fields[3]
        assert result.Fields[3][0] == pytest.approx(10.0), "X translation must be in Fields[3][0]"
        assert result.Fields[3][1] == pytest.approx(20.0), "Y translation must be in Fields[3][1]"
        assert result.Fields[3][2] == pytest.approx(30.0), "Z translation must be in Fields[3][2]"

    def test_identity_rotation_produces_correct_basis_columns(self):
        """Identity rotation must produce unit basis columns in Fields[0..2]."""
        import lib3mf_utils

        result = lib3mf_utils.create_euler_transform(None, position=[0.0, 0.0, 0.0])

        # Fields[0] = X-axis column = (1, 0, 0)
        assert result.Fields[0][0] == pytest.approx(1.0)
        assert result.Fields[0][1] == pytest.approx(0.0)
        assert result.Fields[0][2] == pytest.approx(0.0)
        # Fields[1] = Y-axis column = (0, 1, 0)
        assert result.Fields[1][0] == pytest.approx(0.0)
        assert result.Fields[1][1] == pytest.approx(1.0)
        assert result.Fields[1][2] == pytest.approx(0.0)
        # Fields[2] = Z-axis column = (0, 0, 1)
        assert result.Fields[2][0] == pytest.approx(0.0)
        assert result.Fields[2][1] == pytest.approx(0.0)
        assert result.Fields[2][2] == pytest.approx(1.0)

    def test_euler_rotation_x90_produces_correct_columns(self):
        """90° rotation around X: Y→Z, Z→-Y. Verify column-major matrix."""

        import lib3mf_utils

        result = lib3mf_utils.create_euler_transform([90.0, 0.0, 0.0], position=[0.0, 0.0, 0.0])

        # Rx(90): col0=(1,0,0), col1=(0,0,1), col2=(0,-1,0)
        assert result.Fields[0][0] == pytest.approx(1.0, abs=1e-6)
        assert result.Fields[0][1] == pytest.approx(0.0, abs=1e-6)
        assert result.Fields[0][2] == pytest.approx(0.0, abs=1e-6)

        assert result.Fields[1][0] == pytest.approx(0.0, abs=1e-6)
        assert result.Fields[1][1] == pytest.approx(0.0, abs=1e-6)
        assert result.Fields[1][2] == pytest.approx(1.0, abs=1e-6)

        assert result.Fields[2][0] == pytest.approx(0.0, abs=1e-6)
        assert result.Fields[2][1] == pytest.approx(-1.0, abs=1e-6)
        assert result.Fields[2][2] == pytest.approx(0.0, abs=1e-6)

    def test_euler_rotation_with_position_sets_both(self):
        """Rotation + position must set rotation columns AND Fields[3] translation."""
        import lib3mf_utils

        result = lib3mf_utils.create_euler_transform([0.0, 0.0, 0.0], position=[5.0, 6.0, 7.0])

        # Identity rotation columns
        assert result.Fields[0][0] == pytest.approx(1.0, abs=1e-6)
        assert result.Fields[1][1] == pytest.approx(1.0, abs=1e-6)
        assert result.Fields[2][2] == pytest.approx(1.0, abs=1e-6)
        # Translation in Fields[3]
        assert result.Fields[3][0] == pytest.approx(5.0)
        assert result.Fields[3][1] == pytest.approx(6.0)
        assert result.Fields[3][2] == pytest.approx(7.0)

    def test_axis_angle_z90_with_position_sets_translation(self):
        """Axis+angle rotation with position must write translation to Fields[3]."""
        import lib3mf_utils

        rotation = {"axis": [0, 0, 1], "angle": 90}
        result = lib3mf_utils.create_euler_transform(rotation, position=[1.0, 2.0, 3.0])

        # Translation in Fields[3]
        assert result.Fields[3][0] == pytest.approx(1.0), "X translation must be in Fields[3][0]"
        assert result.Fields[3][1] == pytest.approx(2.0), "Y translation must be in Fields[3][1]"
        assert result.Fields[3][2] == pytest.approx(3.0), "Z translation must be in Fields[3][2]"

        # 90° around Z: col0=(0,1,0), col1=(-1,0,0), col2=(0,0,1)
        assert result.Fields[0][0] == pytest.approx(0.0, abs=1e-6)
        assert result.Fields[0][1] == pytest.approx(1.0, abs=1e-6)
        assert result.Fields[1][0] == pytest.approx(-1.0, abs=1e-6)
        assert result.Fields[1][1] == pytest.approx(0.0, abs=1e-6)
        assert result.Fields[2][2] == pytest.approx(1.0, abs=1e-6)


def read_3mf_metadata(path):
    """Read all metadata entries of a 3MF with real lib3mf: {key: value}, key is namespace:name or name."""
    import lib3mf_utils

    model = lib3mf_utils.get_wrapper().CreateModel()
    model.QueryReader("3mf").ReadFromFile(str(path))
    group = model.GetMetaDataGroup()
    return {group.GetMetaData(i).GetKey(): group.GetMetaData(i).GetValue() for i in range(group.GetMetaDataCount())}


class TestMetadataWrittenTo3MF:
    """Metadata is really written to the 3MF with lib3mf 2.x AddMetaData (#51)."""

    @pytest.fixture(autouse=True)
    def _restore_locale(self):
        # The lib3mf writer sets LC_CTYPE to "C"; later tests then decode subprocess output as ASCII
        saved = locale.setlocale(locale.LC_CTYPE)
        yield
        locale.setlocale(locale.LC_CTYPE, saved)

    def test_metadata_round_trip(self, tmp_path):
        import lib3mf_utils

        stl = tmp_path / "b.stl"
        create_minimal_binary_stl(stl, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])
        output = tmp_path / "out.3mf"
        metadata = {"Title": "Plate", "GitCommit": "abc1234", "Material": "PETG", "Skipped": None}
        ok, _ = lib3mf_utils.create_3mf_from_stls([("b", str(stl))], str(output), metadata=metadata)
        assert ok is True
        ns = lib3mf_utils.METADATA_NAMESPACE
        assert read_3mf_metadata(output) == {"Title": "Plate", f"{ns}:GitCommit": "abc1234", f"{ns}:Material": "PETG"}

    def test_rejected_key_fails_and_names_key(self, tmp_path):
        import lib3mf_utils

        model = lib3mf_utils.get_wrapper().CreateModel()
        with pytest.raises(ValueError, match="key ''"):
            lib3mf_utils.add_metadata_to_model(model, {"": "empty name"})

    def test_create_3mf_fails_on_rejected_key(self, tmp_path):
        import lib3mf_utils

        stl = tmp_path / "b.stl"
        create_minimal_binary_stl(stl, [[(0, 0, 0), (1, 0, 0), (0, 1, 0)]])
        ok, _ = lib3mf_utils.create_3mf_from_stls([("b", str(stl))], str(tmp_path / "o.3mf"), metadata={"": "x"})
        assert ok is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


class TestTemplateSlicerSettings:
    """The output 3MF keeps the slicer settings parts of the template (#99). Uses the real lib3mf."""

    REPO = Path(__file__).parent.parent
    TRIANGLE = [[(0, 0, 0), (10, 0, 0), (0, 10, 0)]]

    @pytest.fixture(autouse=True)
    def _restore_locale(self):
        # The lib3mf writer sets LC_CTYPE to "C" (see TestMetadataWrittenTo3MF)
        saved = locale.setlocale(locale.LC_CTYPE)
        yield
        locale.setlocale(locale.LC_CTYPE, saved)

    def _export(self, tmp_path, template, metadata=None):
        import zipfile

        import lib3mf_utils

        stl = tmp_path / "part.stl"
        create_minimal_binary_stl(stl, self.TRIANGLE)
        out = tmp_path / "out.3mf"
        success, _ = lib3mf_utils.create_3mf_from_stls([("Part", str(stl))], str(out), template, metadata)
        assert success is True
        return zipfile.ZipFile(out)

    @pytest.mark.parametrize(
        "template",
        ["templates/template_print_settings.3mf", "templates/default.3mf", "examples/default.3mf"],
    )
    def test_copies_prusa_config_from_template(self, tmp_path, template):
        import zipfile

        template_path = self.REPO / template
        with self._export(tmp_path, str(template_path)) as out, zipfile.ZipFile(template_path) as tpl:
            assert out.read("Metadata/Slic3r_PE.config") == tpl.read("Metadata/Slic3r_PE.config")
            names = out.namelist()
            # Parts that refer to the template's own objects stay out.
            assert "Metadata/Slic3r_PE_model.config" not in names
            assert "Metadata/thumbnail.png" not in names
            assert "3D/3dmodel.model" in names

    def test_template_metadata_entries_are_not_copied(self, tmp_path, caplog):
        """The output has the config metadata only, also if lib3mf can read the template (#92)."""
        with self._export(tmp_path, None, {"Title": "Template", "Designer": "Template designer"}):
            template = (tmp_path / "out.3mf").rename(tmp_path / "template.3mf")
        with self._export(tmp_path, str(template), {"Title": "Config title", "GitCommit": "abc1234"}) as out:
            model = out.read("3D/3dmodel.model").decode()
        assert "Config title" in model
        assert "abc1234" in model
        assert "Template designer" not in model

        caplog.clear()
        self._export(tmp_path, str(self.REPO / "templates/default.3mf")).close()
        assert not [r for r in caplog.records if r.levelname == "ERROR"]

    def test_copies_orca_project_settings(self, tmp_path):
        import zipfile

        template = tmp_path / "orca.3mf"
        with zipfile.ZipFile(template, "w") as zf:
            zf.writestr("Metadata/project_settings.config", '{"layer_height": "0.12"}')
            zf.writestr("Metadata/model_settings.config", "<config/>")
        with self._export(tmp_path, str(template)) as out:
            assert out.read("Metadata/project_settings.config") == b'{"layer_height": "0.12"}'
            assert "Metadata/model_settings.config" not in out.namelist()

    def test_template_without_settings_part(self, tmp_path):
        import zipfile

        template = tmp_path / "plain.3mf"
        with zipfile.ZipFile(template, "w") as zf:
            zf.writestr("3D/3dmodel.model", "<model/>")
        with self._export(tmp_path, str(template)) as out:
            assert not [n for n in out.namelist() if n.startswith("Metadata/")]

    def test_without_template_writes_valid_3mf(self, tmp_path):
        import lib3mf_utils

        with self._export(tmp_path, None) as out:
            assert "3D/3dmodel.model" in out.namelist()
        assert lib3mf_utils.validate_3mf_file(str(tmp_path / "out.3mf"))["is_valid"] is True

    def test_unreadable_template_does_not_fail_export(self, tmp_path):
        template = tmp_path / "broken.3mf"
        template.write_text("not a zip file")
        with self._export(tmp_path, str(template)) as out:
            assert "3D/3dmodel.model" in out.namelist()


class TestSupportMarks:
    """Marked triangles reach the 3MF as painted supports for PrusaSlicer and OrcaSlicer. Uses the real lib3mf."""

    TETRAHEDRON = [
        [(0, 0, 0), (0, 10, 0), (10, 0, 0)],
        [(0, 0, 0), (10, 0, 0), (0, 0, 10)],
        [(0, 0, 0), (0, 0, 10), (0, 10, 0)],
        [(10, 0, 0), (0, 10, 0), (0, 0, 10)],
    ]

    @pytest.fixture(autouse=True)
    def _restore_locale(self):
        # The lib3mf writer sets LC_CTYPE to "C" (see TestMetadataWrittenTo3MF)
        saved = locale.setlocale(locale.LC_CTYPE)
        yield
        locale.setlocale(locale.LC_CTYPE, saved)

    def _export(self, tmp_path, support_triangles, template=None):
        import lib3mf_utils

        stl = tmp_path / "part.stl"
        create_minimal_binary_stl(stl, self.TETRAHEDRON)
        config = {
            "output_path": str(tmp_path / "out.3mf"),
            "stl_files": [
                {"label": label, "path": str(stl), "support_triangles": marked}
                for label, marked in zip(("Plain", 'Marked & "quoted"', "Last"), support_triangles, strict=True)
            ],
            "template_path": template,
        }
        (tmp_path / "config.json").write_text(json.dumps(config))
        success, _ = lib3mf_utils.create_from_json_config(str(tmp_path / "config.json"))
        assert success is True
        return tmp_path / "out.3mf"

    @staticmethod
    def _painted(output):
        """Return {object id: [painted triangle indices]} and the object names."""
        import xml.etree.ElementTree as ET
        import zipfile

        core = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
        prusa = "{http://schemas.slic3r.org/3mf/2017/06}custom_supports"
        with zipfile.ZipFile(output) as zf:
            root = ET.fromstring(zf.read("3D/3dmodel.model"))
        painted, names = {}, {}
        for obj in root.iter(f"{core}object"):
            triangles = list(obj.iter(f"{core}triangle"))
            painted[obj.get("id")] = [i for i, t in enumerate(triangles) if t.get(prusa) == "4"]
            assert painted[obj.get("id")] == [i for i, t in enumerate(triangles) if t.get("paint_supports") == "4"]
            names[obj.get("id")] = obj.get("name")
        return painted, names

    def test_paints_only_the_marked_triangles_of_the_marked_object(self, tmp_path):
        painted, names = self._painted(self._export(tmp_path, [[], [0, 2], [3]]))
        assert {names[key]: value for key, value in painted.items()} == {
            "Plain": [],
            'Marked & "quoted"': [0, 2],
            "Last": [3],
        }

    def test_turns_supports_on_only_for_the_marked_object(self, tmp_path):
        import xml.etree.ElementTree as ET
        import zipfile

        output = self._export(tmp_path, [[], [0, 2], []])
        _, names = self._painted(output)
        marked_id = next(key for key, name in names.items() if name.startswith("Marked"))
        with zipfile.ZipFile(output) as zf:
            prusa = ET.fromstring(zf.read("Metadata/Slic3r_PE_model.config"))
            orca = ET.fromstring(zf.read("Metadata/model_settings.config"))
            assert b'Extension="config"' in zf.read("[Content_Types].xml")
            assert len(zf.namelist()) == len(set(zf.namelist()))

        assert [obj.get("id") for obj in prusa.iter("object")] == [marked_id]
        values = {m.get("key"): m.get("value") for m in prusa.iter("metadata") if m.get("type") == "object"}
        assert values == {"name": 'Marked & "quoted"', "support_material": "1", "support_material_auto": "0"}
        volume = prusa.find("object/volume")
        assert (volume.get("firstid"), volume.get("lastid")) == ("0", "3")

        assert [obj.get("id") for obj in orca.iter("object")] == [marked_id]
        values = {m.get("key"): m.get("value") for m in orca.findall("object/metadata")}
        assert values == {"name": 'Marked & "quoted"', "enable_support": "1", "support_type": "normal(manual)"}
        assert orca.find("object/part").get("subtype") == "normal_part"

    def test_without_marks_the_3mf_has_no_slicer_parts(self, tmp_path):
        import zipfile

        output = self._export(tmp_path, [[], [], []])
        with zipfile.ZipFile(output) as zf:
            assert not [name for name in zf.namelist() if name.startswith("Metadata/")]
            assert b"slic3rpe" not in zf.read("3D/3dmodel.model")

    def test_keeps_the_template_settings_and_stays_readable(self, tmp_path):
        import zipfile

        import lib3mf

        template = str(Path(__file__).parent.parent / "templates/template_print_settings.3mf")
        output = self._export(tmp_path, [[], [0], []], template)
        with zipfile.ZipFile(output) as zf, zipfile.ZipFile(template) as tpl:
            assert zf.read("Metadata/Slic3r_PE.config") == tpl.read("Metadata/Slic3r_PE.config")
        model = lib3mf.get_wrapper().CreateModel()
        model.QueryReader("3mf").ReadFromFile(str(output))
        assert model.GetMeshObjects().Count() == 3

    def test_mark_outside_the_mesh_fails_the_export(self, tmp_path):
        import lib3mf_utils

        stl = tmp_path / "part.stl"
        create_minimal_binary_stl(stl, self.TETRAHEDRON)
        success, _ = lib3mf_utils.create_3mf_from_stls(
            [("Part", str(stl))], str(tmp_path / "out.3mf"), support_triangles=[[99]]
        )
        assert success is False
