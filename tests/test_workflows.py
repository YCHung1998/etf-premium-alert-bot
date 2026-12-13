"""Guards for .github/workflows: CI must install reproducibly and never post to Discord."""
from pathlib import Path

import yaml

WF_DIR = Path(__file__).parent.parent / ".github" / "workflows"


def _workflows():
    for path in sorted(WF_DIR.glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        triggers = data.get("on", data.get(True))  # YAML 1.1 parses bare `on` as True
        yield path.name, data, path.read_text(encoding="utf-8"), triggers


def _steps(data):
    for job in data.get("jobs", {}).values():
        yield from job.get("steps", [])


def test_no_github_schedule_local_launchd_owns_timing():
    for name, _, _, triggers in _workflows():
        assert "schedule" not in (triggers or {}), f"{name} still has a cron schedule"


def test_ci_never_touches_discord_webhook():
    for name, _, text, _ in _workflows():
        assert "DISCORD_WEBHOOK_URL" not in text, f"{name} can post to Discord"


def test_installs_use_locked_uv_not_pip():
    for name, data, _, _ in _workflows():
        for step in _steps(data):
            run = step.get("run", "")
            assert "pip install" not in run, f"{name}: {step.get('name')} uses pip"


def test_ci_runs_pytest_on_pull_requests():
    found = False
    for name, data, _, triggers in _workflows():
        runs = " ".join(s.get("run", "") for s in _steps(data))
        if "pytest" in runs and "pull_request" in (triggers or {}):
            assert "uv sync --frozen" in runs
            found = True
    assert found, "no workflow runs pytest on pull_request"


def test_ci_runs_full_cycle_demo():
    runs = " ".join(s.get("run", "") for _, data, _, _ in _workflows() for s in _steps(data))
    assert "scripts/e2e_demo.py" in runs and "GITHUB_STEP_SUMMARY" in runs
