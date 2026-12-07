"""Turn generated combos into pizza concepts, then have a panel of Claude personas vote.

Step 1 (chef):   one call writes each ingredient combo up as a concrete pizza:
                 a name, what goes on before the bake and what goes on after.
Step 2 (panel):  one call per persona scores every concept 1-10, in parallel.
Step 3:          averages, spread (how much the panel disagreed), and a
                 leaderboard written as Markdown + JSON.

Backends
  cli (default)  shells out to the Claude Code CLI (`claude -p`), so it runs on
                 whatever Claude Code is logged into, e.g. a Pro/Max
                 subscription. No API key needed. Default model: sonnet.
  api            Anthropic Python SDK; needs `ant auth login` or
                 ANTHROPIC_API_KEY. Default model: claude-haiku-5-5.

Usage
  python -m flavorlab.generate --season winter --json out/winter.json
  python -m flavorlab.vote out/winter.json                       # Sonnet on your subscription
  python -m flavorlab.vote out/winter.json --model haiku --concurrency 8
  python -m flavorlab.vote out/winter.json --backend api --benchmark "..."
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import statistics
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_MODEL = {"cli": "sonnet", "api": "claude-haiku-5-5"}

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
    "kid at heart": "A 12-year-old's palate in an adult: loves anything that tastes like candy, cereal, "
                    "cookies or ice cream toppings; hates bitter, herby or 'weird'. Scores on: is this fun to eat?",
    "Italian nonna": "A traditional Italian home cook. Respects simple, high-quality ingredients and balance; "
                     "suspicious of overloaded toppings and gimmicks. Scores on: is this honest and well made?",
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


class CliBackend:
    """Runs prompts through `claude -p` (uses the CLI's login, e.g. a Max plan)."""

    def __init__(self, model: str, concurrency: int):
        if not shutil.which("claude"):
            raise SystemExit("`claude` CLI not found; install Claude Code or use --backend api")
        self.model = model
        self.sem = asyncio.Semaphore(concurrency)

    async def ask(self, prompt: str, schema: type[BaseModel], label: str) -> BaseModel:
        cmd = ["claude", "-p", prompt, "--model", self.model, "--output-format", "json",
               "--json-schema", json.dumps(schema.model_json_schema()), "--tools", "", "--max-turns", "3"]
        async with self.sem:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await proc.communicate()
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            raise RuntimeError(f"{label}: CLI returned non-JSON: {err.decode()[:300]}") from None
        if data.get("is_error") or data.get("structured_output") is None:
            raise RuntimeError(f"{label}: CLI error: {data.get('subtype')} {str(data.get('result'))[:300]}")
        return schema.model_validate(data["structured_output"])

    async def close(self):
        pass


class ApiBackend:
    """Anthropic SDK backend (needs `ant auth login` or ANTHROPIC_API_KEY)."""

    def __init__(self, model: str, concurrency: int):
        import anthropic
        self.client = anthropic.AsyncAnthropic()
        self.model = model
        self.sem = asyncio.Semaphore(concurrency)

    async def ask(self, prompt: str, schema: type[BaseModel], label: str) -> BaseModel:
        async with self.sem:
            resp = await self.client.messages.parse(
                model=self.model, max_tokens=16000, output_config={"effort": "low"},
                messages=[{"role": "user", "content": prompt}], output_format=schema,
            )
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"{label}: model declined ({getattr(resp.stop_details, 'category', None)})")
        if resp.stop_reason == "max_tokens":
            raise RuntimeError(f"{label}: ran out of tokens")
        return resp.parsed_output

    async def close(self):
        await self.client.close()


async def write_concepts(backend, cands: list[dict]) -> list[Concept]:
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
    return (await backend.ask(prompt, ConceptList, "chef")).concepts


async def cast_ballot(backend, persona: str, desc: str, concepts: list[Concept], benchmark: str) -> Ballot:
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
    return await backend.ask(prompt, Ballot, persona)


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
        out.append(f"- **Before bake:** {r['before_bake']}\n- **After bake:** {r['after_bake']}")
        if r["pitch"]:
            out.append(f"- *{r['pitch']}*")
        for p, v in r["votes"].items():
            out.append(f"  - {p}: {v['score']} - {v['reason']}")
        out.append("")
    return "\n".join(out)


def load_concepts(path: Path) -> list[Concept]:
    """Read write-ups in the form `N. Name: before bake: ... After bake: ...` (one per line)."""
    import re
    rx = re.compile(r"(\d+)\. (.+?): before bake: (.+?)\. After bake: (.+)$")
    out = []
    for line in path.read_text().splitlines():
        if m := rx.match(line.strip()):
            out.append(Concept(id=int(m[1]), name=m[2], before_bake=m[3],
                               after_bake=m[4].rstrip("."), pitch=""))
    return out


async def run(path: Path, backend_name: str, model: str, concurrency: int, benchmark: str,
              out_dir: Path, concepts_path: Path | None = None) -> Path:
    data = json.loads(path.read_text())
    cands, season = data["candidates"], data.get("season", "season")
    backend = (CliBackend if backend_name == "cli" else ApiBackend)(model, concurrency)
    try:
        concepts = load_concepts(concepts_path) if concepts_path else await write_concepts(backend, cands)
        results = await asyncio.gather(
            *(cast_ballot(backend, p, d, concepts, benchmark) for p, d in PERSONAS.items()),
            return_exceptions=True,
        )
    finally:
        await backend.close()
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
    ap.add_argument("--backend", choices=["cli", "api"], default="cli")
    ap.add_argument("--model", help="default: sonnet (cli) / claude-haiku-5-5 (api)")
    ap.add_argument("--concurrency", type=int, default=6, help="parallel calls")
    ap.add_argument("--benchmark", default=BENCHMARK, help="describe your current best pizza")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--concepts", type=Path, help="skip the chef step and vote on these write-ups")
    args = ap.parse_args()
    model = args.model or DEFAULT_MODEL[args.backend]
    md = asyncio.run(run(args.candidates, args.backend, model, args.concurrency, args.benchmark,
                         args.out, args.concepts))
    print(md.read_text())
    print(f"\nwrote {md}")


if __name__ == "__main__":
    main()
