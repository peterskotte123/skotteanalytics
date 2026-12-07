"""Ingredient pairing statistics from the recipe database.

How well two ingredients go together is measured with normalized pointwise
mutual information (NPMI): how much more often they appear in the same recipe
than chance would predict, scaled to [-1, 1].
  > 0   they show up together more than chance (cooks pair them on purpose)
  ~ 0   independent
  < 0   cooks avoid combining them

Dessert recipes are the main evidence. If a pair is too rare in desserts (say
strawberry + black pepper), all recipes are used as backup evidence at a
discount, which lets sweet-savory pairings that cooks do use come through.
"""
from __future__ import annotations

import itertools
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

MIN_DESSERT_SUPPORT = 5   # co-occurrences in desserts to trust a pair
MIN_ALL_SUPPORT = 10      # co-occurrences anywhere to trust it as backup
BACKUP_DISCOUNT = 0.8


@dataclass
class PairEvidence:
    score: float     # NPMI, discounted if from backup evidence
    support: int     # number of recipes containing both
    source: str      # "dessert" | "all"


class PairingModel:
    def __init__(self, db_path: Path):
        con = sqlite3.connect(db_path)
        self.role = dict(con.execute("SELECT name, role FROM ingredients"))
        rows = con.execute(
            "SELECT ri.recipe_id, ri.ingredient, r.is_dessert "
            "FROM recipe_ingredients ri JOIN recipes r ON r.id = ri.recipe_id"
        )
        dessert_sets: dict[int, set[str]] = defaultdict(set)
        all_sets: dict[int, set[str]] = defaultdict(set)
        for rid, ing, is_d in rows:
            all_sets[rid].add(ing)
            if is_d:
                dessert_sets[rid].add(ing)
        self.n_dessert = con.execute("SELECT COUNT(*) FROM recipes WHERE is_dessert=1").fetchone()[0]
        self.n_all = con.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
        con.close()

        self.d_single, self.d_pair = self._count(dessert_sets.values())
        self.a_single, self.a_pair = self._count(all_sets.values())
        # inverted index for counting 3+ way co-occurrence in any recipe
        self.a_index: dict[str, set[int]] = defaultdict(set)
        for rid, ings in all_sets.items():
            for i in ings:
                self.a_index[i].add(rid)

    @staticmethod
    def _count(sets):
        single: Counter = Counter()
        pair: Counter = Counter()
        for s in sets:
            single.update(s)
            pair.update(frozenset(p) for p in itertools.combinations(sorted(s), 2))
        return single, pair

    @staticmethod
    def _npmi(c_ab: int, c_a: int, c_b: int, n: int) -> float:
        p_ab, p_a, p_b = c_ab / n, c_a / n, c_b / n
        if p_ab >= 1.0:
            return 1.0
        return math.log(p_ab / (p_a * p_b)) / -math.log(p_ab)

    def pair(self, a: str, b: str) -> PairEvidence | None:
        key = frozenset((a, b))
        c = self.d_pair.get(key, 0)
        if c >= MIN_DESSERT_SUPPORT:
            return PairEvidence(self._npmi(c, self.d_single[a], self.d_single[b], self.n_dessert), c, "dessert")
        c_all = self.a_pair.get(key, 0)
        if c_all >= MIN_ALL_SUPPORT:
            s = self._npmi(c_all, self.a_single[a], self.a_single[b], self.n_all)
            return PairEvidence(s * BACKUP_DISCOUNT, c_all, "all")
        return None

    def together(self, ings) -> int:
        """Number of recipes (any kind) containing every ingredient in `ings`.

        Counted over all recipes so a combo that's common in, say, salads
        doesn't get credit for being new.
        """
        sets = sorted((self.a_index.get(i, set()) for i in ings), key=len)
        if not sets:
            return 0
        acc = set(sets[0])
        for s in sets[1:]:
            acc &= s
            if not acc:
                return 0
        return len(acc)

    def best_partners(self, ing: str, role: str | None = None, k: int = 15):
        out = []
        for other in self.role:
            if other == ing or (role and self.role[other] != role):
                continue
            ev = self.pair(ing, other)
            if ev:
                out.append((other, ev))
        out.sort(key=lambda t: t[1].score, reverse=True)
        return out[:k]
