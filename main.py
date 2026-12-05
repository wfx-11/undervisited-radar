#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot ({"snapshot_date", "games": [...]}) from /input/<id>.in
and writes {"ranked": [game ids, most likely first]} to /output/<id>.out.

Model (simple, deterministic, stdlib only):
  * Only games with under 25,000 total visits are eligible.
  * For each eligible game, fit a log-linear trend to its daily visits and
    project its next 30 days: recent level x damped exponential growth.
    - The fitted slope is scaled to 70% (growth decays) and capped at 12%/day.
    - A ragged history (R^2 < 0.5, i.e. a one-day spike) gets no growth and
      a halved base level: spikes fade, steady growers keep growing.
    - If the game's peak was more than 3 days ago, growth is treated as
      over (fading after launch).
    - A small "staying power" bonus from the favorites share.
  * Rank eligible games by projected 30-day total visits.
  * How many to list depends on the week: the share of eligible games that
    are steadily growing, plus the whole platform's 7-day drift, tells
    whether the week is quiet (few breakouts), normal, viral (many) or a
    week where nothing breaks out (empty list). Listing too many on a
    quiet week dilutes the score; listing any on a dead week scores zero.

No randomness, no network, no files outside the snapshot: the same input
always produces the same output bytes. Runs in milliseconds on a snapshot.
"""

import json
import math
import os
import sys

# Tuned constants (fit on the kit's 12 public practice snapshots).
SLOPE_SHRINK = 0.7      # fitted growth decays: credit 70% of the observed slope
SLOPE_CAP = 0.12         # max daily growth credited, per day
R2_FLOOR = 0.5           # below this the history is too ragged to trust
PEAK_AGE_MAX = 3         # growth is over if the peak is older than this
FAV_REF = 0.08           # favorites/visits reference for the quality bonus
FAV_WEIGHT = 0.3         # quality bonus strength
GATE_SLOPE = 0.01        # platform 7-day log-slope below this: dead week
FRAC_NONE = 0.07         # growing-share below this: dead week
FRAC_QUIET = 0.17        # growing-share below this: quiet week -> top 3
FRAC_NORMAL = 0.24       # growing-share below this: normal week -> top 6
MAX_PICKS = 10


def loglin_fit(values):
    """Log-linear fit of log(values) on time; returns (slope, r_squared)."""
    n = len(values)
    ys = [math.log(v) for v in values]
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in range(n))
    if den == 0:
        return 0.0, 0.0
    slope = sum((x - mx) * (y - my) for x, y in enumerate(ys)) / den
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (my + slope * (x - mx))) ** 2 for x, y in enumerate(ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return slope, r2


def game_features(game):
    """Features of one game record, from its 14 daily visit counts."""
    daily = game["daily_visits"]
    age = game["days_since_release"]
    hist = daily[-min(14, age):] if age < 14 else daily
    nz = [v for v in hist if v > 0]
    visits = game["visits"]
    fav = game["favorites"] / visits if visits > 0 else 0.0
    if len(nz) < 2:
        return {
            "slope": 0.0, "r2": 0.0, "peak_age": 99,
            "last3": float(nz[-1]) if nz else 0.0,
            "fav": fav, "visits": visits,
        }
    slope, r2 = loglin_fit(nz)
    peak_age = len(nz) - 1 - nz.index(max(nz))
    last3 = sum(nz[-3:]) / min(3, len(nz))
    return {
        "slope": slope, "r2": r2, "peak_age": peak_age,
        "last3": float(last3), "fav": fav, "visits": visits,
    }


def projected_total(f):
    """Projected total visits 30 days after the snapshot."""
    slope = f["slope"] * SLOPE_SHRINK
    if f["r2"] < R2_FLOOR:
        slope = 0.0
    if f["peak_age"] > PEAK_AGE_MAX:
        slope = 0.0
    slope = max(0.0, min(slope, SLOPE_CAP))
    base = f["last3"]
    if f["r2"] < R2_FLOOR:
        base *= 0.5
    gain = 0.0
    level = base
    for _ in range(30):
        level *= 1.0 + slope
        gain += level
    quality = 1.0 + FAV_WEIGHT * (min(f["fav"] / FAV_REF, 1.0) - 0.5)
    return f["visits"] + gain * quality


def platform_slope(games):
    """Log-slope of total platform daily visits over the last 7 days."""
    n = min(len(g["daily_visits"]) for g in games)
    totals = [0] * n
    for g in games:
        for i, v in enumerate(g["daily_visits"][-n:]):
            totals[i] += v
    ys = [math.log(v) if v > 0 else 0.0 for v in totals]
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in range(n))
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in enumerate(ys)) / den


def rank_snapshot(snapshot):
    """Return the ranked list of game ids for one snapshot dict."""
    games = snapshot["games"]
    eligible = [g for g in games if g["visits"] < 25000]
    if not eligible:
        return []
    feats = [(game_features(g), g["id"]) for g in eligible]
    frac_growing = (
        sum(1 for f, _ in feats if f["slope"] > 0.05 and f["r2"] > 0.5)
        / len(feats)
    )
    if platform_slope(games) < GATE_SLOPE or frac_growing < FRAC_NONE:
        return []  # a week where nothing breaks out: empty list scores 1
    if frac_growing < FRAC_QUIET:
        limit = 3
    elif frac_growing < FRAC_NORMAL:
        limit = 6
    else:
        limit = MAX_PICKS
    ranked = sorted(
        feats, key=lambda t: (-projected_total(t[0]), t[1])
    )
    return [gid for _, gid in ranked[:limit]]


def process_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    picks = rank_snapshot(snapshot)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": picks}) + "\n")


def main(argv):
    if len(argv) == 3:
        # Single-file mode, handy for local testing: main.py in.json out.json
        process_file(argv[1], argv[2])
        return 0
    in_dir = os.environ.get("INPUT_DIR", "/input")
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        case = name[:-3]
        process_file(
            os.path.join(in_dir, name),
            os.path.join(out_dir, case + ".out"),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
