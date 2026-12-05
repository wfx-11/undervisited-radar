# Undervisited Radar — log-linear breakout ranking

Ranks the Roblox games in a snapshot most likely to pass 100,000 visits
within the 30 days after the snapshot, among games under 25,000 visits.

## Approach

For each eligible game:

1. **Trend fit.** Fit a least-squares line to log daily visits over the
   game's 14-day history (only days with visits > 0 count — leading zeros
   are days before release).
2. **Projection.** Project the next 30 days from the fitted line, crediting
   70% of the fitted slope and capping daily growth at +12%. The projection
   starts from the fitted level on the most recent day.
3. **No-growth cases.** If the fit is weak (R² < 0.5), give no growth credit
   and halve the flat estimate. If the game's peak day was more than 3 days
   ago, growth is treated as over: flat at the recent daily level. A flat
   or falling trend also gets no growth credit. Two more guards: a game
   needs at least 5 days of positive history before its trend earns any
   growth credit (a 3–4 day run is too noisy to trust), and a peak day more
   than 8× the median positive day counts as a one-day spike that fades,
   not a trend, so it earns no growth credit either.
4. **Favorites bonus.** Multiply the prediction by `1 + favorites / visits`,
   a small bonus for games whose visits convert into favorites.

Games are ranked by predicted 30-day total. The number of picks adapts to
how many games look like plausible breakouts (predicted total + current
visits ≥ 100,000): none → empty list, 1–3 → top 3, 4–8 → top 6, 9+ → top 10.

## Running

Pure Python 3 standard library, no dependencies:

```
python3 main.py <snapshot.in> <answer.out>
```

With no arguments it reads the single `.in` file in `/input` and writes
`/output/<id>.out`, as the grader does.
