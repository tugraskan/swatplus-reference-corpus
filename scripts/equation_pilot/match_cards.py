"""Match equations from the papers to the SWAT+ code cards: does the code compute this equation, and where?

For each paper equation (one representative per duplicate cluster):
  1. nemotron-embed ranks the code cards by how close their description and formula are; the candidates are
     the best 3 cards from each of the 6 closest routines, so one routine with many similar lines (a
     calibration routine, say) cannot fill the whole list
  2. gpt-oss:120b reads the paper equation and those cards and says: same, variant, part (the code splits it
     across routines), spread (a balance the model does as many separate updates), none, or unclear; which
     card; whether it is a model equation at all; and whether its right-hand side only adds and subtracts
  3. for a same/variant answer on a card whose formula can be evaluated, gpt-oss writes the paper's
     right-hand side over the card's input names, and numeric.py evaluates both on random inputs. The card's
     formula is the code's own, so only the paper side is written by the model. Plain sums are not tested:
     any "a - b" can be mapped onto any subtraction, so the numbers would agree whatever the meaning.

The card vectors are cached next to the output, so later runs embed only the paper equations.

Usage:
    python scripts/equation_pilot/match_cards.py --top 12 --random 18     # a small trial
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ant  # noqa: E402
import numeric  # noqa: E402
from pilot import GPT_MODEL, ask_json, embed_all, eq_text, read_jsonl, write_jsonl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EQUATIONS = ROOT / "reports" / "equation_collection_recovered" / "equations.jsonl"
CARDS = ROOT / "reports" / "code_cards"
OUT = ROOT / "reports" / "code_matching"
TOP_ROUTINES = 6    # candidates come from this many of the closest routines
PER_ROUTINE = 3     # and at most this many cards from each

SYSTEM = "You compare equations from scientific papers with calculations in the SWAT+ Fortran code. Reply with JSON only."

JUDGE_PROMPT = """A published paper gives this equation:
  computes: {comp}
  LaTeX: {tex}
  variables: {vars}

These are the closest calculations in the SWAT+ {label} Fortran code. Each card is one calculation in one routine,
with the routine's own intermediate values substituted in (array indices dropped; `a__b` is the Fortran `a%b`):
{cands}

Decide:
"same": a card computes the same relationship: the same terms combined the same way with the same exponents;
        constants may differ only by a unit conversion or rounding; symbols and arrangement may differ
"variant": a card computes the same quantity for the same part of the system, but the paper's form,
           coefficients or terms differ
"part": the code splits the paper's equation, and a card holds only part of it (a factor or term is computed
        in another routine and arrives as one input)
"spread": the paper's equation is a summary or balance (for example a water balance over all its terms) that
          a model carries out as many separate updates in different routines, not as one calculation
"none": no card computes this quantity
"unclear": the paper's equation is incomplete or garbled, so it cannot be compared

Also say whether the paper's equation is something a watershed or hydrological model calculates while it
simulates (a process, flux, state, or a model parameter derived from other inputs): "yes", or "no" for
goodness-of-fit statistics, economics, remote-sensing indices, data preparation, optimisation or survey
formulas, and anything else a model run would not calculate.

For "card", name the card whose own computed value (the name on its left-hand side) is the paper's left-hand
quantity, not a later card that only uses that value.

And say whether the paper's right-hand side only adds and subtracts quantities ("plain_sum": "yes"), or also
multiplies, divides, raises to a power or applies a function ("no").

Return {{"label": "same|variant|part|spread|none|unclear", "card": "<card id or null>",
"model_equation": "yes|no", "plain_sum": "yes|no", "reason": "<one sentence>"}}"""

NUMERIC_PROMPT = """A published paper's equation and a SWAT+ code calculation that may be the same.

Paper: computes {comp}
  {tex}
  variables: {vars}

Code (card {card_id}, routine {routine}), exactly as the code computes it:
  {target} = {expr}
  inputs: {inputs}

Write the paper's right-hand side as a Python expression for the same quantity. Use the code's input name for
every input the two share (if the paper's CN is the code's cnday, write cnday). A paper input with no code
counterpart gets a name of its own. Keep the paper's own constants: do not convert units. Different constants
are not a reason to refuse: if the paper's form uses other constants (inches where the code uses mm, say),
write it with the paper's constants, and the comparison will report the constant factor. A paper quantity
that the code computes inside its expression may be written out with its standard definition; say so in the
note. Use only numbers, names, + - * / **, parentheses and exp, log, log10, sqrt, sin, cos, tan, abs, min,
max, pi.

Never take a number from the code for a coefficient the paper leaves as a symbol (like a or b): if the paper
gives no value for a coefficient, set "comparable" to false. Map each paper symbol on its own; never merge
several paper symbols or terms into one code input. If the paper's left-hand quantity is not the code's, or
it cannot be written this way, set "comparable" to false.

Return {{"comparable": true|false, "p": "<expression>", "mapping": {{"<paper symbol>": "<code input name>"}},
"note": "<one sentence>"}}"""


def card_text(c: dict) -> str:
    t = c.get("target_described") if isinstance(c.get("target_described"), dict) else {}
    ins = "; ".join(f"{i.get('py')}: {i.get('meaning')}" for i in c.get("inputs_described") or [] if isinstance(i, dict))
    return (f"{t.get('meaning') or c['target']}: {c.get('description') or ''} "
            f"{c['target_info']['name']} = {(c.get('expression') or '')[:1500]}" + (f" (where {ins})" if ins else ""))


def card_block(c: dict) -> str:
    ins = "; ".join(f"{i['py']} = {d}" for i in c["inputs"]
                    for d in [next((x.get("meaning") for x in c.get("inputs_described") or []
                                    if isinstance(x, dict) and x.get("py") == i["py"]), None) or i.get("meaning") or "?"])
    expr = c.get("expression") or "(not converted)"
    step = " (a working step that later lines of the routine use)" if c.get("card_type") == "step" else ""
    return (f"[{c['card_id']}] routine {c['routine']}{step}: {c.get('description') or ''}\n"
            f"    {c['target_info']['name']} = {expr[:700]}{' ...' if len(expr) > 700 else ''}\n"
            f"    inputs: {ins or 'none'}")


def var_text(e: dict) -> str:
    return "; ".join(f"{v.get('symbol')} = {v.get('meaning')}" + (f" [{v['units']}]" if v.get("units") else "")
                     for v in e["variables"] if isinstance(v, dict)) or "not defined"


def is_true(x) -> bool:
    return x is True or str(x).lower() == "true"


def representatives() -> tuple[dict, dict]:
    """One equation per cluster (the most readable, best-sourced, best-described), and each cluster's papers."""
    reps, papers = {}, defaultdict(set)
    key = lambda e: (is_true(e.get("readable")), e.get("source") == "image+text", len(e.get("variables") or []))
    with EQUATIONS.open(encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            c = e["cluster"]
            papers[c].add(e["work_id"])
            if c not in reps or key(e) > key(reps[c]):
                reps[c] = e
    return reps, papers


def card_vectors(cards: list[dict], label: str) -> np.ndarray:
    path = OUT / f"card_vectors_{label}.npy"
    ids_path = OUT / f"card_vectors_{label}.ids.json"
    ids = [c["card_id"] for c in cards]
    if path.exists() and ids_path.exists() and json.loads(ids_path.read_text()) == ids:
        return np.load(path)
    vec = embed_all([card_text(c) for c in cards], marker="passage: ")
    np.save(path, vec)
    ids_path.write_text(json.dumps(ids))
    return vec


def judge(e: dict, cands: list[dict], label: str) -> dict:
    d = ask_json(ant.GPT_OSS, GPT_MODEL, JUDGE_PROMPT.format(
        comp=e["computes"], tex=e["latex"], vars=var_text(e), label=label,
        cands="\n".join(card_block(c) for c in cands)), SYSTEM)
    if not d:
        return {"label": "judge_failed"}
    card = str(d.get("card")).strip("[] ") if d.get("card") else None
    ids = [c["card_id"] for c in cands]
    if card and card not in ids:
        # The judge sometimes names only the routine ("sq_daycn"): take that routine's first candidate.
        card = next((i for i in ids if i.split(":")[0] == card.split(":")[0]), card)
    return {"label": d.get("label"), "card": card, "model_equation": d.get("model_equation"),
            "plain_sum": d.get("plain_sum"), "reason": d.get("reason")}


def candidates(order: np.ndarray, cards: list[dict]) -> list[int]:
    """The best PER_ROUTINE cards from each of the TOP_ROUTINES closest routines, in similarity order."""
    picked, count = [], Counter()
    for k in order:
        r = cards[k]["routine"]
        if (r in count or len(count) < TOP_ROUTINES) and count[r] < PER_ROUTINE:
            count[r] += 1
            picked.append(int(k))
            if len(count) == TOP_ROUTINES and all(v == PER_ROUTINE for v in count.values()):
                break
    return picked


def numeric_check(e: dict, c: dict) -> dict:
    if not c.get("evaluable"):
        return {"result": "not_evaluable", "note": "the card's formula calls a SWAT+ function or does not evaluate"}
    ins = "; ".join(f"{i['py']} = {i.get('meaning') or '?'}" for i in c["inputs"])
    d = ask_json(ant.GPT_OSS, GPT_MODEL, NUMERIC_PROMPT.format(
        comp=e["computes"], tex=e["latex"], vars=var_text(e), card_id=c["card_id"], routine=c["routine"],
        target=c["target_info"]["name"], expr=c["expression"], inputs=ins), SYSTEM)
    if not d:
        return {"result": "judge_failed"}
    if not d.get("comparable"):
        return {"result": "not_comparable", "note": d.get("note")}
    p = str(d.get("p"))
    forced = forced_mapping(d.get("mapping"))
    if forced:
        # The numbers would agree only because the model filled the paper's side from the code's.
        return {"result": "mapped_by_construction", "p": p, "mapping": d.get("mapping"),
                "note": f"paper symbols mapped onto code numbers or merged: {', '.join(forced)}"}
    names = sorted({i["py"] for i in c["inputs"]} | {n for n in _names(p)})
    try:
        res = numeric.compare(p, c["expression"], names)
    except Exception as ex:   # a malformed expression from the model
        res = {"result": "error", "note": str(ex)[:200]}
    res["class"] = numeric.classify(res)
    return res | {"p": p, "mapping": d.get("mapping"), "note": d.get("note")}


NUMBER = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")
MERGED = re.compile(r"[*/+]|\s-\s|\)\s*\(")


def forced_mapping(mapping) -> list[str]:
    """Paper symbols the model set to a bare code number, or several paper symbols merged into one entry."""
    if not isinstance(mapping, dict):
        return []
    return [str(k) for k, v in mapping.items()
            if NUMBER.fullmatch(str(v).strip()) or MERGED.search(str(k))]


def _names(expr: str) -> set[str]:
    import ast
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return set()
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - set(numeric.FUNCS) - set(numeric.CONSTS)


def verdict(j: dict, num: dict | None) -> str:
    """Final word from the judge's label and the numbers."""
    lab, cls = j.get("label"), (num or {}).get("class") or (num or {}).get("result")
    if cls in ("identical", "near_identical"):
        return "in code: numbers agree"
    if cls == "proportional":
        f = num.get("factor")
        inv = f" = 1/{1 / f:.4g}" if isinstance(f, (int, float)) and 0 < abs(f) < 1 else ""
        return f"in code: same form, factor {f}{inv} (units?)"
    if lab == "same" and cls == "different":
        return "check: judge says same, numbers differ"
    if lab in ("same", "variant", "part", "spread"):
        return {"same": "in code (judge only)", "variant": "variant in code", "part": "part in code",
                "spread": "spread through the code"}[lab]
    if lab == "none":
        return "not a model equation" if str(j.get("model_equation")).lower() == "no" else "missing from code"
    return {"unclear": "unclear paper equation"}.get(lab, str(lab))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default="62.0.1")
    ap.add_argument("--top", type=int, default=12, help="the clusters found in the most papers")
    ap.add_argument("--random", type=int, default=18, help="a seeded random sample of the other clusters")
    ap.add_argument("--seed", type=int, default=20261110)
    ap.add_argument("--workers", type=int, default=2, help="concurrent gpt-oss requests")
    ap.add_argument("--name", default="trial")
    ap.add_argument("--previous", default=None, help="an earlier run's --name, shown as a 'before' column")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    cards = read_jsonl(CARDS / f"cards_described_{args.label}.jsonl")
    by_id = {c["card_id"]: c for c in cards}
    cvec = card_vectors(cards, args.label)
    print(f"[{time.strftime('%H:%M:%S')}] {len(cards)} card vectors ready", flush=True)

    reps, papers = representatives()
    usable = [c for c, e in reps.items() if e.get("kind") != "statistic" and is_true(e.get("model_relevant"))
              and is_true(e.get("readable"))]
    usable.sort(key=lambda c: (-len(papers[c]), str(c)))
    top = usable[:args.top]
    rest = usable[args.top:]
    pick = top + random.Random(args.seed).sample(rest, min(args.random, len(rest)))
    print(f"[{time.strftime('%H:%M:%S')}] {len(reps)} clusters, {len(usable)} model-relevant and readable; "
          f"trying {len(pick)}", flush=True)

    qvec = embed_all([eq_text(reps[c]) for c in pick], marker="query: ")

    def one(i_c):
        i, c = i_c
        e = reps[c]
        sims = cvec @ qvec[i]
        top_idx = candidates(np.argsort(-sims), cards)
        cands = [cards[k] for k in top_idx]
        j = judge(e, cands, args.label)
        num = None
        if j.get("label") in ("same", "variant") and j.get("card") in by_id:
            chosen = by_id[j["card"]]
            if str(j.get("plain_sum")).lower() == "yes" or chosen.get("trigger") == "adding":
                num = {"result": "plain_sum", "note": "only adds and subtracts: the numbers cannot tell it apart"}
            else:
                num = numeric_check(e, chosen)
        return {"cluster": c, "group": "top" if c in top else "random", "papers": len(papers[c]),
                "computes": e["computes"], "latex": e["latex"], "kind": e.get("kind"),
                "example": f"{e['work_id']} p{e['page']}: {e.get('title')}",
                "candidates": [(cards[k]["card_id"], round(float(sims[k]), 3)) for k in top_idx],
                "judge": j, "numeric": num, "verdict": verdict(j, num)}

    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(one, enumerate(pick)))
    write_jsonl(OUT / f"{args.name}_{args.label}.jsonl", rows)

    lines = [f"# Paper equations vs SWAT+ {args.label} code cards: {args.name}", "",
             f"{len(rows)} equation clusters ({args.top} found in the most papers, {args.random} random); "
             f"candidates: the best {PER_ROUTINE} cards from each of the {TOP_ROUTINES} closest routines; "
             f"{round(time.time() - t0)} s.", "",
             "## Verdicts", ""]
    lines += [f"- {k}: {v}" for k, v in Counter(r["verdict"] for r in rows).most_common()]
    before = {}
    if args.previous and (OUT / f"{args.previous}_{args.label}.jsonl").exists():
        before = {str(r["cluster"]): r["verdict"] for r in read_jsonl(OUT / f"{args.previous}_{args.label}.jsonl")}
    lines += ["", "## Each equation", "",
              "| group | papers | computes | paper LaTeX | verdict | " + ("before | " if before else "") +
              "card | model eq.? | judge's reason | numbers |",
              "|---|---|---|---|---|" + ("---|" if before else "") + "---|---|---|---|"]
    cell = lambda s: str(s or "").replace("|", "\\|").replace("\n", " ")
    for r in rows:
        n = r["numeric"] or {}
        nums = n.get("class") or n.get("result") or ""
        if n.get("p"):
            nums += f": paper as `{cell(n['p'])[:160]}`"
        lines.append(f"| {r['group']} | {r['papers']} | {cell(r['computes'])[:60]} | ${cell(r['latex'])[:140]}$ | "
                     f"{r['verdict']} | " + (f"{before.get(str(r['cluster']), '')} | " if before else "") +
                     f"{r['judge'].get('card') or ''} | {r['judge'].get('model_equation') or ''} | "
                     f"{cell(r['judge'].get('reason'))[:200]} | {nums} |")
    (OUT / f"{args.name}_{args.label}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12 + len(Counter(r['verdict'] for r in rows))]))


if __name__ == "__main__":
    main()
