"""Numeric equivalence check for two equations written as Python expressions over shared inputs.

A model pairs up the two equations' variables and writes each right-hand side as an expression;
this module decides, without a model, whether they agree: both are evaluated on random inputs.
Expressions are walked as an AST with a fixed whitelist (arithmetic and a few math functions),
never passed to eval().
"""

from __future__ import annotations

import ast
import math
import operator as op
import random

FUNCS = {"exp": math.exp, "log": math.log, "log10": math.log10, "sqrt": math.sqrt, "sin": math.sin,
         "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
         "tanh": math.tanh, "abs": abs, "min": min, "max": max}
CONSTS = {"pi": math.pi, "e": math.e}
BINOPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Pow: op.pow}
UNARY = {ast.USub: op.neg, ast.UAdd: op.pos}


def evaluate(expr: str, env: dict[str, float]) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in env:
                return env[n.id]
            if n.id in CONSTS:
                return CONSTS[n.id]
            raise ValueError(f"unknown name {n.id}")
        if isinstance(n, ast.BinOp) and type(n.op) in BINOPS:
            return BINOPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in UNARY:
            return UNARY[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            return FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError(f"not allowed: {type(n).__name__}")
    return float(ev(ast.parse(expr, mode="eval")))


ROUNDING = 0.01   # papers round constants (0.67 for 2/3, 117 for 116.9): within 1% counts as near_identical


def classify(result: dict) -> str:
    """identical / near_identical / proportional / different / error, from a compare() result."""
    res = result.get("result")
    if res == "proportional" and abs(result.get("factor", 0) - 1) < ROUNDING:
        return "near_identical"
    if res == "different" and result.get("max_rel_diff", 1) < ROUNDING:
        return "near_identical"
    return res


def compare(p_expr: str, r_expr: str, inputs: list[str], trials: int = 24, seed: int = 0) -> dict:
    """identical / proportional (same form, constant factor, e.g. units) / different / error.
    Pass the result to classify() to fold rounded constants into near_identical."""
    names = [x for x in inputs if isinstance(x, str) and x.isidentifier() and x not in FUNCS]
    rng = random.Random(seed)
    diffs, ratios = [], []
    for _ in range(trials * 4):
        env = {k: rng.uniform(0.5, 2.0) for k in names}
        try:
            p, r = evaluate(p_expr, env), evaluate(r_expr, env)
        except (ValueError, ZeroDivisionError, OverflowError, TypeError, SyntaxError):
            continue
        if not (math.isfinite(p) and math.isfinite(r)):
            continue
        diffs.append(abs(p - r) / max(abs(r), 1e-12))
        ratios.append(p / r if r else math.inf)
        if len(diffs) >= trials:
            break
    if len(diffs) < 5:
        return {"result": "error", "samples": len(diffs)}
    if max(diffs) < 1e-6:
        return {"result": "identical", "samples": len(diffs)}
    if all(math.isfinite(x) for x in ratios) and max(ratios) - min(ratios) < 1e-6 * max(1.0, abs(ratios[0])):
        return {"result": "proportional", "factor": round(ratios[0], 6), "samples": len(diffs)}
    return {"result": "different", "max_rel_diff": round(max(diffs), 4), "samples": len(diffs)}
