# Undervisited Radar — make.fun entry

Predicts which new Roblox games (under 25,000 visits) will pass 100,000
visits within 30 days, from a JSON snapshot of daily visits.

## Run

The grader runs `python3 main.py` with the case mounted at `/input/<id>.in`;
the program writes `{"ranked": [...]}` to `/output/<id>.out`. It needs no
arguments, no network and no files besides the snapshot.

Local single-file test:

```sh
python3 main.py <snapshot.in> <answer.out>
```

Local batch test over the kit's examples (from the kit directory, with
`INPUT_DIR`/`OUTPUT_DIR` pointed at a scratch area):

```sh
INPUT_DIR=/tmp/in OUTPUT_DIR=/tmp/out python3 main.py
```

## Model

1. Only games with under 25,000 visits are eligible.
2. Per game: log-linear trend of daily visits -> projected 30-day total.
   Fitted growth is halved and capped at 12%/day; ragged histories
   (R^2 < 0.5, i.e. one-day spikes) get no growth and a halved base level;
   a peak older than 3 days means growth is over; a small bonus for a
   high favorites share (staying power).
3. Rank by projected total. How many to list depends on the week: the
   share of steadily growing games and the platform's 7-day drift tell a
   quiet week (top 3) from a normal week (top 6), a viral week (top 10)
   and a week where nothing breaks out (empty list — the only answer
   that scores on such a week).

## Local results (official checker, dev examples)

Dev phase: 13 cases, 100 points (ex1: 4, p01–p12: 8 each, bar 0.4
except ex1 which needs a perfect pick).

| case | score | picks | breakouts | pass @0.4 |
|------|-------|-------|-----------|-----------|
| ex1  | 1.00  | 1     | 1         | yes |
| p01  | 0.30  | 3     | 2         | no |
| p02  | 0.00  | 3     | 2         | no |
| p03  | 0.77  | 3     | 3         | yes |
| p04  | 0.32  | 6     | 5         | no |
| p05  | 0.22  | 6     | 4         | no |
| p06  | 0.10  | 6     | 7         | no |
| p07  | 0.57  | 10    | 15        | yes |
| p08  | 0.52  | 10    | 14        | yes |
| p09  | 0.55  | 10    | 16        | yes |
| p10  | 1.00  | 0     | 0         | yes |
| p11  | 1.00  | 0     | 0         | yes |
| p12  | 1.00  | 0     | 0         | yes |

**Total: 60 / 100 dev points (8 of 13 cases pass).** For reference, an
oracle that ranks by the true 30-day totals and always lists 10 also
scores exactly 60/100 on this checker — the model ties the
perfect-ranking ceiling; the remaining points are all in guessing each
week's breakout count, and a few breakouts are flat at snapshot time
with no signal at all.

Timing: each case runs in well under 0.1 s (limit 2 s); the program is
pure stdlib Python, deterministic (same bytes on every run).
