"""Generate new dessert-pizza combinations from recipe pairing data.

A pizza is one base (spread) + one in-season fruit + one or two accents.
Each candidate gets three scores:

  harmony   mean NPMI over every ingredient pair. Every pair must have
            real recipe evidence, so nothing in it is a wild guess.
  novelty   1 / (1 + number of recipes of any kind that already use the
            whole combination). Pairs that are proven separately but almost never
            used together score highest.
  evidence  confidence from the weakest pair's co-occurrence count.

  final = harmony * (1 - w + w * novelty) * evidence,   w = --novelty-weight

Usage
  python -m flavorlab.generate --season winter --top 15
  python -m flavorlab.generate --season summer --json out/summer.json
  python -m flavorlab.generate --partners blackberry
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

from .build_db import DB_PATH
from .ingredients import ACCENT_GROUPS, CLICHE_TRIPLES, SEASONS, fruits_in_season
from .pairing import PairingModel

# Bases that are realistic on a pizza (some canonical "bases" like
# condensed milk or pumpkin are better as drizzles/fillings, so keep them but
# they compete on score like everything else).
EXCLUDED_ACCENTS = {"oats", "molasses", "clove", "bacon", "lemongrass"}  # weak pizza toppings


def _group(accent: str) -> str:
    for g, members in ACCENT_GROUPS.items():
        if accent in members:
            return g
    return accent


@dataclass
class Candidate:
    base: str
    fruit: str
    accents: list[str]
    harmony: float
    novelty: float
    evidence: float
    final: float
    seen_together: int
    weakest_pair: str
    pair_scores: dict[str, float]

    @property
    def ingredients(self) -> list[str]:
        return [self.base, self.fruit, *self.accents]

    def label(self) -> str:
        return f"{self.base} + {self.fruit} + {' + '.join(self.accents)}"


def score_combo(model: PairingModel, ings: list[str], novelty_weight: float):
    pair_scores = {}
    min_support = math.inf
    weakest = None
    for a, b in itertools.combinations(ings, 2):
        ev = model.pair(a, b)
        if ev is None:
            return None
        pair_scores[f"{a}~{b}"] = round(ev.score, 3)
        if ev.support < min_support:
            min_support, weakest = ev.support, f"{a}~{b}"
    vals = list(pair_scores.values())
    harmony = sum(vals) / len(vals)
    if harmony <= 0 or min(vals) < -0.05:
        return None
    seen = model.together(ings)
    novelty = 1.0 / (1.0 + seen)
    evidence = min(1.0, math.log10(min_support) / 2.0)  # 100+ co-occurrences = full confidence
    final = harmony * (1 - novelty_weight + novelty_weight * novelty) * evidence
    return harmony, novelty, evidence, final, seen, weakest, pair_scores


def generate(model: PairingModel, season: str, novelty_weight: float = 0.6, max_accents: int = 2,
             per_fruit: int = 2, per_base: int = 3, top: int = 15, fruits: list[str] | None = None) -> list[Candidate]:
    fruits = fruits or [f for f in fruits_in_season(season) if f in model.role]
    bases = [i for i, r in model.role.items() if r == "base"]
    accents = [i for i, r in model.role.items() if r == "accent" and i not in EXCLUDED_ACCENTS]

    cands: list[Candidate] = []
    for fruit, base in itertools.product(fruits, bases):
        if model.pair(fruit, base) is None:
            continue
        # accents that are proven with both the fruit and the base
        ok = [a for a in accents if model.pair(fruit, a) and model.pair(base, a)]
        combos = [(a,) for a in ok]
        if max_accents >= 2:
            combos += [c for c in itertools.combinations(ok, 2) if _group(c[0]) != _group(c[1])]
        for acc in combos:
            ings = [base, fruit, *acc]
            if frozenset(ings) in CLICHE_TRIPLES:
                continue
            res = score_combo(model, ings, novelty_weight)
            if res is None:
                continue
            harmony, novelty, evidence, final, seen, weakest, ps = res
            cands.append(Candidate(base, fruit, list(acc), round(harmony, 3), round(novelty, 3),
                                   round(evidence, 3), round(final, 4), seen, weakest, ps))

    cands.sort(key=lambda c: c.final, reverse=True)
    # greedy diversity: cap repeats of fruit/base, skip near-duplicates
    picked: list[Candidate] = []
    fruit_n: dict[str, int] = {}
    base_n: dict[str, int] = {}
    for c in cands:
        if fruit_n.get(c.fruit, 0) >= per_fruit or base_n.get(c.base, 0) >= per_base:
            continue
        if any(len(set(c.ingredients) & set(p.ingredients)) >= 3 for p in picked):
            continue
        picked.append(c)
        fruit_n[c.fruit] = fruit_n.get(c.fruit, 0) + 1
        base_n[c.base] = base_n.get(c.base, 0) + 1
        if len(picked) >= top:
            break
    return picked


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", choices=list(SEASONS), default="winter")
    ap.add_argument("--fruit", action="append", help="restrict to specific fruit(s); repeatable")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--novelty-weight", type=float, default=0.6, help="0 = most proven, 1 = most unusual")
    ap.add_argument("--max-accents", type=int, default=2, choices=[1, 2])
    ap.add_argument("--json", type=Path, help="write candidates to this JSON file (input for vote.py)")
    ap.add_argument("--partners", help="just list the best-pairing ingredients for one ingredient")
    ap.add_argument("--db", type=Path, default=DB_PATH)
    args = ap.parse_args()

    model = PairingModel(args.db)

    if args.partners:
        for role in ("base", "fruit", "accent"):
            print(f"\n{role.upper()} partners for {args.partners}:")
            for other, ev in model.best_partners(args.partners, role, k=12):
                print(f"  {other:16s} npmi={ev.score:+.3f}  n={ev.support:<6d} ({ev.source})")
        return

    picked = generate(model, args.season, args.novelty_weight, args.max_accents, top=args.top, fruits=args.fruit)
    print(f"\n{args.season.title()} candidates (novelty weight {args.novelty_weight}):\n")
    print(f"{'#':>2}  {'combination':58s} {'harm':>5} {'novel':>5} {'seen':>5} {'final':>6}")
    for i, c in enumerate(picked, 1):
        print(f"{i:>2}  {c.label():58s} {c.harmony:5.2f} {c.novelty:5.2f} {c.seen_together:5d} {c.final:6.3f}")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"season": args.season, "candidates": [asdict(c) for c in picked]}, indent=2))
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
