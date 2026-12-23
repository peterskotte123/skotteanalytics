"""Download the Food.com recipe dataset and load it into SQLite.

Source: Food.com recipes (~490k), parsed ingredient lists, mirrored on
Hugging Face at Karo8870/food.com-parsed-dataset.

Tables
  recipes(id, name, category, is_dessert)
  recipe_ingredients(recipe_id, ingredient, raw_name)   -- canonical flavor ingredients only
  ingredients(name, role, n_recipes, n_dessert_recipes)

Usage: python -m flavorlab.build_db
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import requests

from .ingredients import ROLE, canonicalize

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CSV_URL = "https://huggingface.co/datasets/Karo8870/food.com-parsed-dataset/resolve/main/parsed_recipes.csv"
CSV_PATH = DATA / "foodcom_parsed_recipes.csv"
DB_PATH = DATA / "flavor_lab.db"

DESSERT_CATEGORIES = {
    "Dessert", "Pie", "Bar Cookie", "Drop Cookies", "Candy", "Frozen Desserts",
    "Cheesecake", "Tarts", "Gelatin", "Quick Breads", "Breakfast", "Smoothies",
    "Spreads", "Sauces",  # dessert sauces/spreads count if tagged Dessert below
}
DESSERT_TAGS = {"Dessert", "Desserts"}


def download(force: bool = False) -> None:
    DATA.mkdir(exist_ok=True)
    if CSV_PATH.exists() and not force:
        return
    print(f"Downloading {CSV_URL} (~680 MB)...", file=sys.stderr)
    with requests.get(CSV_URL, stream=True, timeout=60) as r:
        r.raise_for_status()
        tmp = CSV_PATH.with_suffix(".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.rename(CSV_PATH)


def _is_dessert(category: str, tags_json: str) -> bool:
    try:
        tags = set(json.loads(tags_json)) if isinstance(tags_json, str) else set()
    except json.JSONDecodeError:
        tags = set()
    if tags & DESSERT_TAGS:
        return True
    # Breakfast/Smoothies/Spreads/Sauces only count when explicitly tagged dessert.
    return category in DESSERT_CATEGORIES - {"Breakfast", "Smoothies", "Spreads", "Sauces"}


def build(csv_path: Path = CSV_PATH, db_path: Path = DB_PATH) -> None:
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE recipes(id INTEGER PRIMARY KEY, name TEXT, category TEXT, is_dessert INTEGER);
        CREATE TABLE recipe_ingredients(recipe_id INTEGER, ingredient TEXT, raw_name TEXT);
        CREATE TABLE ingredients(name TEXT PRIMARY KEY, role TEXT, n_recipes INTEGER, n_dessert_recipes INTEGER);
        """
    )
    cache: dict[str, str | None] = {}
    rid = 0
    reader = pd.read_csv(csv_path, usecols=["name", "RecipeCategory", "tags", "ingredients"], chunksize=50_000)
    for chunk in reader:
        rec_rows, ing_rows = [], []
        for name, cat, tags, ings in chunk.itertuples(index=False):
            try:
                items = json.loads(ings) if isinstance(ings, str) else []
            except json.JSONDecodeError:
                continue
            seen: set[str] = set()
            for it in items:
                raw = (it.get("name") or "").strip()
                if not raw:
                    continue
                if raw not in cache:
                    cache[raw] = canonicalize(raw)
                canon = cache[raw]
                if canon and canon not in seen:
                    seen.add(canon)
                    ing_rows.append((rid, canon, raw))
            rec_rows.append((rid, name, cat if isinstance(cat, str) else None, int(_is_dessert(cat, tags))))
            rid += 1
        con.executemany("INSERT INTO recipes VALUES (?,?,?,?)", rec_rows)
        con.executemany("INSERT INTO recipe_ingredients VALUES (?,?,?)", ing_rows)
        print(f"  loaded {rid:,} recipes", file=sys.stderr)
    con.executescript(
        """
        CREATE INDEX ri_recipe ON recipe_ingredients(recipe_id);
        CREATE INDEX ri_ing ON recipe_ingredients(ingredient);
        """
    )
    rows = con.execute(
        """SELECT ri.ingredient, COUNT(*), SUM(r.is_dessert)
           FROM recipe_ingredients ri JOIN recipes r ON r.id = ri.recipe_id
           GROUP BY ri.ingredient"""
    ).fetchall()
    con.executemany(
        "INSERT INTO ingredients VALUES (?,?,?,?)",
        [(n, ROLE[n], c, d) for n, c, d in rows],
    )
    con.commit()
    n_d = con.execute("SELECT COUNT(*) FROM recipes WHERE is_dessert=1").fetchone()[0]
    print(f"Done: {rid:,} recipes ({n_d:,} desserts) -> {db_path}", file=sys.stderr)
    con.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=CSV_PATH, help="use an already-downloaded CSV")
    ap.add_argument("--force-download", action="store_true")
    args = ap.parse_args()
    if args.csv == CSV_PATH:
        download(args.force_download)
    build(args.csv)


if __name__ == "__main__":
    main()
