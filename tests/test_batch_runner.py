#!/usr/bin/env python3
"""Unit tests for tools/batch_runner.py (multi-config export queue)."""

import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import batch_runner  # noqa: E402
import export as export_cli  # noqa: E402


def _write_batch(tmp_path, text):
    batch_file = tmp_path / "batch.yml"
    batch_file.write_text(text, encoding="utf-8")
    return batch_file


def _fake_run(fail_configs=(), delay=0.0, record=None):
    """Return a subprocess.run replacement: exit 1 for configs whose name is in fail_configs."""

    def run(cmd, **kwargs):
        if record is not None:
            record.append((cmd, kwargs))
        time.sleep(delay)
        config = Path(cmd[2]).name

        class Result:
            returncode = 1 if config in fail_configs else 0

        return Result()

    return run


class TestLoadBatch:
    def test_resolves_config_and_output_root_relative_to_batch_file(self, tmp_path):
        batch_file = _write_batch(
            tmp_path,
            "jobs:\n  - config: a/config.yml\n    output_root: out/a\n  - config: /abs/b.yml\n",
        )

        jobs = batch_runner.load_batch(batch_file)

        assert jobs == [
            {"config": tmp_path / "a" / "config.yml", "output_root": tmp_path / "out" / "a"},
            {"config": Path("/abs/b.yml"), "output_root": None},
        ]

    @pytest.mark.parametrize(
        "text",
        ["", "jobs: []\n", "jobs: notalist\n", "jobs:\n  - output_root: x\n", "jobs:\n  - just_a_string\n"],
    )
    def test_rejects_malformed_batch(self, tmp_path, text):
        with pytest.raises(ValueError):
            batch_runner.load_batch(_write_batch(tmp_path, text))


class TestRunJob:
    def test_runs_export_py_per_job_in_project_root(self, tmp_path):
        project = tmp_path / "proj"
        (project / ".freecad_tools").mkdir(parents=True)
        config = project / ".freecad_tools" / "config.yml"
        calls = []
        job = {"config": config, "output_root": tmp_path / "out"}

        with patch("batch_runner.subprocess.run", side_effect=_fake_run(record=calls)):
            result = batch_runner.run_job(job)

        cmd, kwargs = calls[0]
        assert cmd[0] == sys.executable
        assert Path(cmd[1]).name == "export.py"
        assert cmd[2:] == [str(config), "--output-root", str(tmp_path / "out")]
        assert kwargs["cwd"] == project
        assert "FREECAD_TOOLS_PROJECT_ROOT" not in kwargs["env"]
        assert result["status"] == "success"
        assert result["duration"] >= 0

    def test_legacy_config_uses_its_directory_as_project_root(self, tmp_path):
        calls = []
        with patch("batch_runner.subprocess.run", side_effect=_fake_run(record=calls)):
            batch_runner.run_job({"config": tmp_path / "export_config.yml", "output_root": None})

        cmd, kwargs = calls[0]
        assert cmd[2:] == [str(tmp_path / "export_config.yml")]
        assert kwargs["cwd"] == tmp_path

    def test_nonzero_exit_is_failed(self, tmp_path):
        with patch("batch_runner.subprocess.run", side_effect=_fake_run(fail_configs={"bad.yml"})):
            result = batch_runner.run_job({"config": tmp_path / "bad.yml", "output_root": None})

        assert result["status"] == "failed"
        assert result["returncode"] == 1


class TestRunBatch:
    BATCH = "jobs:\n  - config: one.yml\n  - config: bad.yml\n  - config: three.yml\n"

    def test_stops_after_first_failure_by_default(self, tmp_path, caplog):
        caplog.set_level("INFO")
        calls = []
        with patch("batch_runner.subprocess.run", side_effect=_fake_run({"bad.yml"}, record=calls)):
            exit_code = batch_runner.run_batch(_write_batch(tmp_path, self.BATCH))

        assert exit_code == 1
        assert [Path(c[0][2]).name for c in calls] == ["one.yml", "bad.yml"]
        assert "skipped" in caplog.text

    def test_continue_on_error_runs_all_and_summarizes(self, tmp_path, caplog):
        caplog.set_level("INFO")
        calls = []
        with patch("batch_runner.subprocess.run", side_effect=_fake_run({"bad.yml"}, record=calls)):
            exit_code = batch_runner.run_batch(_write_batch(tmp_path, self.BATCH), continue_on_error=True)

        assert exit_code == 1
        assert len(calls) == 3
        summary = caplog.text[caplog.text.index("Batch summary") :]
        assert "1 failed" in summary and "2 succeeded" in summary
        for name, status in (("one.yml", "success"), ("bad.yml", "failed"), ("three.yml", "success")):
            assert any(name in line and status in line for line in summary.splitlines())

    def test_all_success_exits_zero(self, tmp_path):
        with patch("batch_runner.subprocess.run", side_effect=_fake_run()):
            assert batch_runner.run_batch(_write_batch(tmp_path, self.BATCH)) == 0

    def test_status_transitions_are_logged(self, tmp_path, caplog):
        caplog.set_level("INFO")
        with patch("batch_runner.subprocess.run", side_effect=_fake_run()):
            batch_runner.run_batch(_write_batch(tmp_path, "jobs:\n  - config: one.yml\n"))

        text = caplog.text
        assert text.index("pending") < text.index("running") < text.index("success")

    def test_parallel_jobs_are_bounded(self, tmp_path):
        lock = threading.Lock()
        state = {"now": 0, "peak": 0}
        batch = "jobs:\n" + "".join(f"  - config: c{i}.yml\n" for i in range(6))

        def run(cmd, **kwargs):
            with lock:
                state["now"] += 1
                state["peak"] = max(state["peak"], state["now"])
            time.sleep(0.05)
            with lock:
                state["now"] -= 1

            class Result:
                returncode = 0

            return Result()

        with patch("batch_runner.subprocess.run", side_effect=run):
            assert batch_runner.run_batch(_write_batch(tmp_path, batch), jobs=2) == 0

        assert state["peak"] == 2

    def test_invalid_batch_file_exits_nonzero(self, tmp_path):
        assert batch_runner.run_batch(_write_batch(tmp_path, "jobs: []\n")) == 1


class TestExportCliBatch:
    def test_batch_flags_dispatch_to_batch_runner(self, tmp_path):
        batch_file = _write_batch(tmp_path, "jobs:\n  - config: one.yml\n")
        argv = ["export.py", "--batch", str(batch_file), "--jobs", "3", "--continue-on-error"]
        with (
            patch.object(sys, "argv", argv),
            patch.object(export_cli.batch_runner, "run_batch", return_value=0) as mock_batch,
            patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            export_cli.main()

        mock_exit.assert_called_once_with(0)
        mock_batch.assert_called_once_with(batch_file, jobs=3, continue_on_error=True, extra_args=[])


class TestReviewFixes:
    """Regression tests for the PR #68 review findings."""

    def test_missing_project_folder_is_a_failed_job_not_a_crash(self, tmp_path, caplog):
        caplog.set_level("INFO")
        batch = _write_batch(tmp_path, "jobs:\n  - config: nosuchdir/config.yml\n  - config: other/config.yml\n")

        exit_code = batch_runner.run_batch(batch)  # no mock: the folder check happens before FreeCAD

        assert exit_code == 1
        summary = caplog.text[caplog.text.index("Batch summary") :]
        assert "0 succeeded, 1 failed, 1 skipped" in summary
        assert "nosuchdir" in caplog.text

    def test_extra_args_are_passed_to_every_job(self, tmp_path):
        calls = []
        batch = _write_batch(tmp_path, "jobs:\n  - config: one.yml\n    output_root: out\n  - config: two.yml\n")
        with patch("batch_runner.subprocess.run", side_effect=_fake_run(record=calls)):
            batch_runner.run_batch(batch, extra_args=["--dry-run", "-v"])

        assert calls[0][0][2:] == [str(tmp_path / "one.yml"), "--output-root", str(tmp_path / "out"), "--dry-run", "-v"]
        assert calls[1][0][2:] == [str(tmp_path / "two.yml"), "--dry-run", "-v"]

    def test_keyboard_interrupt_stops_queue_and_prints_summary(self, tmp_path, caplog):
        caplog.set_level("INFO")
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd)
            if Path(cmd[2]).name == "two.yml":
                raise KeyboardInterrupt

            class Result:
                returncode = 0

            return Result()

        batch = _write_batch(tmp_path, "jobs:\n  - config: one.yml\n  - config: two.yml\n  - config: three.yml\n")
        with patch("batch_runner.subprocess.run", side_effect=run):
            exit_code = batch_runner.run_batch(batch, continue_on_error=True)

        assert exit_code == 130
        assert [Path(c[2]).name for c in calls] == ["one.yml", "two.yml"]
        summary = caplog.text[caplog.text.index("Batch summary") :]
        assert "1 succeeded, 1 failed, 1 skipped" in summary

    def test_tilde_is_expanded(self, tmp_path):
        batch = _write_batch(tmp_path, "jobs:\n  - config: ~/x.yml\n    output_root: ~/out\n")

        jobs = batch_runner.load_batch(batch)

        assert jobs[0]["config"] == Path.home() / "x.yml"
        assert jobs[0]["output_root"] == Path.home() / "out"

    def test_batch_module_comes_from_same_folder_as_export(self):
        assert Path(export_cli.batch_runner.__file__).parent == Path(export_cli.__file__).parent


class TestExportCliBatchFlags:
    @pytest.mark.parametrize(
        "argv",
        [
            ["--batch", "b.yml", "config.yml"],
            ["--batch", "b.yml", "--config", "c.yml"],
            ["--batch", "b.yml", "--name", "x"],
            ["--batch", "b.yml", "--list-exports"],
            ["--batch", "b.yml", "--output-root", "out"],
            ["--batch", "b.yml", "--gui-only"],
            ["--batch", "b.yml", "--screenshots-only"],
            ["--batch", "b.yml", "--jobs", "0"],
            ["--jobs", "2"],
            ["--continue-on-error"],
        ],
    )
    def test_invalid_combinations_are_errors(self, argv):
        with (
            patch.object(sys, "argv", ["export.py", *argv]),
            patch("sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            export_cli.parse_args()

        mock_exit.assert_called_once_with(2)

    def test_dry_run_flags_are_passed_through(self, tmp_path):
        argv = ["export.py", "--batch", "b.yml", "--dry-run", "--slicer-dry-run", "-v"]
        with (
            patch.object(sys, "argv", argv),
            patch.object(export_cli.batch_runner, "run_batch", return_value=0) as mock_batch,
            patch("export.sys.exit", side_effect=SystemExit),
            pytest.raises(SystemExit),
        ):
            export_cli.main()

        mock_batch.assert_called_once_with(
            Path("b.yml"), jobs=1, continue_on_error=False, extra_args=["--dry-run", "--slicer-dry-run", "-v"]
        )
