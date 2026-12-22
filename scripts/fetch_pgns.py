#!/usr/bin/env python3
"""Download a player's Chess.com games into data/pgn/YYYY-MM.pgn.

Usage: python scripts/fetch_pgns.py WizardinOzz [--years 5]
"""
import argparse
import datetime as dt
import pathlib
import time

import requests

HEADERS = {"User-Agent": "pgn-fetcher"}


def get_json(url):
    for attempt in range(5):
        r = requests.get(url, headers=HEADERS, timeout=60)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 ** (attempt + 1))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    raise RuntimeError(f"giving up on {url}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("username")
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--out", default="data/pgn")
    args = ap.parse_args()

    today = dt.datetime.now(dt.timezone.utc)
    try:
        start = today.replace(year=today.year - args.years)
    except ValueError:  # 29 February
        start = today.replace(year=today.year - args.years, day=28)

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = f"https://api.chess.com/pub/player/{args.username.lower()}"
    total = 0
    for url in get_json(f"{base}/games/archives")["archives"]:
        year, month = url.split("/")[-2:]
        if (int(year), int(month)) < (start.year, start.month):
            continue
        games = [g for g in get_json(url)["games"]
                 if g.get("pgn") and g["end_time"] >= start.timestamp()]
        if games:
            text = "\n\n".join(g["pgn"].strip() for g in games) + "\n"
            (out / f"{year}-{month}.pgn").write_text(text, encoding="utf-8")
        total += len(games)
        print(f"{year}-{month}: {len(games)} games", flush=True)
    print(f"Total: {total} games since {start:%Y-%m-%d}")


if __name__ == "__main__":
    main()
