#!/usr/bin/env python3
"""
Offline test script to verify TWSE data parsing and IO.
Us local fixture instead of live API.
Rich tables for beautiful output.
"""
import json
import sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from etf_alert.parser import parse_records, validate_record
from etf_alert.event_engine import detect_direction, should_alert
from etf_alert.notifier import build_message
from etf_alert.state_manager import load_state, get_direction_state, mark_notified

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.rule import Rule
from rich.syntax import Syntax
import json

console = Console()

FIXTURE_PATH = Path(__file__).parent.parent / "tests" / "fixtures" / "twse_sample.json"


def load_fixture():
    with open(FIXTURE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_parse_records():
    console.print(Rule("[bold cyan]TEST: parse_records[/bold cyan]"))
    payload = load_fixture()
    records = parse_records(payload)

    table = Table(title="Parsed ETF Records", show_header=True, header_style="bold magenta")
    table.add_column("Code", style="cyan", no_wrap=True)
    table.add_column("Name", style="green")
    table.add_column("Market Price", justify="right", style="yellow")
    table.add_column("NAV", justify="right", style="yellow")
    table.add_column("Official Rate %", justify="right", style="blue")
    table.add_column("Calculated Rate %", justify="right", style="blue")
    table.add_column("Timestamp", style="dim")

    for r in records:
        table.add_row(
            r['code'],
            r['name'],
            f"{r['market_price']:.4f}",
            f"{r['nav']:.4f}",
            f"{r['premium_rate']:.2f}",
            f"{r['calculated_rate']:.2f}",
            str(r['timestamp'])
        )

    console.print(table)
    console.print()
    return records


def test_validate_record(records):
    console.print(Rule("[bold cyan]TEST: validate_record[/bold cyan]"))
    now = datetime.now(ZoneInfo("Asia/Taipei"))
    now = now.replace(hour=10, minute=1, second=0)

    table = Table(title="Validation Results", show_header=True, header_style="bold magenta")
    table.add_column("Code", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Reason", style="dim")

    valid_records = []
    for r in records:
        ok, reason = validate_record(r, now, max_age_minutes=10, tolerance=0.05)
        if ok:
            table.add_row(r['code'], "[green]✅ PASS[/green]", reason)
            valid_records.append(r)
        else:
            table.add_row(r['code'], "[red]❌ FAIL[/red]", reason)

    console.print(table)
    console.print()
    return valid_records


def test_event_engine(records):
    console.print(Rule("[bold cyan]TEST: detect_direction & should_alert[/bold cyan]"))

    premium_threshold = 5.0
    discount_threshold = -5.0
    realert_step = 1.0
    state = {"data": {}, "date": "2026-11-24"}

    table = Table(title="Event Engine Results", show_header=True, header_style="bold magenta")
    table.add_column("Code", style="cyan")
    table.add_column("Rate %", justify="right", style="yellow")
    table.add_column("Direction", justify="center", style="blue")
    table.add_column("Alert", justify="center")
    table.add_column("Threshold", justify="right", style="green")

    for r in records:
        rate = r["premium_rate"]
        direction = detect_direction(rate, premium_threshold, discount_threshold)

        if direction:
            direction_state = get_direction_state(state, r["code"], direction)
            should_send, threshold = should_alert(
                rate, direction, direction_state,
                premium_threshold, discount_threshold, realert_step
            )
            alert_status = "[green]🔔 ALERT[/green]" if should_send else "[yellow]🔕 no alert[/yellow]"
            table.add_row(
                r['code'],
                f"{rate:.2f}",
                direction.upper(),
                alert_status,
                f"{threshold:.2f}"
            )
        else:
            table.add_row(
                r['code'],
                f"{rate:.2f}",
                "[dim]neutral[/dim]",
                "[dim]—[/dim]",
                "[dim]—[/dim]"
            )

    console.print(table)
    console.print()


def test_build_message(records):
    console.print(Rule("[bold cyan]TEST: build_message (Discord Embed Format)[/bold cyan]"))

    premium_threshold = 5.0
    discount_threshold = -5.0
    realert_step = 1.0
    state = {"data": {}, "date": "2026-11-24"}

    # Test both test mode and production mode
    for is_test, mode_label in [(True, "[測試用]"), (False, "[正式]")]:
        console.print(f"\n[bold]--- {mode_label} Mode ---[/bold]")
        for r in records:
            rate = r["premium_rate"]
            direction = detect_direction(rate, premium_threshold, discount_threshold)

            if direction:
                direction_state = get_direction_state(state, r["code"], direction)
                should_send, threshold = should_alert(
                    rate, direction, direction_state,
                    premium_threshold, discount_threshold, realert_step
                )

                if should_send:
                    msg = build_message(r, direction, threshold, is_test=is_test)
                    # Pretty print the Discord embed JSON
                    embed_json = json.dumps(msg, indent=2, ensure_ascii=False)
                    syntax = Syntax(embed_json, "json", theme="monokai", line_numbers=False)
                    console.print(Panel(
                        syntax,
                        title=f"[bold]{r['code']} Discord Embed ({mode_label})[/bold]",
                        border_style="green" if direction == "premium" else "red",
                        expand=False
                    ))


def main():
    console.print(Panel.fit(
        "[bold]ETF Premium Alert - Offline IO Test[/bold]\n"
        f"📁 Fixture: [cyan]{FIXTURE_PATH}[/cyan]",
        border_style="blue"
    ))
    console.print()

    # Test pipeline
    records = test_parse_records()
    valid_records = test_validate_record(records)
    test_event_engine(valid_records)
    test_build_message(valid_records)

    # Summary
    console.print(Rule("[bold green]SUMMARY[/bold green]"))
    summary_table = Table(show_header=False, box=None)
    summary_table.add_column("Metric", style="bold")
    summary_table.add_column("Value", style="cyan")
    summary_table.add_row("Total records", str(len(records)))
    summary_table.add_row("Valid records", str(len(valid_records)))
    summary_table.add_row("Alerts triggered", str(sum(1 for r in valid_records if detect_direction(r["premium_rate"], 5.0, -5.0))))
    console.print(summary_table)
    console.print()
    console.print("[bold green]✅ Offline IO test completed successfully![/bold green]")


if __name__ == "__main__":
    main()