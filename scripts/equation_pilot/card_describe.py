"""Plain descriptions for the code cards, written by ANT's models, and LaTeX made mechanically.

For each card from code_cards.py:
  - LaTeX of its combined expression is built from the Python syntax tree, with no model, so the formula shown
    is exactly the code's (Fortran names kept, `a%b` shown as written)
  - gemma4:26b (thinking off) reads the routine's header comment, the source lines of the card and its chain,
    and the declaration notes, and returns: a plain description, what the computed value and each input mean,
    their units, a process topic, a kind (process equation, unit conversion, bookkeeping, other), a guess at
    the published method when the form is unmistakable, and its confidence
  - a card gemma cannot answer in valid JSON goes to gpt-oss:120b
The model sees no docs, so the code side stays independent of the GitBook pages it will be checked against.

Replies are appended to descriptions_<label>.jsonl as they arrive, so a stopped run resumes where it was.
The merged cards (card fields + description + LaTeX) are written to cards_described_<label>.jsonl / .csv.

Needs the SSH tunnel to ANT's model servers (`ssh -N ant-models`), which the person starts.

Usage:
    python scripts/equation_pilot/card_describe.py --limit 20      # the first 20 cards not yet described
    python scripts/equation_pilot/card_describe.py                  # all remaining cards
    python scripts/equation_pilot/card_describe.py --merge-only     # rebuild the merged files only
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ant  # noqa: E402
from pilot import GEMMA_MODEL, GPT_MODEL, Appender, ask_json, read_jsonl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CARDS = ROOT / "reports" / "code_cards"
TAMANDUA = ROOT / ".swatref" / "tamandua-0.5"
SOURCE = ROOT / "external" / "swatplus-release_62_0_1" / "src"

KINDS = ("process_equation", "unit_conversion", "bookkeeping", "other")
SPAN_LINES = 45          # show the whole stretch of code when the chain fits in this many lines
EXPR_CHARS = 1500        # longest combined expression put in a prompt


# ---------------------------------------------------------------- LaTeX, mechanically

def tex_name(name: str) -> str:
    return r"\mathrm{" + name.replace("_", r"\_").replace("%", r"\%") + "}"


def tex_number(v) -> str:
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    s = repr(v)
    if "e" in s:
        mant, exp = s.split("e")
        return mant + r" \times 10^{" + str(int(exp)) + "}"
    return s


FUNC_TEX = {"exp": r"\exp", "log": r"\ln", "log10": r"\log_{10}", "sin": r"\sin", "cos": r"\cos",
            "tan": r"\tan", "asin": r"\arcsin", "acos": r"\arccos", "atan": r"\arctan", "tanh": r"\tanh",
            "max": r"\max", "min": r"\min"}


class Unsupported(Exception):
    pass


def to_latex(expr: str, names: dict[str, str]) -> str:
    """LaTeX for a Python expression made by code_cards.to_py; names maps Python names to Fortran names."""
    prec = {ast.Add: 1, ast.Sub: 1, ast.Mult: 2, ast.Div: 2, ast.Pow: 4}

    def level(n) -> int:
        if isinstance(n, ast.BinOp):
            return 2 if isinstance(n.op, ast.Div) else prec.get(type(n.op), 0)   # \frac needs no brackets
        if isinstance(n, ast.UnaryOp):
            return 3
        return 5

    def wrap(n, need: int) -> str:
        s = t(n)
        return r"\left(" + s + r"\right)" if level(n) < need else s

    def t(n) -> str:
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                return tex_number(n.value)
            raise Unsupported("constant")
        if isinstance(n, ast.Name):
            if n.id == "STRING":
                return r"\text{(text)}"
            if n.id == "pi":
                return r"\pi"
            return tex_name(names.get(n.id) or n.id.removeprefix("v_").replace("__", "%"))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return ("-" if isinstance(n.op, ast.USub) else "+") + wrap(n.operand, 3)
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Div):
                return r"\frac{" + t(n.left) + "}{" + t(n.right) + "}"
            if isinstance(n.op, ast.Pow):
                return "{" + wrap(n.left, 5) + "}^{" + t(n.right) + "}"
            if isinstance(n.op, ast.Mult):
                return wrap(n.left, 2) + r" \cdot " + wrap(n.right, 2)
            if isinstance(n.op, ast.Add):
                return t(n.left) + " + " + t(n.right)
            if isinstance(n.op, ast.Sub):
                return t(n.left) + " - " + wrap(n.right, 2)
            raise Unsupported(type(n.op).__name__)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            f, args = n.func.id, [t(a) for a in n.args]
            if f == "sqrt" and len(args) == 1:
                return r"\sqrt{" + args[0] + "}"
            if f == "abs" and len(args) == 1:
                return r"\left|" + args[0] + r"\right|"
            head = FUNC_TEX.get(f) or (r"\operatorname{" + f.removeprefix("fn_").replace("_", r"\_") + "}")
            return head + r"\left(" + ", ".join(args) + r"\right)"
        raise Unsupported(type(n).__name__)

    return t(ast.parse(expr, mode="eval").body)


def card_latex(card: dict) -> tuple[str | None, str | None]:
    """(LaTeX, problem): the card's target = its combined expression."""
    if not card.get("expression") or card.get("too_long"):
        return None, "no expression" if not card.get("expression") else "expression too long"
    names = {i["py"]: i["name"] for i in card["inputs"]}
    try:
        return tex_name(card["target_info"]["name"]) + " = " + to_latex(card["expression"], names), None
    except (Unsupported, SyntaxError) as e:
        return None, f"cannot convert: {e}"


# ---------------------------------------------------------------- source context

class Source:
    """Source lines of the SWAT+ checkout the facts were built from, and each routine's header comment."""

    def __init__(self, src: Path, facts_path: Path):
        self.src, self.files = src, {}
        facts = json.loads(facts_path.read_text(encoding="utf-8"))
        self.start = {}
        for p in facts["procedures"]:
            m = re.search(r":(\d+)-(\d+)$", p.get("location") or "")
            if m:
                self.start[p["name"].lower()] = (int(m.group(1)), int(m.group(2)))

    def lines(self, file: str) -> list[str]:
        if file not in self.files:
            path = self.src / file
            self.files[file] = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []
        return self.files[file]

    def purpose(self, routine: str, file: str) -> str:
        lines = self.lines(file)
        a, b = self.start.get(routine, (1, len(lines)))
        body = lines[a - 1:b]
        out, on = [], False
        for ln in body[:120]:
            s = ln.strip()
            if "PURPOSE" in s and "~" in s:
                on = True
                continue
            if on:
                if not s.startswith("!") or "~ ~" in s:
                    break
                out.append(s.lstrip("!").strip())
        if not out:   # no PURPOSE block: the comment lines right after the routine statement
            for ln in body[1:15]:
                s = ln.strip()
                if s.startswith("!"):
                    out.append(s.lstrip("!").strip())
                elif s and out:
                    break
        return " ".join(x for x in out if x)[:800]

    def statement_end(self, lines: list[str], line: int) -> int:
        end = line
        while end <= len(lines) and re.search(r"&\s*(!.*)?$", lines[end - 1]):
            end += 1
        return end

    def excerpt(self, card: dict) -> str:
        lines = self.lines(card["file"])
        if not lines:
            return "(source file not found)"
        chain = [int(c.split(":", 1)[0]) for c in card["chain"]]
        own = range(card["line"], self.statement_end(lines, card["line"]) + 1)
        first = min([*chain, card["line"]])
        lo_routine = self.start.get(card["routine"], (1, 0))[0]
        if own[-1] - first <= SPAN_LINES:
            ranges = [(max(lo_routine, first - 3), min(len(lines), own[-1] + 1))]
        else:
            ranges = []
            for ln in sorted(chain):
                ranges.append((max(lo_routine, ln - 2), self.statement_end(lines, ln)))
            ranges.append((max(lo_routine, card["line"] - 2), own[-1]))
            merged = []
            for a, b in sorted(ranges):
                if merged and a <= merged[-1][1] + 1:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], b))
                else:
                    merged.append((a, b))
            ranges = merged
        out = []
        for k, (a, b) in enumerate(ranges):
            if k:
                out.append("      ...")
            for n in range(a, b + 1):
                mark = ">>" if n in own else "  "
                out.append(f"{mark}{n:5d} | {lines[n - 1].rstrip()}")
        return "\n".join(out)


# ---------------------------------------------------------------- the model's part

SYSTEM = ("You explain calculations in the Fortran code of SWAT+, a watershed model, to hydrologists. "
          "Reply with one JSON object only.")

PROMPT = """Routine `{routine}` in {file} (SWAT+ {label}).
Routine purpose, from its header comment: {purpose}

Source lines (the calculation this card is about is marked >>):
{excerpt}

The value calculated is `{target}`. Declaration note: {target_note}{step_note}
The same calculation with the routine's working values substituted in (Python syntax; array indices dropped;
`a__b` is the Fortran `a%b`):
    {target} = {expression}

Inputs of that substituted form, with declaration notes from the code (a note may be missing, wrong, or have
its meaning and units in swapped places):
{inputs}

Return this JSON:
{{
 "description": "one or two plain sentences: what is calculated and how, in physical terms",
 "target": {{"meaning": "what the calculated value is", "units": "its units, or null"}},
 "inputs": [{{"py": "the input's name exactly as listed above", "meaning": "...", "units": "... or null"}}],
 "process": "short topic, e.g. surface runoff, infiltration, evapotranspiration, snow, soil water, groundwater, erosion and sediment, nitrogen, phosphorus, carbon, plant growth, management, reservoir, wetland, channel routing, water allocation, salt, constituents, pesticide, bacteria, weather, unit conversion",
 "kind": "process_equation | unit_conversion | bookkeeping | other",
 "method_guess": "the published method only if the form is unmistakable (e.g. SCS curve number, Hargreaves, Penman-Monteith, MUSLE, Manning), else null",
 "confidence": "high | medium | low"
}}
Kinds: process_equation = an equation describing a physical, chemical or biological process, empirical ones
included; unit_conversion = only changes units or scales by area, time or a fixed factor; bookkeeping = sums,
running totals, averages, shares of a total, mass-balance updates, counters; other = anything else.
List every input above once. Give units in the code's own terms (mm, kg/ha, m3/s ...). When a meaning is not
clear from the code, say so rather than guess."""


def note(info: dict) -> str:
    parts = [f'"{info["meaning"]}"' if info.get("meaning") else "none", f'units note "{info["units"]}"' if info.get("units") else ""]
    return ", ".join(p for p in parts if p)


def build_prompt(card: dict, src: Source, label: str) -> str:
    expr = card["expression"] or "(could not be converted)"
    if len(expr) > EXPR_CHARS:
        expr = expr[:EXPR_CHARS] + " ...(cut)"
    inputs = "\n".join(f"- {i['py']}  (Fortran {i['name']}): {note(i)}" for i in card["inputs"]) or "- (none)"
    return PROMPT.format(routine=card["routine"], file=card["file"], label=label,
                         purpose=src.purpose(card["routine"], card["file"]) or "(none)",
                         excerpt=src.excerpt(card), target=card["target_info"]["name"],
                         target_note=note(card["target_info"]), expression=expr, inputs=inputs,
                         step_note=(f"\nIt is a working value of the routine, used by later lines "
                                    f"{', '.join(map(str, card['used_by_lines'][:8]))}."
                                    if card.get("card_type") == "step" else ""))


def check(card: dict, ans: dict) -> list[str]:
    """Problems with a reply that are worth a flag (not a retry)."""
    problems = []
    if not isinstance(ans.get("description"), str) or not ans["description"].strip():
        problems.append("no description")
    if ans.get("kind") not in KINDS:
        problems.append(f"kind not one of the four: {ans.get('kind')!r}")
    if ans.get("confidence") not in ("high", "medium", "low"):
        problems.append(f"confidence not high/medium/low: {ans.get('confidence')!r}")
    want = {i["py"] for i in card["inputs"]}
    got = {i.get("py") for i in ans.get("inputs") or [] if isinstance(i, dict)}
    if want - got:
        problems.append("inputs not described: " + ", ".join(sorted(want - got)))
    if got - want:
        problems.append("inputs not in the card: " + ", ".join(sorted(str(x) for x in got - want)))
    return problems


def describe(card: dict, src: Source, label: str) -> dict:
    prompt = build_prompt(card, src, label)
    t0 = time.time()
    row = {"card_id": card["card_id"], "prompt_chars": len(prompt)}
    for base, model, effort, tokens in ((ant.GEMMA, GEMMA_MODEL, "none", 3000), (ant.GPT_OSS, GPT_MODEL, "low", 6000)):
        ans = ask_json(base, model, prompt, SYSTEM, max_tokens=tokens, reasoning_effort=effort)
        if isinstance(ans, dict) and isinstance(ans.get("description"), str):
            return row | {"model": model, "seconds": round(time.time() - t0, 1), "answer": ans,
                          "flags": check(card, ans)}
    return row | {"error": "no valid JSON from either model", "seconds": round(time.time() - t0, 1)}


# ---------------------------------------------------------------- merged outputs

def merge(cards: list[dict], label: str) -> dict:
    got = {}
    for r in read_jsonl(CARDS / f"descriptions_{label}.jsonl"):
        if not r.get("error"):
            got[r["card_id"]] = r          # a later row for the same card replaces an earlier one
    merged = []
    for c in cards:
        latex, latex_problem = card_latex(c)
        r = got.get(c["card_id"])
        a = (r or {}).get("answer") or {}
        merged.append(c | {
            "latex": latex, "latex_problem": latex_problem,
            "described_by": (r or {}).get("model"),
            "description": a.get("description"),
            "target_described": a.get("target"),
            "inputs_described": a.get("inputs"),
            "process": a.get("process"), "kind": a.get("kind"),
            "method_guess": a.get("method_guess"), "confidence": a.get("confidence"),
            "description_flags": (r or {}).get("flags"),
        })
    with (CARDS / f"cards_described_{label}.jsonl").open("w", encoding="utf-8") as f:
        for m in merged:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    cols = ["card_id", "routine", "line", "card_type", "trigger", "target", "description", "target_meaning",
            "target_units", "process",
            "kind", "method_guess", "confidence", "latex", "statement", "inputs_described", "described_by",
            "description_flags", "docs_equations_near_line"]
    with (CARDS / f"cards_described_{label}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for m in merged:
            td = m["target_described"] if isinstance(m["target_described"], dict) else {}
            w.writerow([m["card_id"], m["routine"], m["line"], m.get("card_type"), m.get("trigger"), m["target"],
                        m["description"], td.get("meaning"),
                        td.get("units"), m["process"], m["kind"], m["method_guess"], m["confidence"], m["latex"],
                        m["statement"],
                        "; ".join(f"{i.get('py')} = {i.get('meaning')}" + (f" [{i['units']}]" if i.get("units") else "")
                                  for i in (m["inputs_described"] or []) if isinstance(i, dict)),
                        m["described_by"], "; ".join(m["description_flags"] or []),
                        "; ".join(m["docs_equations_near_line"])])
    done = [m for m in merged if m["description"]]
    return {"cards": len(merged), "described": len(done),
            "by_model": Counter(m["described_by"] for m in done),
            "kind": Counter(m["kind"] for m in done), "confidence": Counter(m["confidence"] for m in done),
            "flagged": sum(bool(m["description_flags"]) for m in done),
            "method_guess": Counter(m["method_guess"] for m in done if m["method_guess"]),
            "latex_ok": sum(bool(m["latex"]) for m in merged),
            "latex_problems": Counter((m["latex_problem"] or "").split(":")[0] for m in merged if m["latex_problem"])}


def write_summary(s: dict, label: str, failed: int) -> None:
    lines = [f"# Code card descriptions: SWAT+ {label}", "",
             f"- Cards: {s['cards']}; described: {s['described']}; no valid reply from either model: {failed}",
             f"- Described by: " + ", ".join(f"{k} {v}" for k, v in s["by_model"].most_common()),
             f"- Kind: " + ", ".join(f"{k} {v}" for k, v in s["kind"].most_common()),
             f"- Confidence: " + ", ".join(f"{k} {v}" for k, v in s["confidence"].most_common()),
             f"- Replies with a flag (an input left out or added, a kind outside the four): {s['flagged']}",
             f"- LaTeX made for {s['latex_ok']} cards; not made: " +
             (", ".join(f"{k} {v}" for k, v in s["latex_problems"].most_common()) or "none"), "",
             "## Published methods the model named (a guess from the form of the code, not checked)", ""]
    lines += [f"- {k}: {v}" for k, v in s["method_guess"].most_common(60)]
    (CARDS / f"descriptions_summary_{label}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default="62.0.1")
    ap.add_argument("--facts", type=Path, default=TAMANDUA / "swatplus-62.0.1-facts.json")
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--limit", type=int, default=None, help="describe at most this many cards not yet described")
    ap.add_argument("--only", default=None, help="comma-separated card ids to describe (e.g. sq_daycn:40)")
    ap.add_argument("--workers", type=int, default=4, help="concurrent model requests")
    ap.add_argument("--merge-only", action="store_true")
    args = ap.parse_args()

    cards = read_jsonl(CARDS / f"cards_{args.label}.jsonl")
    out_path = CARDS / f"descriptions_{args.label}.jsonl"
    if not args.merge_only:
        src = Source(args.source, args.facts)
        done = {r["card_id"] for r in read_jsonl(out_path) if not r.get("error")}
        only = set(args.only.split(",")) if args.only else None
        todo = [c for c in cards if c["card_id"] not in done and (only is None or c["card_id"] in only)][:args.limit]
        print(f"[{time.strftime('%H:%M:%S')}] {len(done)} cards already described; describing {len(todo)}", flush=True)
        out = Appender(out_path)
        t0, n, failed = time.time(), 0, 0
        with ThreadPoolExecutor(args.workers) as pool:
            for fut in as_completed([pool.submit(describe, c, src, args.label) for c in todo]):
                row = fut.result()
                out.add(row)
                n += 1
                failed += bool(row.get("error"))
                if n % 50 == 0 or n == len(todo):
                    rate = n / max(time.time() - t0, 1) * 60
                    print(f"[{time.strftime('%H:%M:%S')}] {n}/{len(todo)} ({rate:.1f}/min, {failed} failed)", flush=True)
    failed = len({r["card_id"] for r in read_jsonl(out_path) if r.get("error")}
                 - {r["card_id"] for r in read_jsonl(out_path) if not r.get("error")})
    s = merge(cards, args.label)
    write_summary(s, args.label, failed)
    print((CARDS / f"descriptions_summary_{args.label}.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
