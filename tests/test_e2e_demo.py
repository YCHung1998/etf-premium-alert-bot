import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_e2e_demo_full_cycle(tmp_path):
    summary = tmp_path / "summary.md"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "e2e_demo.py"), "--summary", str(summary)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = summary.read_text(encoding="utf-8")
    assert "| 1 | 第一輪" in text and "| 27 |" in text   # 27 alerts posted
    assert "| 2 | 第二輪" in text and "| 0 |" in text    # dedupe: nothing re-sent
    assert "00715L" in text                             # alert rows listed
    assert "✅" in text
