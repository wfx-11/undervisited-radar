#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to pass 100,000
visits in the 30 days after a snapshot.

For each eligible game (under 25,000 visits) we fit a log-linear trend to
its 14-day visit history, project the next 30 days from that trend with the
fitted slope shrunk, and rank games by the predicted 30-day total. The
number of picks adapts to how many games look like plausible breakouts.
"""

import json
import math
import os
import sys

ELIGIBLE_MAX_VISITS = 25000
BREAKOUT_VISITS = 100000
FORECAST_DAYS = 30
SLOPE_SHRINK = 0.7
MAX_DAILY_GROWTH = 0.12
MIN_R2 = 0.5
PEAK_RECENT_DAYS = 3
FAVORITE_BONUS = 1.0


def fit_log_linear(xs, ys):
    """Least-squares fit of log(y) against x.

    Returns (intercept, slope, r2), or None when there are too few points
    to fit a line.
    """
    n = len(xs)
    if n < 3:
        return None
    logs = [math.log(y) for y in ys]
    mx = sum(xs) / n
    my = sum(logs) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    sxy = sum((x - mx) * (ly - my) for x, ly in zip(xs, logs))
    slope = sxy / sxx
    intercept = my - slope * mx
    ss_tot = sum((ly - my) ** 2 for ly in logs)
    ss_res = sum((ly - (intercept + slope * x)) ** 2 for x, ly in zip(xs, logs))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return intercept, slope, r2


def predict_30d(game):
    """Predict a game's total visits over the next 30 days."""
    daily = game["daily_visits"]
    visits = game["visits"]
    favs = game.get("favorites", 0)

    # Only days with actual visits carry trend signal: leading zeros are
    # days before the game was released.
    pts = [(i, v) for i, v in enumerate(daily) if v > 0]
    if not pts:
        return 0.0

    recent = [v for _, v in pts[-3:]]
    base = sum(recent) / len(recent)

    fit = None
    if len(pts) >= 3:
        fit = fit_log_linear([i for i, _ in pts], [v for _, v in pts])

    # The most recent day the game peaked, using the last occurrence so a
    # repeated peak still counts as recent.
    peak_day = max(range(len(daily)), key=lambda i: (daily[i], i))
    peak_recent = (len(daily) - 1 - peak_day) <= PEAK_RECENT_DAYS

    # One huge day against an otherwise small history is a spike that
    # fades, not a trend: the log fit would be dominated by that day.
    pos_sorted = sorted(v for _, v in pts)
    median_pos = pos_sorted[len(pos_sorted) // 2]
    spiked = daily[peak_day] > 8 * median_pos

    growth = False
    if fit is not None and len(pts) >= 5:
        _, slope, r2 = fit
        if r2 >= MIN_R2 and slope > 0 and peak_recent and not spiked:
            growth = True

    if growth:
        intercept, slope, _ = fit
        # Credit only part of the fitted slope, and cap daily growth.
        eff_slope = min(slope * SLOPE_SHRINK, math.log1p(MAX_DAILY_GROWTH))
        level = math.exp(intercept + slope * (len(daily) - 1))
        factor = math.exp(eff_slope)
        total = 0.0
        day = level
        for _ in range(FORECAST_DAYS):
            day *= factor
            total += day
        predicted = total
    elif fit is not None and fit[2] < MIN_R2:
        # Weak fit: no growth credit, and halve the flat estimate.
        predicted = FORECAST_DAYS * base * 0.5
    else:
        # Flat: no growth credit (peak too old, flat or falling trend, or
        # too little history to fit).
        predicted = FORECAST_DAYS * base

    # Small bonus for games whose visits convert into favorites.
    if visits > 0:
        predicted *= 1.0 + FAVORITE_BONUS * (favs / visits)
    return predicted


def rank_games(games):
    """Return the ranked list of game ids to submit."""
    scored = []
    for g in games:
        if g["visits"] >= ELIGIBLE_MAX_VISITS:
            continue
        scored.append((predict_30d(g), g["visits"], g["id"]))
    if not scored:
        return []
    scored.sort(key=lambda t: (-t[0], t[2]))

    # How many games look like real breakouts (predicted total plus the
    # visits they already have reaches 100,000)?
    plausible = sum(1 for pred, v, _ in scored if pred + v >= BREAKOUT_VISITS)
    if plausible == 0:
        return []
    if plausible <= 3:
        take = 3
    elif plausible <= 8:
        take = 6
    else:
        take = 10
    return [gid for _, _, gid in scored[:take]]


def find_input():
    """Locate the snapshot file: an argv path, /input, or the workdir."""
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        return sys.argv[1]
    for d in ("/input", "."):
        if os.path.isdir(d):
            ins = sorted(f for f in os.listdir(d) if f.endswith(".in"))
            if ins:
                return os.path.join(d, ins[0])
    return None


def main():
    in_path = find_input()
    if in_path is None:
        sys.stderr.write("no input file found\n")
        return 1
    case_id = os.path.splitext(os.path.basename(in_path))[0]
    with open(in_path, "r", encoding="utf-8") as f:
        snap = json.load(f)
    ranked = rank_games(snap.get("games", []))
    if len(sys.argv) > 2:
        out_path = sys.argv[2]
    elif os.path.isdir("/output"):
        out_path = os.path.join("/output", case_id + ".out")
    else:
        out_path = case_id + ".out"
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"ranked": ranked}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
