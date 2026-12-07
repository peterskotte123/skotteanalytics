"""Canonical flavor ingredients, their pizza roles, and SoCal seasonality.

Recipes list ingredients in messy free text ("fresh strawberries, hulled",
"lemon, zest of"). We only care about flavor-bearing ingredients, so each
canonical ingredient is defined by a regex over the raw name. Anything that
doesn't match (flour, sugar, eggs, salt, water...) is ignored for pairing.
"""
from __future__ import annotations

import re

# role: "base"   = spread/sauce that goes on the dough
#       "fruit"  = the seasonal star
#       "accent" = nuts, herbs, spices, crunch, drizzles
# Order matters: the first matching pattern wins.
CANON: list[tuple[str, str, str]] = [
    # ---- bases ----
    ("nutella", "base", r"nutella|chocolate[- ]hazelnut spread|hazelnut spread"),
    ("cookie butter", "base", r"cookie butter|biscoff spread|speculoos spread"),
    ("peanut butter", "base", r"peanut butter"),
    ("almond butter", "base", r"almond butter"),
    ("almond paste", "base", r"almond paste|marzipan|frangipane"),
    ("tahini", "base", r"tahini|sesame paste"),
    ("mascarpone", "base", r"mascarpone"),
    ("ricotta", "base", r"ricotta"),
    ("goat cheese", "base", r"goat cheese|chevre|chèvre"),
    ("cream cheese", "base", r"cream cheese|neufchatel"),
    ("blue cheese", "base", r"blue cheese|gorgonzola|roquefort|stilton"),
    ("dulce de leche", "base", r"dulce de leche|cajeta"),
    ("caramel", "base", r"caramel(?! ?ized)|butterscotch"),
    ("lemon curd", "base", r"lemon curd"),
    ("white chocolate", "base", r"white chocolate|white baking chocolate|vanilla chips|white chips"),
    ("dark chocolate", "base", r"chocolate|cocoa|cacao"),
    ("coconut cream", "base", r"coconut cream|cream of coconut|coconut milk"),
    ("pumpkin", "base", r"pumpkin"),
    ("sweet potato", "base", r"sweet potato|\byams?\b"),
    ("ube", "base", r"\bube\b|purple yam"),
    ("condensed milk", "base", r"condensed milk"),
    # ---- fruit ----
    ("strawberry", "fruit", r"strawberr"),
    ("blueberry", "fruit", r"blueberr"),
    ("blackberry", "fruit", r"blackberr|boysenberr|marionberr"),
    ("raspberry", "fruit", r"raspberr"),
    ("cherry", "fruit", r"cherr(y|ies)(?! tomato)"),
    ("peach", "fruit", r"peach"),
    ("nectarine", "fruit", r"nectarine"),
    ("apricot", "fruit", r"apricot"),
    ("plum", "fruit", r"\bplums?\b|pluot"),
    ("fig", "fruit", r"\bfigs?\b"),
    ("mango", "fruit", r"mango"),
    ("pineapple", "fruit", r"pineapple"),
    ("banana", "fruit", r"banana"),
    ("apple", "fruit", r"\bapples?\b|granny smith|honeycrisp|fuji apple|gala apple"),
    ("pear", "fruit", r"\bpears?\b"),
    ("persimmon", "fruit", r"persimmon"),
    ("pomegranate", "fruit", r"pomegranate"),
    ("blood orange", "fruit", r"blood orange"),
    ("orange", "fruit", r"\boranges?\b(?! bell)(?! pepper)|mandarin|clementine|tangerine|satsuma|orange zest|orange juice|orange rind"),
    ("grapefruit", "fruit", r"grapefruit"),
    ("kumquat", "fruit", r"kumquat"),
    ("grape", "fruit", r"\bgrapes?\b"),
    ("kiwi", "fruit", r"kiwi"),
    ("date", "fruit", r"\bdates?\b|medjool"),
    ("guava", "fruit", r"guava"),
    ("passion fruit", "fruit", r"passion ?fruit|passionfruit"),
    ("rhubarb", "fruit", r"rhubarb"),
    ("cranberry", "fruit", r"cranberr"),
    ("quince", "fruit", r"quince"),
    ("melon", "fruit", r"cantaloupe|honeydew|\bmelon"),
    ("watermelon", "fruit", r"watermelon"),
    # ---- accents (citrus zest/juice counts as an accent) ----
    ("lemongrass", "accent", r"lemon ?grass"),
    ("lemon", "accent", r"lemon(?! ?pepper)(?! ?grass)"),
    ("lime", "accent", r"\blimes?\b|lime juice|lime zest"),
    ("pistachio", "accent", r"pistachio"),
    ("almond", "accent", r"almond|amaretti"),
    ("hazelnut", "accent", r"hazelnut|filbert"),
    ("pecan", "accent", r"pecan"),
    ("walnut", "accent", r"walnut"),
    ("macadamia", "accent", r"macadamia"),
    ("peanut", "accent", r"peanut"),
    ("coconut", "accent", r"coconut"),
    ("sesame", "accent", r"sesame"),
    ("cinnamon", "accent", r"cinnamon"),
    ("cardamom", "accent", r"cardamom"),
    ("gingersnap", "accent", r"gingersnap|ginger snap"),
    ("ginger", "accent", r"ginger"),
    ("nutmeg", "accent", r"nutmeg"),
    ("clove", "accent", r"^(ground |whole )?cloves?$|ground cloves?"),
    ("star anise", "accent", r"star anise|anise|fennel seed"),
    ("chai spice", "accent", r"chai"),
    ("espresso", "accent", r"espresso|instant coffee|coffee"),
    ("matcha", "accent", r"matcha|green tea"),
    ("earl grey", "accent", r"earl grey|bergamot"),
    ("basil", "accent", r"\bbasil"),
    ("mint", "accent", r"\bmint|spearmint|peppermint"),
    ("rosemary", "accent", r"rosemary"),
    ("thyme", "accent", r"thyme"),
    ("sage", "accent", r"\bsage\b"),
    ("lavender", "accent", r"lavender"),
    ("black pepper", "accent", r"black pepper|peppercorn"),
    ("chili", "accent", r"cayenne|chili|chile|chipotle|ancho|red pepper flakes|jalapeno|tajin|chamoy"),
    ("balsamic", "accent", r"balsamic"),
    ("honey", "accent", r"honey(?!dew)"),
    ("maple", "accent", r"maple"),
    ("molasses", "accent", r"molasses"),
    ("olive oil", "accent", r"olive oil"),
    ("graham cracker", "accent", r"graham"),
    ("shortbread", "accent", r"shortbread"),
    ("oats", "accent", r"\boats?\b|oatmeal|granola"),
    ("pretzel", "accent", r"pretzel"),
    ("marshmallow", "accent", r"marshmallow"),
    ("bacon", "accent", r"bacon|prosciutto|pancetta"),
    ("rum", "accent", r"\brum\b"),
    ("bourbon", "accent", r"bourbon|whiskey|whisky"),
    ("miso", "accent", r"\bmiso"),
    ("sea salt", "accent", r"sea salt|flaky salt|fleur de sel|maldon"),
]

_COMPILED = [(name, role, re.compile(pat)) for name, role, pat in CANON]
ROLE = {name: role for name, role, _ in CANON}


def canonicalize(raw: str) -> str | None:
    """Map a raw ingredient name to a canonical flavor ingredient, or None."""
    s = raw.lower().strip()
    for name, _role, rx in _COMPILED:
        if rx.search(s):
            return name
    return None


# Months each fruit is realistically good/available around Southern California
# (local farms + farmers markets; a few common imports marked year-round).
SEASON_MONTHS: dict[str, set[int]] = {
    "strawberry": {2, 3, 4, 5, 6, 7},
    "blueberry": {4, 5, 6, 7},
    "blackberry": {5, 6, 7, 8},
    "raspberry": {5, 6, 7, 8, 9, 10},
    "cherry": {5, 6},
    "peach": {6, 7, 8, 9},
    "nectarine": {6, 7, 8, 9},
    "apricot": {5, 6, 7},
    "plum": {6, 7, 8, 9},
    "fig": {6, 7, 8, 9, 10},
    "mango": {5, 6, 7, 8, 9},
    "pineapple": set(range(1, 13)),  # imported, always good
    "banana": set(range(1, 13)),     # imported, always good
    "apple": {8, 9, 10, 11, 12, 1},
    "pear": {8, 9, 10, 11, 12, 1},
    "persimmon": {10, 11, 12},
    "pomegranate": {9, 10, 11, 12},
    "blood orange": {12, 1, 2, 3, 4},
    "orange": {11, 12, 1, 2, 3, 4, 5},
    "grapefruit": {12, 1, 2, 3, 4, 5},
    "kumquat": {12, 1, 2, 3},
    "grape": {7, 8, 9, 10},
    "kiwi": {11, 12, 1, 2, 3, 4},
    "date": {9, 10, 11, 12, 1, 2},
    "guava": {9, 10, 11, 12},
    "passion fruit": {7, 8, 9, 10, 11, 12},
    "rhubarb": {4, 5, 6},
    "cranberry": {10, 11, 12},
    "quince": {9, 10, 11},
    "melon": {6, 7, 8, 9},
    "watermelon": {6, 7, 8, 9},
}

SEASONS = {
    "winter": {12, 1, 2},
    "spring": {3, 4, 5},
    "summer": {6, 7, 8},
    "fall": {9, 10, 11},
}


def fruits_in_season(season: str) -> list[str]:
    """Fruits in season for at least 2 of the season's 3 months (i.e. near peak)."""
    months = SEASONS[season]
    return sorted(f for f, m in SEASON_MONTHS.items() if len(m & months) >= 2)


# Pairs that are chemically/culinarily fine but make a bad *pizza* topping, or
# are too cliché to count as new. Kept small on purpose.
CLICHE_TRIPLES = {
    frozenset({"nutella", "strawberry", "banana"}),
    frozenset({"nutella", "banana", "hazelnut"}),
}

# Accents that are interchangeable "crunch" or "sweetener" slots; we allow at
# most one of each group per pizza so combos don't double up.
ACCENT_GROUPS = {
    "nut": {"pistachio", "almond", "hazelnut", "pecan", "walnut", "macadamia", "peanut"},
    "sweet": {"honey", "maple", "molasses"},
    "crumb": {"graham cracker", "gingersnap", "shortbread", "oats", "pretzel"},
    "citrus": {"lemon", "lime"},
    "warm spice": {"cinnamon", "cardamom", "ginger", "nutmeg", "clove", "star anise", "chai spice"},
    "herb": {"basil", "mint", "rosemary", "thyme", "sage", "lavender"},
    "booze": {"rum", "bourbon"},
}
