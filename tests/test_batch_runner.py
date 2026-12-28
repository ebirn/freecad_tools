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
        mock_batch.assert_called_once_with(batch_file, jobs=3, continue_on_error=True)
