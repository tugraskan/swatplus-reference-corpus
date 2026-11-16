"""Code cards: one card per quantity the SWAT+ code calculates, so equations from the papers can be matched
against what the code actually does, not only against the (out of date) docs.

Built from Tamandua's facts for one SWAT+ version, with no AI:
  - every assignment whose right-hand side does arithmetic (*, /, **, exp, log, sqrt, trig), or adds and
    subtracts two or more values (water balances, increments), outside routines that only read, write, print,
    allocate, or combine whole output records
  - a "result" card is anchored on a value that leaves the routine's own working: a module, argument or
    derived-type value, or a local that no later statement in the routine uses
  - a "step" card is a working value that a later statement uses (r2 = 25400/CN - 254 in sq_daycn): papers often
    publish such a step as its own equation
  - it carries the earlier statements in the same routine that feed it, and that chain substituted into
    one expression which numeric.py can evaluate (Fortran names become Python names: `soil(j)%phys(ly)%bd`
    becomes `soil__phys__bd`; array indices are dropped)
  - names get their declared meaning and units where Tamandua has them, and the routine's GitBook
    equations from the doc-builder map (that map was built on 62.0.0 line numbers)

Usage:
    python scripts/equation_pilot/code_cards.py                      # SWAT+ 62.0.1 facts
    python scripts/equation_pilot/code_cards.py --facts F --rhs R --label NAME
"""

from __future__ import annotations

import argparse
import ast
import copy
import csv
import json
import keyword
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numeric  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TAMANDUA = ROOT / ".swatref" / "tamandua-0.5"
EQ_MAP = Path.home() / "swatplus-doc-builder" / "overlays" / "equation_map.json"

MATH = re.compile(r"\*|/|\b(d?exp|a?log10|a?log|d?log|d?sqrt|sin|cos|tan|asin|acos|atan|tanh)\s*\(", re.I)
SKIP_TOKENS = {"output", "out", "header", "write", "print", "allo", "alloc", "allocate", "dealloc", "readcio"}

# Fortran intrinsics and what numeric.py calls them; "" drops a type conversion such as real(x).
FUNCS = {"exp": "exp", "dexp": "exp", "log": "log", "alog": "log", "dlog": "log", "log10": "log10",
         "alog10": "log10", "sqrt": "sqrt", "dsqrt": "sqrt", "abs": "abs", "dabs": "abs", "sin": "sin",
         "cos": "cos", "tan": "tan", "asin": "asin", "acos": "acos", "atan": "atan", "tanh": "tanh",
         "max": "max", "amax1": "max", "dmax1": "max", "min": "min", "amin1": "min", "dmin1": "min",
         "real": "", "float": "", "dble": "", "sngl": ""}
MAX_DEPTH = 12
MAX_CHARS = 4000


def skip_routine(name: str) -> bool:
    """Routines that only read, write, print or allocate."""
    for tok in name.lower().split("_"):
        if tok in SKIP_TOKENS or tok.startswith("read") or tok.endswith("output"):
            return True
    return False


OPERATOR = re.compile(r"^(hruout|hydout)_|_(add|add1|add2|subtract|div|mult|ave|const|conv)$")


def operator_routine(name: str) -> bool:
    """Routines that only add, subtract, scale or average whole output records (ch_add, hruout_waterbal_mult,
    hydout_div_const ...): bookkeeping between objects, not science. gwflow_* are real processes
    (gwflow_canal_div is a canal diversion) and are kept."""
    n = name.lower()
    return bool(OPERATOR.search(n)) and not n.startswith("gwflow_")


def split_assignment(raw: str) -> tuple[str, str] | None:
    """`target = rhs`, splitting at the first top-level `=` (not ==, /=, <=, >= or =>)."""
    depth = 0
    for i, ch in enumerate(raw):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "=" and depth == 0:
            if raw[i + 1:i + 2] in ("=", ">") or raw[i - 1:i] in ("=", "/", "<", ">"):
                return None
            return raw[:i].strip(), raw[i + 1:].replace("&", " ").strip()
    return None


NUMBER = re.compile(r"(\d+\.\d*|\.\d+|\d+)([ed][+-]?\d+)?(_\w+)?")
IDENT = re.compile(r"[a-z_]\w*")


def py_name(fortran_name: str) -> str:
    n = fortran_name.lower()
    return f"v_{n}" if keyword.iskeyword(n) or n in numeric.FUNCS or n in numeric.CONSTS else n


def to_py(rhs: str, user_functions: set[str]) -> tuple[str, set[str]]:
    """A Fortran right-hand side as a Python expression; also the user functions it calls."""
    s, out, calls, i = rhs.lower(), [], set(), 0
    while i < len(s):
        ch = s[i]
        if ch in "'\"":
            j = s.find(ch, i + 1)
            out.append("STRING")
            i = len(s) if j < 0 else j + 1
            continue
        m = NUMBER.match(s, i)
        if m and (ch.isdigit() or (ch == "." and i + 1 < len(s) and s[i + 1].isdigit())) \
                and not (i and (s[i - 1].isalnum() or s[i - 1] == "_")):
            out.append(m.group(1) + (m.group(2) or "").replace("d", "e"))
            i = m.end()
            continue
        m = IDENT.match(s, i)
        if m and not (i and (s[i - 1].isalnum() or s[i - 1] == "_")):
            parts, i = [m.group(0)], m.end()
            while True:
                j = i
                while j < len(s) and s[j] == " ":
                    j += 1
                if j < len(s) and s[j] == "(" and len(parts) == 1 and (parts[0] in FUNCS or parts[0] in user_functions):
                    break                                   # a function call: its arguments convert as we go
                if j < len(s) and s[j] == "(":                # an array index: drop it
                    depth, j = 0, j
                    while j < len(s):
                        depth += {"(": 1, ")": -1}.get(s[j], 0)
                        j += 1
                        if depth == 0:
                            break
                    i = j
                    continue
                if j < len(s) and s[j] == "%":
                    m2 = IDENT.match(s, j + 1)
                    if m2:
                        parts.append(m2.group(0))
                        i = m2.end()
                        continue
                break
            if len(parts) == 1 and parts[0] in FUNCS:
                out.append(FUNCS[parts[0]])
            elif len(parts) == 1 and parts[0] in user_functions:
                calls.add(parts[0])
                out.append("fn_" + parts[0])
            else:
                out.append(py_name("__".join(parts)))
            continue
        out.append(ch)
        i += 1
    return "".join(out), calls


def parse_expr(expr: str) -> ast.AST | None:
    try:
        return ast.parse(expr, mode="eval").body
    except SyntaxError:
        return None


def names_in(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} - set(numeric.FUNCS) - set(numeric.CONSTS)


def evaluable(expr: str, inputs: list[str]) -> bool:
    rng = random.Random(0)
    for _ in range(8):
        try:
            v = numeric.evaluate(expr, {k: rng.uniform(0.5, 2.0) for k in inputs})
        except (ValueError, ZeroDivisionError, OverflowError, TypeError, SyntaxError):
            continue
        if math.isfinite(v):
            return True
    return False


class Facts:
    """Lookups into Tamandua's facts: declarations, types, loops and the GitBook map."""

    def __init__(self, facts: dict):
        self.procs = {p["name"].lower(): p for p in facts["procedures"]}
        self.functions = {n for n, p in self.procs.items() if p.get("kind") == "function"}
        self.modvars = defaultdict(list)
        for v in facts["module_variables"]:
            self.modvars[v["name"].lower()].append(v)
        self.types = {}
        for t in facts["types"]:
            name = (t.get("name") or (t["fields"][0]["type_name"] if t.get("fields") else "")).lower()
            self.types[name] = {f["name"].lower(): f for f in t.get("fields", [])}
        self.loops = {k.lower(): v for k, v in facts["loops"].items()}

    def locals_of(self, proc: str) -> set[str]:
        return {x["name"].lower() for x in self.procs.get(proc, {}).get("locals", [])}

    def declaration(self, proc: str, base: str) -> tuple[dict | None, str]:
        p = self.procs.get(proc, {})
        for where in ("locals", "arguments"):
            for x in p.get(where, []):
                if x["name"].lower() == base:
                    return x, where[:-1]
        cands = self.modvars.get(base, [])
        used = {u["module"].lower() for u in p.get("uses", [])}
        pick = [c for c in cands if c["module"].lower() in used] or cands
        return (pick[0], pick[0]["module"]) if len(pick) == 1 else (None, "")

    def describe(self, proc: str, pyname: str) -> dict:
        """Meaning and units of a converted name, following derived-type fields."""
        segs = [s[2:] if s.startswith("v_") else s for s in pyname.split("__")]
        decl, where = self.declaration(proc, segs[0])
        for seg in segs[1:]:
            m = re.search(r"type\s*\(\s*(\w+)\s*\)", (decl or {}).get("vartype") or "", re.I)
            decl = self.types.get(m.group(1).lower(), {}).get(seg) if m else None
            if decl is None:
                break
        desc = re.sub(r"\s+", " ", (decl or {}).get("description") or "").strip()
        return {"name": "%".join(segs), "meaning": desc[:200] or None, "units": (decl or {}).get("units"),
                "declared_in": where or None}

    def loops_at(self, proc: str, line: int) -> list[str]:
        # A loop Tamandua could not close (end_line None) is left out rather than guessed.
        return [lp["header"] for lp in self.loops.get(proc, [])
                if lp.get("end_line") is not None and lp["line"] <= line <= lp["end_line"]]


def load_docs_map() -> dict[str, list[dict]]:
    if not EQ_MAP.exists():
        return {}
    by_routine = defaultdict(list)
    for m in json.loads(EQ_MAP.read_text(encoding="utf-8"))["mappings"]:
        by_routine[(m.get("routine") or "").lower()].append(m)
    return by_routine


def adds_values(node: ast.AST | None) -> bool:
    """A + or - that combines at least two different named values (not a counter such as n = n + 1)."""
    if node is None:
        return False
    has_add = any(isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)) for n in ast.walk(node))
    return has_add and len(names_in(node) - {"STRING"}) >= 2


def build(facts: dict, rhs: dict, steps: bool = True, additive: bool = True,
          skip_operators: bool = True) -> tuple[list[dict], dict]:
    F = Facts(facts)
    docs = load_docs_map()

    # Every assignment in a modelling routine: (procedure, line) -> its target and converted right-hand side.
    defs = defaultdict(list)    # (proc, python name) -> [(line, statement)]
    stmts = {}
    counts = Counter()
    for var, lst in rhs["assignments"].items():
        for a in lst:
            proc = a["procedure"].lower()
            parts = split_assignment(a["raw"])
            if parts is None:
                continue
            counts["assignments"] += 1
            if skip_routine(proc):
                counts["skipped_io_routines"] += 1
                continue
            if skip_operators and operator_routine(proc):
                counts["skipped_operator_routines"] += 1
                continue
            expr, calls = to_py(parts[1], F.functions)
            st = {"proc": proc, "line": a["line"], "var": var.lower(), "name": py_name(var.replace("%", "__")),
                  "raw": a["raw"], "target": parts[0], "expr": expr, "calls": calls,
                  "math": bool(MATH.search(parts[1])), "ast": parse_expr(expr)}
            stmts[(proc, a["line"])] = st
            defs[(proc, st["name"])].append((a["line"], st))
    for v in defs.values():
        v.sort(key=lambda x: x[0])

    def nearest(proc: str, name: str, line: int):
        before = [st for ln, st in defs.get((proc, name), []) if ln < line]
        return (before[-1], len(before)) if before else (None, 0)

    # Locals that a later statement of the same routine uses are working values: they get a "step" card of their
    # own (a paper may publish the step alone, e.g. S = 1000/CN - 10), and are substituted into the result cards.
    used_later = defaultdict(set)
    for var, entries in rhs["reads"].items():
        for e in entries:
            proc, line, kind = e.split(":")[:3]
            if kind in ("assignment", "copy"):
                for ln, st in defs.get((proc.lower(), py_name(var.lower().replace("%", "__"))), []):
                    if ln < int(line):
                        used_later[(proc.lower(), ln)].add(int(line))

    cards = []
    for (proc, line), st in sorted(stmts.items()):
        local = st["var"] in F.locals_of(proc) and "%" not in st["var"]
        step = local and (proc, line) in used_later
        if step and not steps:
            continue
        chain, several, calls = set(), set(), set(st["calls"])
        # Only the routine's own working values are substituted. Module, argument and derived-type values stay
        # as named inputs (wst%weat%tmax, not the weather-file value one branch copies into it).
        working = {py_name(n) for n in F.locals_of(proc)}

        def expand(node, at_line, own, depth):
            class Sub(ast.NodeTransformer):
                def visit_Name(self, n):
                    if n.id == own or n.id not in working or depth >= MAX_DEPTH:
                        return n
                    d, k = nearest(proc, n.id, at_line)
                    if d is None or d["ast"] is None:
                        return n
                    chain.add(d["line"])
                    calls.update(d["calls"])
                    if k > 1:
                        several.add(n.id)
                    return expand(copy.deepcopy(d["ast"]), d["line"], d["name"], depth + 1)
            return Sub().visit(node)

        full = expand(copy.deepcopy(st["ast"]), line, st["name"], 0) if st["ast"] is not None else None
        if st["math"] or (not step and any(stmts[(proc, ln)]["math"] for ln in chain)):
            trigger = "math"
        elif additive and adds_values(st["ast"]):
            trigger = "adding"            # water balances, increments: x = a + b - c, no * or /
        else:
            continue
        expr = ast.unparse(full) if full is not None else None
        inputs = sorted(names_in(full)) if full is not None else []
        p = F.procs.get(proc, {})
        near = [m["equation_id"] for m in docs.get(proc, [])
                if any(abs(int(x) - ln) <= 3 for ln in [line, *chain] for x in re.findall(r":(\d+)", m.get("source_lines") or ""))]
        cards.append({
            "card_id": f"{proc}:{line}", "routine": proc, "file": p.get("path"), "line": line,
            "card_type": "step" if step else "result", "trigger": trigger,
            "used_by_lines": sorted(used_later.get((proc, line), [])) if step else [],
            "target": st["target"], "target_info": F.describe(proc, st["name"]),
            "statement": st["raw"], "chain": [f"{ln}: {stmts[(proc, ln)]['raw']}" for ln in sorted(chain)],
            "expression": expr if expr is None or len(expr) <= MAX_CHARS else expr[:MAX_CHARS],
            "too_long": bool(expr and len(expr) > MAX_CHARS),
            "inputs": [F.describe(proc, n) | {"py": n} for n in inputs],
            "evaluable": bool(expr) and not calls and len(expr) <= MAX_CHARS and evaluable(expr, inputs),
            "calls_functions": sorted(calls), "several_earlier_definitions": sorted(several),
            "loops": F.loops_at(proc, line), "called_by": p.get("called_by", []),
            "docs_equations_routine": [m["equation_id"] for m in docs.get(proc, [])],
            "docs_equations_near_line": near,
        })
    counts["math_assignments_kept"] = sum(st["math"] for st in stmts.values())
    counts["routines_kept_with_math"] = len({st["proc"] for st in stmts.values() if st["math"]})
    return cards, counts


def write_outputs(cards: list[dict], counts: Counter, out: Path, label: str, provenance: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"cards_{label}.jsonl").open("w", encoding="utf-8") as f:
        for c in cards:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    cols = ["card_id", "routine", "line", "target", "meaning", "units", "statement", "expression", "inputs",
            "chain_lines", "evaluable", "several_earlier_definitions", "loops", "docs_equations_routine",
            "docs_equations_near_line"]
    with (out / f"cards_{label}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for c in cards:
            w.writerow([c["card_id"], c["routine"], c["line"], c["target"], c["target_info"]["meaning"],
                        c["target_info"]["units"], c["statement"], c["expression"],
                        "; ".join(f"{i['name']} = {i['meaning'] or '?'}" + (f" [{i['units']}]" if i["units"] else "")
                                  for i in c["inputs"]),
                        len(c["chain"]), c["evaluable"], "; ".join(c["several_earlier_definitions"]),
                        " / ".join(c["loops"]), "; ".join(c["docs_equations_routine"]),
                        "; ".join(c["docs_equations_near_line"])])
    routines = {c["routine"] for c in cards}
    mapped = {c["routine"] for c in cards if c["docs_equations_routine"]}
    lines = [
        f"# Code cards: SWAT+ {label}", "",
        f"Facts: {provenance}", "",
        "## Counts",
        f"- Assignments in the code: {counts['assignments']} ({counts['skipped_io_routines']} in read/write/print/allocate routines, skipped; "
        f"{counts['skipped_operator_routines']} in routines that only combine whole output records, skipped)",
        f"- Assignments doing arithmetic, in modelling routines: {counts['math_assignments_kept']} in {counts['routines_kept_with_math']} routines",
        f"- Cards: {len(cards)} in {len(routines)} routines",
        f"- By type: " + ", ".join(f"{t} / {g}: {n}" for (t, g), n in
                                   sorted(Counter((c['card_type'], c['trigger']) for c in cards).items())) +
        " (result = a value that leaves the routine's working; step = a working value a later line uses; "
        "math = *, /, ** or a function; adding = only + and - of two or more values)",
        f"- Cards whose whole chain became one expression that evaluates: {sum(c['evaluable'] for c in cards)}",
        f"- Cards that call a SWAT+ function (cannot be evaluated alone): {sum(bool(c['calls_functions']) for c in cards)}",
        f"- Cards with a name defined more than once earlier in the routine (branches; nearest one used): "
        f"{sum(bool(c['several_earlier_definitions']) for c in cards)}",
        f"- Cards in routines the GitBook map mentions: {sum(bool(c['docs_equations_routine']) for c in cards)} "
        f"({len(mapped)} routines); in routines it never mentions: {sum(not c['docs_equations_routine'] for c in cards)} "
        f"({len(routines - mapped)} routines)",
        f"- Cards within 3 lines of a mapped GitBook equation (map uses 62.0.0 line numbers): "
        f"{sum(bool(c['docs_equations_near_line']) for c in cards)}",
    ]
    (out / f"summary_{label}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--facts", type=Path, default=TAMANDUA / "swatplus-62.0.1-facts.json")
    ap.add_argument("--rhs", type=Path, default=TAMANDUA / "swatplus-rhs.json")
    ap.add_argument("--label", default="62.0.1")
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "code_cards")
    ap.add_argument("--no-steps", action="store_true", help="no cards for working values a later line uses")
    ap.add_argument("--no-adding", action="store_true", help="no cards for statements that only add and subtract")
    ap.add_argument("--keep-operators", action="store_true",
                    help="keep routines that only combine whole output records (ch_add, hruout_*_mult ...)")
    args = ap.parse_args()

    facts = json.loads(args.facts.read_text(encoding="utf-8"))
    rhs = json.loads(args.rhs.read_text(encoding="utf-8"))
    cards, counts = build(facts, rhs, steps=not args.no_steps, additive=not args.no_adding,
                          skip_operators=not args.keep_operators)
    provenance = {"facts": args.facts.name, "rhs_source_fingerprint": rhs.get("source_fingerprint"),
                  "rhs_parser_commit": rhs.get("parser_commit")}
    write_outputs(cards, counts, args.out, args.label, provenance)
    print((args.out / f"summary_{args.label}.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
