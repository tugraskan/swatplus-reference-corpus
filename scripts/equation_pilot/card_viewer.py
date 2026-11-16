"""Write a local HTML page for browsing the described SWAT+ code cards.

    python scripts/equation_pilot/card_viewer.py [--label 62.0.1]

Reads reports/code_cards/cards_described_<label>.jsonl and writes
reports/code_cards/cards_viewer_<label>.html. The page holds the card data
itself and works offline, except that the formulas are drawn with KaTeX from
cdnjs; without it the raw LaTeX is shown instead.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CARDS = ROOT / "reports" / "code_cards"


def slim(c: dict) -> dict:
    td = c.get("target_described") if isinstance(c.get("target_described"), dict) else {}
    ti = c.get("target_info") or {}
    ai = {i.get("py"): i for i in c.get("inputs_described") or [] if isinstance(i, dict)}
    ins = []
    for i in c.get("inputs") or []:
        a = ai.get(i.get("py")) or ai.get(i.get("name")) or {}
        ins.append([i.get("name"), a.get("meaning"), a.get("units"), i.get("meaning"), i.get("units"),
                    i.get("declared_in")])
    return {
        "id": c["card_id"], "r": c["routine"], "f": c["file"], "l": c["line"],
        "t": c.get("card_type"), "g": c.get("trigger"), "k": c.get("kind"), "p": c.get("process"),
        "m": c.get("method_guess"), "d": c.get("description"),
        "tg": c.get("target"), "tm": td.get("meaning") or ti.get("meaning"), "tu": td.get("units") or ti.get("units"),
        "tc": ti.get("meaning"), "tcu": ti.get("units"), "td": ti.get("declared_in"),
        "s": c.get("statement"), "ch": c.get("chain") or [], "x": c.get("expression"),
        "lx": c.get("latex"), "lp": c.get("latex_problem"), "in": ins,
        "ub": c.get("used_by_lines") or [], "cb": c.get("called_by") or [],
        "dr": c.get("docs_equations_routine") or [], "dn": c.get("docs_equations_near_line") or [],
        "sed": c.get("several_earlier_definitions") or [], "lo": c.get("loops") or [],
        "cf": c.get("calls_functions") or [], "ev": bool(c.get("evaluable")),
        "fl": c.get("description_flags") or [], "by": c.get("described_by"),
    }


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SWAT+ Code Cards</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.js"></script>
<style>
:root{--bg:#f6f6f3;--panel:#fff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e2e1dc;--accent:#2f5d8a;--code:#f1f0ec;--hl:#fff1c2;
--b-result:#dfeaf6;--b-step:#ece3f6;--b-math:#e1f0e6;--b-adding:#f7e8d8;--b-kind:#ecece8}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#161615;--panel:#1f1f1d;--ink:#e8e7e3;--muted:#9c9b95;
--line:#34332f;--accent:#8db4dc;--code:#282825;--hl:#3d3520;--b-result:#22303d;--b-step:#2f2639;--b-math:#20322a;--b-adding:#3b2f22;--b-kind:#2b2b28}}
:root[data-theme="dark"]{--bg:#161615;--panel:#1f1f1d;--ink:#e8e7e3;--muted:#9c9b95;--line:#34332f;--accent:#8db4dc;--code:#282825;
--hl:#3d3520;--b-result:#22303d;--b-step:#2f2639;--b-math:#20322a;--b-adding:#3b2f22;--b-kind:#2b2b28}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 16px;z-index:5}
.top{max-width:1100px;margin:0 auto}
h1{font-size:18px;margin:0 0 8px;font-weight:600}
h1 span{color:var(--muted);font-weight:400;font-size:14px}
.controls{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
input,select,button{font:inherit;font-size:14px;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:5px 8px;max-width:100%}
button{cursor:pointer}button:disabled{opacity:.4;cursor:default}
#q{flex:1 1 280px;min-width:0}
main{max-width:1100px;margin:0 auto;padding:10px 16px 40px}
.bar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin:4px 0 10px;color:var(--muted);font-size:13px}
.legend{font-size:14px;margin:0 0 10px}
.legend summary{cursor:pointer;color:var(--accent)}
.legend dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;margin:8px 0}
.legend dt{font-weight:600}.legend dd{margin:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:0 0 12px}
.head{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.id{font:600 14px ui-monospace,Consolas,monospace;color:var(--ink);text-decoration:none;margin-right:4px}
.badge{font-size:12px;padding:1px 8px;border-radius:999px;background:var(--b-kind);white-space:nowrap}
.result{background:var(--b-result)}.step{background:var(--b-step)}.math{background:var(--b-math)}.adding{background:var(--b-adding)}
.method{font-size:12px;color:var(--muted)}
.desc{margin:8px 0 4px}
.tex{overflow-x:auto;overflow-y:hidden;padding:2px 0;margin:4px 0;font-size:14px}
.tex.raw{font:13px ui-monospace,Consolas,monospace;color:var(--muted);white-space:pre-wrap;word-break:break-all}
pre{background:var(--code);border-radius:6px;padding:8px 10px;overflow-x:auto;font:13px/1.5 ui-monospace,Consolas,monospace;margin:6px 0}
pre .main{background:var(--hl);border-radius:3px}
pre .dim{color:var(--muted)}
.lbl{font-size:12px;color:var(--muted);margin-top:8px}
.tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;margin:4px 0}
th,td{text-align:left;border-top:1px solid var(--line);padding:4px 6px;vertical-align:top}
th{color:var(--muted);font-weight:500}
.meta{font-size:13px;color:var(--muted);display:flex;flex-wrap:wrap;gap:2px 18px;margin-top:8px}
.meta b{color:var(--ink);font-weight:500}
details.x summary{cursor:pointer;color:var(--accent);font-size:13px;margin-top:6px}
.mono{font-family:ui-monospace,Consolas,monospace}
.flag{color:#b4542b}
</style>
</head>
<body>
<header><div class="top">
<h1>SWAT+ __LABEL__ code cards <span id="total"></span></h1>
<div class="controls">
<input id="q" type="search" placeholder="Search: routine, variable or words, e.g. curve number" aria-label="Search cards">
<select id="type" aria-label="Card type"><option value="">result + step</option><option value="result">result</option><option value="step">step</option></select>
<select id="trig" aria-label="Trigger"><option value="">math + adding</option><option value="math">math</option><option value="adding">adding</option></select>
<select id="kind" aria-label="Kind"><option value="">all kinds</option><option value="process_equation">process equation</option><option value="unit_conversion">unit conversion</option><option value="bookkeeping">bookkeeping</option><option value="other">other</option></select>
<select id="docs" aria-label="Docs"><option value="">docs: any</option><option value="map">routine in the docs map</option><option value="near">near a docs equation</option><option value="none">routine not in the docs map</option></select>
<select id="routine" aria-label="Routine"><option value="">all routines</option></select>
</div></div></header>
<main>
<details class="legend"><summary>What is a code card?</summary>
<p>One card per calculation in the SWAT+ __LABEL__ Fortran source (__SOURCE__). The formula is the code's line with any earlier lines it depends on folded in; the description, meanings and units come from __MODELS__ reading the code and its comments, and are a guess, not checked.</p>
<dl>
<dt>result</dt><dd>a value that leaves the routine (stored, returned or passed on)</dd>
<dt>step</dt><dd>a working value inside the routine that later lines use, such as S and I<sub>a</sub> in the runoff routine</dd>
<dt>math</dt><dd>the line multiplies, divides, raises to a power or calls a function</dd>
<dt>adding</dt><dd>the line only adds or subtracts two or more named values (balances, increments)</dd>
<dt>kind</dt><dd>the AI's sort: process equation, unit conversion, bookkeeping or other</dd>
<dt>docs</dt><dd>whether the theory docs' equation map points at this routine, or at an equation near this line</dd>
</dl>
<p>Routines that only add, divide or average whole output records (e.g. <span class="mono">ch_add</span>) and lines that only read or write files have no cards. Built __DATE__.</p>
</details>
<div class="bar"><span id="count"></span><span><button id="prev">&larr; prev</button> <span id="pg"></span> <button id="next">next &rarr;</button></span></div>
<div id="list"></div>
<div class="bar"><span></span><span><button id="prev2">&larr; prev</button> <button id="next2">next &rarr;</button></span></div>
</main>
<script>
const CARDS = __DATA__;
const PER = 25;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const KIND = {process_equation:'process equation', unit_conversion:'unit conversion', bookkeeping:'bookkeeping', other:'other'};
CARDS.forEach(c => { c._h = [c.id, c.tg, c.tm, c.tc, c.d, c.s, c.x, c.m, c.p, c.in.map(i => i.join(' ')).join(' ')].join(' ').toLowerCase(); });
$('#total').textContent = '(' + CARDS.length.toLocaleString() + ')';
const counts = {}; CARDS.forEach(c => counts[c.r] = (counts[c.r] || 0) + 1);
Object.keys(counts).sort().forEach(r => $('#routine').add(new Option(r + ' (' + counts[r] + ')', r)));
let hits = CARDS, page = 0;

function filt() {
  const q = $('#q').value.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean);
  const t = $('#type').value, g = $('#trig').value, k = $('#kind').value, dc = $('#docs').value, r = $('#routine').value;
  hits = CARDS.filter(c => (!t || c.t === t) && (!g || c.g === g) && (!k || c.k === k) && (!r || c.r === r)
    && (!dc || (dc === 'near' ? c.dn.length > 0 : dc === 'map' ? c.dr.length > 0 : c.dr.length === 0))
    && words.every(w => c._h.includes(w)));
  const exact = hits.findIndex(c => c.id.toLowerCase() === q);
  if (exact > 0) hits = [hits[exact], ...hits.slice(0, exact), ...hits.slice(exact + 1)];
  page = 0; draw();
}

function units(a, b) { return a && b && a !== b ? a + ' (code: ' + b + ')' : (a || b || ''); }

function card(c) {
  const code = c.ch.map(l => '<span class="dim">' + esc(l) + '</span>\n').join('') + '<span class="main">' + esc(c.l + ': ' + c.s) + '</span>';
  const tex = c.lx ? '<div class="tex" data-tex="' + esc(c.lx) + '">' + esc(c.lx) + '</div>'
                   : '<div class="tex raw">no formula drawn' + (c.lp ? ' (' + esc(c.lp) + ')' : '') + '</div>';
  const ins = c.in.length ? '<div class="lbl">inputs</div><div class="tablewrap"><table><tr><th>name</th><th>meaning (AI)</th><th>units</th><th>code comment</th><th>declared in</th></tr>'
    + c.in.map(i => '<tr><td class="mono">' + esc(i[0]) + '</td><td>' + esc(i[1]) + '</td><td>' + esc(units(i[2], i[4])) + '</td><td>' + esc(i[3]) + '</td><td class="mono">' + esc(i[5]) + '</td></tr>').join('')
    + '</table></div>' : '';
  const meta = [];
  if (c.ub.length) meta.push('<span>used by lines <b>' + c.ub.join(', ') + '</b></span>');
  if (c.cb.length) meta.push('<span>called by <b class="mono">' + esc(c.cb.slice(0, 6).join(', ')) + (c.cb.length > 6 ? ' +' + (c.cb.length - 6) : '') + '</b></span>');
  meta.push('<span>docs equations: <b>' + (c.dn.length ? esc(c.dn.join(', ')) + ' (near this line)' : c.dr.length ? esc(c.dr.join(', ')) + ' (routine only)' : 'none') + '</b></span>');
  if (c.lo.length) meta.push('<span>inside <b class="mono">' + esc(c.lo.join(' / ')) + '</b></span>');
  if (c.cf.length) meta.push('<span>calls <b class="mono">' + esc(c.cf.join(', ')) + '</b></span>');
  if (c.sed.length) meta.push('<span>set more than once earlier: <b class="mono">' + esc(c.sed.join(', ')) + '</b></span>');
  if (!c.ev) meta.push('<span>not evaluable as numbers</span>');
  if (c.fl.length) meta.push('<span class="flag">AI reply flags: ' + esc(c.fl.join('; ')) + '</span>');
  return '<article class="card"><div class="head"><a class="id" href="#' + esc(c.id) + '">' + esc(c.id) + '</a>'
    + '<span class="badge ' + esc(c.t) + '">' + esc(c.t) + '</span><span class="badge ' + esc(c.g) + '">' + esc(c.g) + '</span>'
    + '<span class="badge">' + esc(KIND[c.k] || c.k || '?') + '</span>' + (c.p ? '<span class="badge">' + esc(c.p) + '</span>' : '')
    + (c.m ? '<span class="method">method guess: ' + esc(c.m) + '</span>' : '') + '</div>'
    + '<div class="desc">' + esc(c.d) + '</div>' + tex
    + '<div class="lbl">computes <b class="mono">' + esc(c.tg) + '</b>: ' + esc(c.tm) + (c.tu ? ' [' + esc(units(c.tu, c.tcu)) + ']' : '')
    + (c.tc && c.tc !== c.tm ? ' &middot; code comment: ' + esc(c.tc) : '') + '</div>'
    + '<div class="lbl">code, ' + esc(c.f) + '</div><pre>' + code + '</pre>'
    + (c.ch.length ? '<details class="x"><summary>formula with the earlier lines folded in</summary><pre>' + esc(c.tg + ' = ' + c.x) + '</pre></details>' : '')
    + ins + '<div class="meta">' + meta.join('') + '</div></article>';
}

function draw() {
  const n = hits.length, pages = Math.max(1, Math.ceil(n / PER));
  page = Math.max(0, Math.min(page, pages - 1));
  $('#count').textContent = n.toLocaleString() + ' of ' + CARDS.length.toLocaleString() + ' cards';
  $('#pg').textContent = 'page ' + (page + 1) + ' of ' + pages;
  ['#prev', '#prev2'].forEach(s => $(s).disabled = page === 0);
  ['#next', '#next2'].forEach(s => $(s).disabled = page >= pages - 1);
  $('#list').innerHTML = hits.slice(page * PER, page * PER + PER).map(card).join('') || '<p>No cards match.</p>';
  if (window.katex) document.querySelectorAll('.tex[data-tex]').forEach(el => {
    try { katex.render(el.dataset.tex, el, {displayMode: true, throwOnError: false}); } catch (e) {}
  });
}

function go(d) { page += d; draw(); window.scrollTo(0, 0); }
let timer;
$('#q').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(filt, 150); });
['#type', '#trig', '#kind', '#docs', '#routine'].forEach(s => $(s).addEventListener('change', filt));
$('#prev').onclick = $('#prev2').onclick = () => go(-1);
$('#next').onclick = $('#next2').onclick = () => go(1);
function fromHash() { const h = decodeURIComponent(location.hash.slice(1)); if (h) { $('#q').value = h; } filt(); }
window.addEventListener('hashchange', fromHash);
fromHash();
</script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--label", default="62.0.1")
    a = ap.parse_args()
    src = CARDS / f"cards_described_{a.label}.jsonl"
    cards = [json.loads(line) for line in src.read_text(encoding="utf-8").splitlines() if line.strip()]
    cards.sort(key=lambda c: (c["routine"], c["line"]))
    models = sorted({c.get("described_by") for c in cards if c.get("described_by")})
    data = json.dumps([slim(c) for c in cards], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (PAGE.replace("__LABEL__", a.label)
                .replace("__SOURCE__", f"external/swatplus-release_{a.label.replace('.', '_')}/src")
                .replace("__MODELS__", " and ".join(models) or "a local model")
                .replace("__DATE__", date.today().isoformat())
                .replace("__DATA__", data))
    out = CARDS / f"cards_viewer_{a.label}.html"
    out.write_text(html, encoding="utf-8")
    print(f"{len(cards)} cards -> {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
