"""Turn generated combos into pizza concepts, then have a panel of Claude personas vote.

Step 1 (chef):   one call writes each ingredient combo up as a concrete pizza:
                 a name, what goes on before the bake and what goes on after.
Step 2 (panel):  one call per persona scores every concept 1-10, in parallel.
Step 3:          averages, spread (how much the panel disagreed), and a
                 leaderboard written as Markdown + JSON.

Usage
  python -m flavorlab.generate --season winter --json out/winter.json
  python -m flavorlab.vote out/winter.json
  python -m flavorlab.vote out/winter.json --model claude-haiku-5-5 --benchmark "..."

Auth: `ant auth login`   # or set ANTHROPIC_API_KEY
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

DEFAULT_MODEL = "claude-haiku-5-5"

BENCHMARK = (
    "Neapolitan dough; blackberry + brown sugar compote cooked down with butter as the base; "
    "sliced banana; honey; served with vanilla ice cream. Guests devoured it."
)

OVEN = (
    "Cooked in a Gozney Arc XL gas pizza oven: 60-120 second bakes on a low flame. "
    "Sugar, honey and jam burn fast, so drizzles, delicate fruit, fresh herbs and soft cheeses "
    "should go on after the bake."
)

PERSONAS = {
    "party guest": "A regular adult guest at a backyard pizza party in Southern California. Likes sweets, "
                   "not a foodie. Scores on: would I grab a second slice?",
    "pastry chef": "A professional pastry chef. Scores on flavor balance (sweet, acid, salt, fat, texture) "
                   "and whether it can actually be executed well in this oven.",
    "sweet tooth": "Loves classic comfort desserts (cookies, caramel, chocolate, sundaes) and is skeptical "
                   "of savory or unusual ingredients in dessert. Scores on: would I crave this?",
    "foodie": "An adventurous LA foodie who loves global and unexpected flavors but demands it actually "
              "tastes great, not just sounds interesting. Scores on: delicious AND memorable.",
}


class Concept(BaseModel):
    id: int
    name: str = Field(description="short menu name")
    before_bake: str = Field(description="what goes on the dough before it goes in the oven")
    after_bake: str = Field(description="what is added after it comes out")
    pitch: str = Field(description="one sentence on why it works")


class ConceptList(BaseModel):
    concepts: list[Concept]


class Score(BaseModel):
    id: int
    score: int = Field(ge=1, le=10)
    reason: str = Field(description="max 15 words")


class Ballot(BaseModel):
    scores: list[Score]


def _parsed(resp, label: str):
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"{label}: model declined ({getattr(resp.stop_details, 'category', None)})")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"{label}: ran out of tokens; raise --max-tokens")
    return resp.parsed_output


async def write_concepts(client, model: str, cands: list[dict]) -> list[Concept]:
    combos = "\n".join(
        f"{i}. base: {c['base']}; fruit: {c['fruit']}; accents: {', '.join(c['accents'])}"
        for i, c in enumerate(cands, 1)
    )
    prompt = (
        "You are a pizzaiolo designing dessert pizzas on Neapolitan dough.\n"
        f"{OVEN}\n\n"
        "Turn each ingredient combination below into one concrete dessert pizza. Use every listed "
        "ingredient; you may add only small supporting touches (butter, sugar, flaky salt, a "
        "squeeze of citrus) and should say how each ingredient is prepared (roasted, whipped, "
        "zested...). Keep the same id numbers.\n\n" + combos
    )
    resp = await client.messages.parse(
        model=model, max_tokens=16000, output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}], output_format=ConceptList,
    )
    return _parsed(resp, "chef").concepts


async def cast_ballot(client, model: str, persona: str, desc: str, concepts: list[Concept],
                      benchmark: str) -> Ballot:
    menu = "\n".join(
        f"{c.id}. {c.name}: before bake: {c.before_bake}. After bake: {c.after_bake}."
        for c in concepts
    )
    prompt = (
        f"You are a taste panelist judging dessert pizza concepts. PERSONA: {desc}\n\n"
        f"Benchmark: the host's current hit is: {benchmark} Treat that as an 8/10.\n\n"
        "Score every concept 1-10 from your persona's point of view. Be honest and use the whole "
        "scale; don't cluster everything at 6-8. Judge only from the descriptions.\n\n" + menu
    )
    resp = await client.messages.parse(
        model=model, max_tokens=8000, output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}], output_format=Ballot,
    )
    return _parsed(resp, persona)


def tally(concepts: list[Concept], ballots: dict[str, Ballot]) -> list[dict]:
    rows = []
    for c in concepts:
        votes = {p: next((s for s in b.scores if s.id == c.id), None) for p, b in ballots.items()}
        nums = [v.score for v in votes.values() if v]
        rows.append({
            "id": c.id, "name": c.name, "before_bake": c.before_bake, "after_bake": c.after_bake,
            "pitch": c.pitch,
            "avg": round(statistics.mean(nums), 2) if nums else None,
            "spread": round(statistics.pstdev(nums), 2) if len(nums) > 1 else 0.0,
            "votes": {p: {"score": v.score, "reason": v.reason} for p, v in votes.items() if v},
        })
    rows.sort(key=lambda r: (r["avg"] or 0), reverse=True)
    return rows


def to_markdown(season: str, rows: list[dict], personas: list[str]) -> str:
    out = [f"# {season.title()} dessert pizza panel\n",
           "| # | Pizza | " + " | ".join(personas) + " | Avg | Spread |",
           "|---|---|" + "---|" * len(personas) + "---|---|"]
    for i, r in enumerate(rows, 1):
        cells = [str(r["votes"].get(p, {}).get("score", "-")) for p in personas]
        out.append(f"| {i} | **{r['name']}** | " + " | ".join(cells) + f" | {r['avg']} | {r['spread']} |")
    out.append("\nHigh spread = the panel disagreed (a love-it-or-hate-it pizza).\n")
    for i, r in enumerate(rows, 1):
        out.append(f"## {i}. {r['name']} ({r['avg']})\n")
        out.append(f"- **Before bake:** {r['before_bake']}\n- **After bake:** {r['after_bake']}\n- *{r['pitch']}*")
        for p, v in r["votes"].items():
            out.append(f"  - {p}: {v['score']} - {v['reason']}")
        out.append("")
    return "\n".join(out)


async def run(path: Path, model: str, benchmark: str, out_dir: Path) -> Path:
    data = json.loads(path.read_text())
    cands, season = data["candidates"], data.get("season", "season")
    async with anthropic.AsyncAnthropic() as client:
        concepts = await write_concepts(client, model, cands)
        results = await asyncio.gather(
            *(cast_ballot(client, model, p, d, concepts, benchmark) for p, d in PERSONAS.items()),
            return_exceptions=True,
        )
    ballots = {}
    for p, r in zip(PERSONAS, results):
        if isinstance(r, Exception):
            print(f"warning: {p} ballot failed: {r}")
        else:
            ballots[p] = r
    if not ballots:
        raise SystemExit("every ballot failed")
    rows = tally(concepts, ballots)
    out_dir.mkdir(parents=True, exist_ok=True)
    md = out_dir / f"{season}_panel.md"
    md.write_text(to_markdown(season, rows, list(ballots)))
    (out_dir / f"{season}_panel.json").write_text(json.dumps(rows, indent=2))
    return md


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidates", type=Path, help="JSON written by flavorlab.generate --json")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--benchmark", default=BENCHMARK, help="describe your current best pizza")
    ap.add_argument("--out", type=Path, default=Path("out"))
    args = ap.parse_args()
    md = asyncio.run(run(args.candidates, args.model, args.benchmark, args.out))
    print(md.read_text())
    print(f"\nwrote {md}")


if __name__ == "__main__":
    main()
