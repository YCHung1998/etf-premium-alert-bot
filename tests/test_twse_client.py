import json
from pathlib import Path

from etf_alert import twse_client
from etf_alert.twse_client import fetch_all_etfs


def normalize_payload(payload):
    from etf_alert.twse_client import normalize_payload as impl
    return impl(payload)

LIVE = Path(__file__).parent / "fixtures" / "twse_live_20261211.json"


def _live_payload():
    return json.loads(LIVE.read_text(encoding="utf-8"))


def test_new_format_reads_every_issuer_group():
    # Live all_etf.txt has 25 issuer groups under "a1" (366 ETFs on 2026-12-11).
    # Reading only a1[0] silently monitors 4 ETFs.
    payload = _live_payload()
    expected = sum(len(g.get("msgArray", [])) for g in payload["a1"])
    assert expected == 366
    assert len(normalize_payload(payload)["msgArray"]) == expected


def test_lowercase_rtcode_and_empty_group_are_accepted():
    payload = {"a1": [
        {"rtcode": "0000", "rtmessage": "OK", "msgArray": [{"a": "0050"}]},
        {},
    ]}
    assert [r["a"] for r in normalize_payload(payload)["msgArray"]] == ["0050"]


def test_error_rtcode_in_any_group_raises():
    payload = {"a1": [
        {"rtCode": "0000", "msgArray": [{"a": "0050"}]},
        {"rtCode": "5000", "rtMessage": "boom", "msgArray": []},
    ]}
    try:
        normalize_payload(payload)
    except ValueError as exc:
        assert "5000" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_fetch_uses_all_groups(monkeypatch):
    class Resp:
        status_code = 200
        headers = {"Content-Type": "application/json"}
        text = LIVE.read_text(encoding="utf-8")

        def raise_for_status(self):
            pass

        def json(self):
            return json.loads(self.text)

    monkeypatch.setattr(twse_client.requests, "get", lambda *a, **k: Resp())
    assert len(fetch_all_etfs("u", "r", retries=1)["msgArray"]) == 366
