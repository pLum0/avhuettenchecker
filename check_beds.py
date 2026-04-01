#!/usr/bin/env python3

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from rich.console import Console
from rich.table import Table

API_URL = "https://www.hut-reservation.org/api/v1/reservation/getHutAvailability"
HUTS_FILE = Path(__file__).parent / "huts.json"
CACHE_DIR = Path(__file__).parent / ".cache"
CACHE_TTL = 60

STATUS_STYLES = {
    "AVAILABLE": "bold green",
    "NEARLY FULL": "bold yellow",
    "FULL": "bold red",
    "CLOSED": "dim",
}

COUNTRY_FLAGS = {"AT": "AT", "DE": "DE", "CH": "CH", "IT": "IT"}


def load_huts() -> list[dict]:
    if not HUTS_FILE.exists():
        return []
    with open(HUTS_FILE) as f:
        return json.load(f)


def build_hut_lookup(huts: list[dict]) -> dict[int, dict]:
    by_id = {}
    for h in huts:
        by_id[h["hutId"]] = h
    return by_id


def resolve_hut_ids(specs: list[str], lookup: dict[int, dict]) -> list[int]:
    ids = []
    for spec in specs:
        try:
            ids.append(int(spec))
            continue
        except ValueError:
            pass
        spec_lower = spec.lower()
        matches = [
            h["hutId"]
            for h in lookup.values()
            if spec_lower in h["hutName"].lower()
        ]
        if len(matches) == 1:
            ids.append(matches[0])
        elif len(matches) > 1:
            print(f"'{spec}' matches multiple huts:", file=sys.stderr)
            for hid in matches:
                h = lookup[hid]
                print(f"  [{h['hutId']}] {h['hutName']} ({h['hutCountry']})", file=sys.stderr)
            sys.exit(1)
        else:
            print(f"No hut found matching '{spec}'", file=sys.stderr)
            sys.exit(1)
    return ids


def parse_date(s: str) -> date:
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Cannot parse date: {s}")


HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.hut-reservation.org/",
}


def fetch_availability(hut_id: int) -> dict[str, dict]:
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = CACHE_DIR / f"{hut_id}.json"

    if cache_file.exists():
        age = time.time() - cache_file.stat().st_mtime
        if age < CACHE_TTL:
            with open(cache_file) as f:
                raw = json.load(f)
            return {entry["date"][:10]: entry for entry in raw}

    resp = requests.get(API_URL, params={"hutId": hut_id, "step": "WIZARD"}, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    raw = resp.json()

    with open(cache_file, "w") as f:
        json.dump(raw, f)

    return {entry["date"][:10]: entry for entry in raw}


def build_table(hut_id: int, hut_info: dict | None, dates: list[date], data: dict[str, dict]) -> Table:
    if hut_info:
        country = hut_info.get("hutCountry", "")
        title = f"[{hut_info['hutId']}] {hut_info['hutName']} ({country})"
    else:
        title = f"Hut {hut_id}"

    table = Table(title=title, show_lines=True)
    table.add_column("Date", style="bold")
    table.add_column("Status")
    table.add_column("Free Beds", justify="right")
    table.add_column("Total", justify="right")
    table.add_column("Categories", justify="right")

    for d in dates:
        key = d.isoformat()
        entry = data.get(key)
        if entry is None:
            table.add_row(d.strftime("%a %d.%m.%Y"), "[dim]no data[/dim]", "-", "-", "-")
            continue

        status = entry.get("percentage", "UNKNOWN")
        style = STATUS_STYLES.get(status, "")
        free = entry.get("freeBeds")
        total = entry.get("totalSleepingPlaces", 0)
        cats = entry.get("freeBedsPerCategory", {})

        free_str = str(free) if free is not None else "-"
        cats_str = " | ".join(f"{k}: {v}" for k, v in sorted(cats.items())) if cats else "-"

        table.add_row(
            d.strftime("%a %d.%m.%Y"),
            f"[{style}]{status}[/{style}]",
            free_str,
            str(total),
            cats_str,
        )

    return table


def cmd_list(args):
    huts = load_huts()
    if not huts:
        print("No huts.json found. Place it next to the script.", file=sys.stderr)
        sys.exit(1)

    country_filter = args.country.upper() if args.country else None
    filtered = [h for h in huts if not country_filter or h["hutCountry"] == country_filter]

    if args.search:
        q = args.search.lower()
        filtered = [h for h in filtered if q in h["hutName"].lower()]

    console = Console()
    table = Table(title=f"Huts ({len(filtered)})", show_lines=False)
    table.add_column("ID", justify="right", style="bold")
    table.add_column("Name")
    table.add_column("Country", justify="center")

    for h in sorted(filtered, key=lambda x: (x["hutCountry"], x["hutName"])):
        table.add_row(str(h["hutId"]), h["hutName"], h["hutCountry"])

    console.print(table)


def cmd_check(args):
    huts = load_huts()
    lookup = build_hut_lookup(huts)
    hut_ids = resolve_hut_ids(args.hut, lookup)
    console = Console()

    dates: list[date] = []

    if args.date:
        for d in args.date:
            dates.append(parse_date(d))
    elif args.start_date or args.end_date or args.days:
        start = parse_date(args.start_date) if args.start_date else date.today()
        if args.end_date:
            end = parse_date(args.end_date)
        elif args.days:
            end = start + timedelta(days=args.days - 1)
        else:
            end = start
        current = start
        while current <= end:
            dates.append(current)
            current += timedelta(days=1)
    else:
        dates = [date.today()]

    dates.sort()

    for hut_id in hut_ids:
        hut_info = lookup.get(hut_id)
        try:
            data = fetch_availability(hut_id)
        except requests.RequestException as e:
            console.print(f"[red]Error fetching hut {hut_id}: {e}[/red]")
            continue
        table = build_table(hut_id, hut_info, dates, data)
        console.print()
        console.print(table)


def main():
    parser = argparse.ArgumentParser(
        description="Check free beds at Alpenverein hut reservation API."
    )
    sub = parser.add_subparsers(dest="command")

    p_check = sub.add_parser("check", help="Check hut availability")
    p_check.add_argument(
        "--hut",
        nargs="+",
        required=True,
        help="Hut IDs or name substrings (e.g. 283 'Olperer' 'Berliner Hütte')",
    )
    p_check.add_argument("--date", nargs="+", help="Specific dates (YYYY-MM-DD or DD.MM.YYYY)")
    p_check.add_argument("--from", dest="start_date", help="Start date (inclusive)")
    p_check.add_argument("--to", dest="end_date", help="End date (inclusive)")
    p_check.add_argument("--days", type=int, default=0, help="Number of days to check")

    p_list = sub.add_parser("list", help="List known huts")
    p_list.add_argument("--country", choices=["AT", "DE", "CH", "IT"], help="Filter by country")
    p_list.add_argument("--search", help="Search hut names")

    args = parser.parse_args()

    if args.command == "list":
        cmd_list(args)
    elif args.command == "check":
        cmd_check(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
