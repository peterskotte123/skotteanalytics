# Flavor Lab

Data-driven dessert pizza ideas: mine ~490k Food.com recipes for ingredient
pairings, generate seasonal combinations that are proven pair-by-pair but
rarely used together, then have a panel of Claude personas vote.

## How it works

1. **`build_db`** downloads the Food.com dataset (Hugging Face mirror,
   ~680 MB) and loads it into SQLite (`data/flavor_lab.db`). Each raw
   ingredient ("fresh strawberries, hulled") is mapped to one of ~100
   canonical flavor ingredients (`flavorlab/ingredients.py`); flour, eggs,
   sugar etc. are ignored.
2. **`generate`** scores ingredient pairs with normalized PMI (do cooks put
   these together more than chance?), mainly from the ~113k dessert recipes.
   It then builds pizzas (one base + one in-season fruit + 1-2 accents) where
   **every pair has real recipe evidence** and ranks them by
   `harmony x novelty x evidence`. Novelty = how rarely the whole combo already
   appears in any recipe. Fruit is limited to what's in season around Southern
   California.
3. **`vote`** has Claude write each combo up as a pizza (what goes on before
   vs. after the bake, for a Gozney Arc), then six personas score it in
   parallel: party guest, pastry chef, sweet tooth, foodie, kid at heart,
   Italian nonna. By default it runs through the Claude Code CLI
   (`claude -p`, Sonnet), so it uses your Pro/Max subscription with no API key. Output is a
   Markdown + JSON leaderboard with average and spread (high spread =
   love-it-or-hate-it).

## Usage

```bash
pip install -r requirements.txt
python -m flavorlab.build_db                      # one-time, ~1 min after download
python -m flavorlab.generate --season winter --json out/winter.json
python -m flavorlab.generate --season summer --novelty-weight 0.9   # weirder
python -m flavorlab.generate --partners blackberry                 # what pairs with X
python -m flavorlab.vote out/winter.json                 # Sonnet via your Claude Code login
python -m flavorlab.vote out/winter.json --model haiku   # cheaper/faster
python -m flavorlab.vote out/winter.json --backend api   # Anthropic API key instead
```

Knobs: `--novelty-weight` (0 = safest proven combos, 1 = most unusual),
`--fruit` to force a fruit, `--max-accents 1` for simpler pizzas, and in
`vote`: `--benchmark` (your current best pizza), `--concurrency`, and
`--concepts` to vote on existing write-ups without re-running the chef step.

## Results so far

- [`out/winter_panel.md`](out/winter_panel.md): first panel (December). Top
  picks were Banana Key Lime Pie and Piña Colada Tres Leches. Both generated
  combos beat the classic pumpkin-apple-cinnamon control. Miso Orange Tahini
  split the panel hardest (9 and 8 from the foodie and chef, 1 and 2 from the
  others).

- [`out/round2_panel.md`](out/round2_panel.md): 31 spring/summer/fall
  combos, six Sonnet voters. Top: Salted Pretzel Berry Crunch (7.67), Lemon
  Shortbread Raspberry (7.5), Toasted Coconut Banana Split (7.33), Peach
  Balsamic Mascarpone (7.33). Blue cheese and savory-herb (sage, rosemary)
  combos landed at the bottom.

AI voters are a filter, not a verdict. The real test is a blind tasting.
