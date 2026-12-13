"""Guards for .github/workflows.

ci.yml      — tests only: GitHub-hosted, never posts to Discord (fork PRs run it).
monitor.yml — the bot: same steps on any runner; the runner is chosen only by the
              repo variable MONITOR_RUNNER (unset → ubuntu-latest, `etf-mac` → the Mac).
"""
from pathlib import Path

import yaml

WF_DIR = Path(__file__).parent.parent / ".github" / "workflows"


def _load(name):
    path = WF_DIR / name
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    return data, text, data.get("on", data.get(True))  # YAML 1.1 parses bare `on` as True


def _workflows():
    for path in sorted(WF_DIR.glob("*.yml")):
        data, text, triggers = _load(path.name)
        yield path.name, data, text, triggers


def _steps(data):
    for job in data.get("jobs", {}).values():
        yield from job.get("steps", [])


# --- every workflow ---------------------------------------------------------

def test_installs_use_locked_uv_not_pip():
    for name, data, _, _ in _workflows():
        for step in _steps(data):
            assert "pip install" not in step.get("run", ""), f"{name}: {step.get('name')} uses pip"


def test_only_monitor_can_post_to_discord():
    for name, _, text, _ in _workflows():
        if name != "monitor.yml":
            assert "DISCORD_WEBHOOK_URL" not in text, f"{name} can post to Discord"


# --- ci.yml -----------------------------------------------------------------

def test_ci_runs_pytest_on_pull_requests():
    data, _, triggers = _load("ci.yml")
    runs = " ".join(s.get("run", "") for s in _steps(data))
    assert "pull_request" in triggers and "pytest" in runs and "uv sync --frozen" in runs


def test_ci_never_runs_on_self_hosted():
    # Fork PRs run ci.yml; it must never be able to land on the Mac runner.
    data, _, triggers = _load("ci.yml")
    assert "schedule" not in triggers
    for job in data["jobs"].values():
        assert job["runs-on"] == "ubuntu-latest"


def test_ci_runs_full_cycle_demo():
    data, _, _ = _load("ci.yml")
    runs = " ".join(s.get("run", "") for s in _steps(data))
    assert "scripts/e2e_demo.py" in runs and "GITHUB_STEP_SUMMARY" in runs


# --- monitor.yml --------------------------------------------------------------

def test_monitor_cannot_be_triggered_by_prs_or_pushes():
    _, _, triggers = _load("monitor.yml")
    assert set(triggers) <= {"workflow_dispatch", "schedule"}, set(triggers)
    assert "workflow_dispatch" in triggers


def test_monitor_runner_switch_is_one_variable():
    data, _, _ = _load("monitor.yml")
    for job in data["jobs"].values():
        assert job["runs-on"] == "${{ vars.MONITOR_RUNNER || 'ubuntu-latest' }}"


def test_monitor_runs_one_at_a_time():
    data, _, _ = _load("monitor.yml")
    assert data["concurrency"]["cancel-in-progress"] is False
    assert data["permissions"] == {"contents": "read"}


def test_monitor_state_round_trips_through_actions_cache():
    data, _, _ = _load("monitor.yml")
    steps = list(_steps(data))
    uses = [s.get("uses", "") for s in steps]
    restore = next(s for s in steps if s.get("uses", "").startswith("actions/cache/restore@"))
    save = next(s for s in steps if s.get("uses", "").startswith("actions/cache/save@"))
    assert uses.index(restore["uses"]) < uses.index(save["uses"])
    assert restore["with"]["path"] == save["with"]["path"]
    state_path = restore["with"]["path"]
    runs = " ".join(s.get("run", "") for s in steps)
    assert "--state-dir" in runs and "STATE_DIR" in runs
    assert "STATE_DIR" in state_path or "etf-state" in state_path
