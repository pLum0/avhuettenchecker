# AV Hut Checker

CLI tool to check free beds at Alpenverein hut reservation API ([hut-reservation.org](https://www.hut-reservation.org)).

## Setup

```bash
pip install requests rich
```

## Usage

### List huts

```bash
python3 check_beds.py list
python3 check_beds.py list --country AT
python3 check_beds.py list --search "Olperer"
```

### Check availability

```bash
# By hut ID
python3 check_beds.py check --hut 283 --from 2026-08-01 --days 5

# By name
python3 check_beds.py check --hut "Olperer" --from 2026-08-01 --to 2026-08-10

# Multiple huts, specific dates
python3 check_beds.py check --hut 283 "Berliner Hütte" --date 2026-08-15 2026-08-16
```

### Watch mode

```bash
watch --color "FORCE_COLOR=1 python3 check_beds.py check --hut 283 --from 2026-08-01 --days 5"
```

## Caching

API responses are cached in `.cache/` per hut with a 60-second TTL to avoid hitting rate limits.

## Data

`huts.json` contains 510 huts across AT/DE/CH/IT, sourced from [b3n3w/hut-reservation-checker](https://github.com/b3n3w/hut-reservation-checker).

## License

MIT
