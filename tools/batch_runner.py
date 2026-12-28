"""
batch_runner.py - Run several export configs as one queue (export.py --batch).

Each job runs tools/export.py in its own subprocess, so jobs stay isolated exactly like
separate manual runs. Batch file format:

    jobs:
      - config: project_a/.freecad_tools/config.yml
        output_root: generated/a        # optional
      - config: project_b/export_config.yml

Relative paths resolve against the batch file's directory.
"""

import logging
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

EXPORT_SCRIPT = Path(__file__).parent / "export.py"


def load_batch(batch_file):
    """Parse a batch YAML file into a list of {config, output_root} jobs. Raises ValueError."""
    batch_file = Path(batch_file)
    with open(batch_file, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    raw_jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(raw_jobs, list) or not raw_jobs:
        raise ValueError(f"{batch_file}: expected a non-empty 'jobs' list")

    base = batch_file.resolve().parent
    jobs = []
    for index, raw in enumerate(raw_jobs, 1):
        if not isinstance(raw, dict) or not raw.get("config"):
            raise ValueError(f"{batch_file}: job {index} needs a 'config' path")
        output_root = raw.get("output_root")
        jobs.append(
            {
                "config": base / Path(raw["config"]).expanduser(),
                "output_root": base / Path(output_root).expanduser() if output_root else None,
            }
        )
    return jobs


def _project_root(config):
    """Project root for a config, matching fc_export: parent of .freecad_tools/, else the config's directory."""
    return config.parent.parent if config.parent.name == ".freecad_tools" else config.parent


def run_job(job, extra_args=()):
    """Run one export job via export.py; return {status, returncode, duration}."""
    cmd = [sys.executable, str(EXPORT_SCRIPT), str(job["config"])]
    if job["output_root"]:
        cmd.extend(["--output-root", str(job["output_root"])])
    cmd.extend(extra_args)
    env = os.environ.copy()
    # Each job derives its project root from its own config location (via cwd).
    env.pop("FREECAD_TOOLS_PROJECT_ROOT", None)

    start = time.monotonic()
    try:
        returncode = subprocess.run(cmd, cwd=_project_root(job["config"]), env=env, check=False).returncode
    except OSError as e:  # e.g. the project folder does not exist
        logger.error(f"Cannot start job for {job['config']}: {e}")
        returncode = None
    return {
        "status": "success" if returncode == 0 else "failed",
        "returncode": returncode,
        "duration": time.monotonic() - start,
    }


def run_batch(batch_file, jobs=1, continue_on_error=False, extra_args=()):
    """Run all jobs in batch_file with at most `jobs` in parallel.

    extra_args are appended to every job's export.py command. Returns a process exit code
    (130 after Ctrl-C).
    """
    try:
        queue = load_batch(batch_file)
    except (OSError, ValueError, yaml.YAMLError) as e:
        logger.error(f"Invalid batch file: {e}")
        return 1

    total = len(queue)
    for number, job in enumerate(queue, 1):
        job.update(number=number, status="pending", returncode=None, duration=0.0)
        logger.info(f"[{number}/{total}] pending  {job['config']}")

    stop = threading.Event()

    def work(job):
        if stop.is_set():
            job["status"] = "skipped"
            logger.info(f"[{job['number']}/{total}] skipped  {job['config']}")
            return
        job["status"] = "running"
        logger.info(f"[{job['number']}/{total}] running  {job['config']}")
        try:
            job.update(run_job(job, extra_args))
        except KeyboardInterrupt:
            stop.set()
            raise
        log = logger.info if job["status"] == "success" else logger.error
        log(f"[{job['number']}/{total}] {job['status']}  {job['config']} ({job['duration']:.1f}s)")
        if job["status"] == "failed" and not continue_on_error:
            stop.set()

    interrupted = False
    pool = ThreadPoolExecutor(max_workers=max(1, jobs))
    futures = [pool.submit(work, job) for job in queue]
    try:
        for future in futures:
            future.result()
    except KeyboardInterrupt:
        interrupted = True
        stop.set()
        logger.error("Interrupted: no new jobs start; waiting for running jobs to end")
    pool.shutdown(wait=True, cancel_futures=True)
    for job in queue:
        if job["status"] in ("pending", "running"):
            job["status"] = "skipped" if job["status"] == "pending" else "failed"

    counts = {s: sum(1 for j in queue if j["status"] == s) for s in ("success", "failed", "skipped")}
    logger.info(f"Batch summary: {counts['success']} succeeded, {counts['failed']} failed, {counts['skipped']} skipped")
    for job in queue:
        logger.info(f"  {job['status']:<8} {job['duration']:7.1f}s  {job['config']}")
    if interrupted:
        return 130
    return 1 if counts["failed"] else 0
