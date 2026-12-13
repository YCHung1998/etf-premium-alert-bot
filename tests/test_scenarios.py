import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_scenarios_report(tmp_path):
    out = tmp_path / "report.html"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "scenarios.py"), "--html", str(out)],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    html = out.read_text(encoding="utf-8")
    for name in ("週末", "盤中無觸發", "資料過期", "觸發", "去重", "擴大再通知", "收盤前日報", "缺 webhook"):
        assert name in html, name
    assert "❌" not in html
    assert "00715L" in html and "每日狀態報告" in html   # alert + heartbeat embeds rendered
