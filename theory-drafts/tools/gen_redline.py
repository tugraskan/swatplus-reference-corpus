"""Render a theory page as a redline: real block and word diffs, generated from git versions."""
import base64
import difflib
import html
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

DOCS = r"C:\Users\taci.ugraskan\source\repos\swatplus-reference-corpus-main\swatplus-reference-corpus-main\external\SWATPlus-user-documentation"
REL = sys.argv[2] if len(sys.argv) > 2 else "io-docs/theoretical-documentation/section-1-climate/untitled/solar-radiation/1-1.2.1-extraterrestrial-radiation.md"
OUT = sys.argv[1]
DRAFT = sys.argv[3] if len(sys.argv) > 3 else None
PAGE_NAME = sys.argv[4] if len(sys.argv) > 4 else "1:1.2.1 Extraterrestrial Radiation"
SHORT_NAME = sys.argv[5] if len(sys.argv) > 5 else "Extraterrestrial Radiation"

MATH = r"\$\$.+?\$\$"
CODE = r"`[^`\n]*`"
LINK = r"\[(?:[^\]\\]|\\.)*\]\([^)\s]*\)"
ATOM_RE = re.compile(f"({MATH}|{CODE}|{LINK})", re.S)
TOKEN_RE = re.compile(f"{MATH}|{CODE}|{LINK}|\\s+|[^\\s]+", re.S)
EQ_RE = re.compile(r"^\s*\$\$(.+?)\$\$\s*([0-9]:[0-9.]+)?\s*$")
FIG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
MIME = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}


def figure_bytes(src):
    """Read a figure from the docs checkout, or from the drafts' assets folder if it is new."""
    p = Path(DOCS, REL).parent.joinpath(src).resolve()
    if not p.exists() and DRAFT:
        p = Path(DRAFT).parent / "assets" / Path(src).name
    return p.read_bytes(), MIME.get(p.suffix.lower(), "image/png")


def git_show(ref):
    return subprocess.run(["git", "-C", DOCS, "show", f"{ref}:{REL}"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=True).stdout


def html_table(m):
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", m[0], re.S):
        cells = [re.sub(r'<a href="([^"]*)">(.*?)</a>', r"[\2](\1)", c).strip()
                 for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
        if not rows or [c.lower() for c in cells] != [c.lower() for c in rows[0]]:
            rows.append(cells)
    return "\n".join("| " + " | ".join(r) + " |" for r in rows)


def gitbook_figure(m):
    """GitBook <figure><img><figcaption> -> ![caption](src), with <span class="math"> as $$...$$."""
    src = re.search(r'<img[^>]*src="([^"]+)"', m[0])[1]
    cap = re.search(r"<figcaption>(?:<p>)?(.*?)(?:</p>)?</figcaption>", m[0], re.S)
    cap = re.sub(r'<span class="math">(.*?)</span>', r"$$\1$$", cap[1] if cap else "")
    return f"![{cap.strip()}]({src})"


def clean(text):
    text = text.replace("\r\n", "\n").replace("&#x20;", "")
    text = re.sub(r"<figure>.*?</figure>", gitbook_figure, text, flags=re.S)
    text = re.sub(r"<table.*?</table>", html_table, text, flags=re.S)
    return re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)


def parse(text):
    lines, blocks, i = text.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            blocks.append({"kind": "code", "text": "\n".join(lines[i + 1:j])})
            i = j + 1
        elif line.lstrip().startswith("|"):
            j = i
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in lines[i:j]
                    if not re.fullmatch(r"\s*\|[\s:|-]+\|\s*", r)]
            blocks.append({"kind": "table", "rows": rows, "text": " ".join(" ".join(r) for r in rows)})
            i = j
        elif line.startswith("#"):
            m = re.match(r"(#+)\s*(.*)", line)
            blocks.append({"kind": "h", "level": len(m[1]), "text": m[2].strip()})
            i += 1
        elif line.startswith("- "):
            blocks.append({"kind": "p", "text": "• " + line[2:].strip()})
            i += 1
        elif FIG_RE.fullmatch(line.strip()):
            blocks.append({"kind": "fig", "text": line.strip()})
            i += 1
        elif EQ_RE.match(line):
            m = EQ_RE.match(line)
            blocks.append({"kind": "eq", "text": m[1].strip(), "num": m[2] or ""})
            i += 1
        else:
            j = i
            while j < len(lines) and lines[j].strip() and not lines[j].startswith(("#", "```", "|")) \
                    and not EQ_RE.match(lines[j]):
                j += 1
            blocks.append({"kind": "p", "text": " ".join(x.strip() for x in lines[i:j])})
            i = j
    return blocks


def tokens(text):
    return TOKEN_RE.findall(text)


def ratio(a, b):
    return difflib.SequenceMatcher(None, tokens(a), tokens(b), autojunk=False).ratio()


def score(a, b):
    if a["kind"] != b["kind"]:
        return None
    if a["kind"] == "eq":
        if a["num"] or b["num"]:
            return 3.0 if a["num"] == b["num"] else None
        return 1.0 + ratio(a["text"], b["text"])
    if a["kind"] == "code":
        return 1.0 + ratio(a["text"], b["text"])
    r = ratio(a["text"], b["text"])
    return 1.0 + r if r >= 0.3 else None


def align(old, new):
    n, m = len(old), len(new)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            s = score(old[i], new[j])
            best[i][j] = max(best[i + 1][j], best[i][j + 1], (s + best[i + 1][j + 1]) if s else -1)
    ops, i, j = [], 0, 0
    while i < n or j < m:
        s = score(old[i], new[j]) if i < n and j < m else None
        if s and abs(best[i][j] - (s + best[i + 1][j + 1])) < 1e-9:
            ops.append(["pair", old[i], new[j]])
            i, j = i + 1, j + 1
        elif i < n and (j == m or best[i][j] == best[i + 1][j]):
            ops.append(["del", old[i], None])
            i += 1
        else:
            ops.append(["ins", None, new[j]])
            j += 1
    # a removed block that reappears elsewhere is a move, not a delete and an add
    for x, op in enumerate(ops):
        if op[0] != "del" or op[1]["kind"] not in ("p", "table", "h"):
            continue
        for y, other in enumerate(ops):
            if other[0] == "ins" and other[2]["kind"] == op[1]["kind"] and ratio(op[1]["text"], other[2]["text"]) >= 0.55:
                ops[y] = ["moved", op[1], other[2]]
                ops[x] = ["from", op[1], "earlier" if y < x else "later"]
                break
    return ops


def inline(text):
    out = []
    for part in ATOM_RE.split(text):
        if not part:
            continue
        if part.startswith("$$") and part.endswith("$$") and len(part) > 4:
            tex = html.escape(part[2:-2].strip(), quote=True)
            out.append(f'<span class="m" data-tex="{tex}">{tex}</span>')
        elif part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(f"<code>{html.escape(part[1:-1])}</code>")
        elif re.fullmatch(LINK, part):
            m = re.fullmatch(r"\[((?:[^\]\\]|\\.)*)\]\(([^)\s]*)\)", part)
            label = inline(m[1].replace("\\_", "_"))
            if m[2].startswith("http"):
                out.append(f'<a href="{html.escape(m[2], quote=True)}" target="_blank" rel="noopener">{label}</a>')
            else:
                out.append(f'<span class="xref" title="Links to {html.escape(m[2], quote=True)} in GitBook">{label}</span>')
        else:
            s = html.escape(part).replace("\\_", "_")
            s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
            s = re.sub(r"(?<![*\w])\*([^*\n]+?)\*(?![*\w])", r"<em>\1</em>", s)
            out.append(s)
    return "".join(out)


def word_diff(a, b):
    ta, tb = tokens(a), tokens(b)
    runs = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        old, new = "".join(ta[i1:i2]), "".join(tb[j1:j2])
        if op == "equal" and not new.strip() and runs and runs[-1][0] != "equal":
            runs[-1][1] += old
            runs[-1][2] += new
        elif runs and op != "equal" and runs[-1][0] != "equal":
            runs[-1][1] += old
            runs[-1][2] += new
        else:
            runs.append([op, old, new])
    out = []
    for op, old, new in runs:
        if op == "equal":
            out.append(inline(new))
            continue
        if old.strip():
            out.append(f"<del>{inline(old)}</del>")
        if new.strip():
            out.append(f"<ins>{inline(new)}</ins>")
        if not old.strip() and not new.strip():
            out.append(" ")
    return "".join(out)


TAG = {"del": "Removed", "ins": "Added", "moved": "Moved"}


def eq_html(block, cls=""):
    tex = html.escape(block["text"], quote=True)
    tag = f'<span class="tag">{TAG[cls]}</span>' if cls else ""
    num = f'<span class="eq-no">{html.escape(block["num"])}</span>' if block.get("num") else ""
    return (f'<div class="eq {cls}">{tag}<div class="eq-body"><span class="m" data-display="1" data-tex="{tex}">'
            f'{tex}</span></div>{num}</div>')


def rows_html(rows, cls=""):
    body = []
    for k, r in enumerate(rows):
        cell = "th" if k == 0 else "td"
        wrap = {"del": ("<del>", "</del>"), "ins": ("<ins>", "</ins>")}.get(cls, ("", ""))
        body.append(f'<tr class="{cls}">' + "".join(f"<{cell}>{wrap[0]}{inline(c)}{wrap[1]}</{cell}>" for c in r) + "</tr>")
    return "".join(body)


def table_diff(a, b):
    ra = [{"kind": "p", "text": " ".join(r), "cells": r} for r in a["rows"]]
    rb = [{"kind": "p", "text": " ".join(r), "cells": r} for r in b["rows"]]
    out = []
    for op, x, y in [o[:3] for o in align(ra, rb)]:
        if op == "pair":
            if x["text"] == y["text"]:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in y["cells"]) + "</tr>")
            elif len(x["cells"]) == len(y["cells"]):
                out.append('<tr class="mod">' + "".join(f"<td>{word_diff(p, q)}</td>" for p, q in zip(x["cells"], y["cells"])) + "</tr>")
            else:
                out.append(rows_html([[""] + x["cells"]], "del") + rows_html([[""] + y["cells"]], "ins"))
        elif op == "del":
            out.append(f'<tr class="del">' + "".join(f"<td><del>{inline(c)}</del></td>" for c in x["cells"]) + "</tr>")
        elif op == "ins":
            out.append(f'<tr class="ins">' + "".join(f"<td><ins>{inline(c)}</ins></td>" for c in y["cells"]) + "</tr>")
    return f'<div class="table-wrap"><table>{"".join(out)}</table></div>'


def block_html(b, cls=""):
    k = b["kind"]
    if k == "h":
        lv = min(b["level"] + 1, 4)
        return f'<h{lv} class="{cls}">{inline(b["text"])}</h{lv}>'
    if k == "eq":
        return eq_html(b, cls)
    if k == "code":
        return f'<pre class="{cls}"><code>{html.escape(b["text"])}</code></pre>'
    if k == "table":
        return f'<div class="table-wrap {cls}"><table>{rows_html(b["rows"], cls)}</table></div>'
    fig = FIG_RE.fullmatch(b["text"].strip())
    if fig:
        raw, mime = figure_bytes(fig[2])
        data = base64.b64encode(raw).decode()
        tag = f'<span class="tag">{TAG[cls]}</span>' if cls else ""
        style = ' style="opacity:.55"' if cls == "del" else ""
        alt = re.sub(r"\$\$(.*?)\$\$", r"\1", fig[1])
        return (f'<figure class="{cls}"{style}>{tag}<img src="data:{mime};base64,{data}" alt="{html.escape(alt, quote=True)}">'
                f"<figcaption>{inline(fig[1])}</figcaption></figure>")
    wrap = {"del": ("<del>", "</del>"), "ins": ("<ins>", "</ins>")}.get(cls, ("", ""))
    tag = f'<span class="tag">{TAG[cls]}</span>' if cls else ""
    return f'<p class="{cls}">{tag}{wrap[0]}{inline(b["text"])}{wrap[1]}</p>'


def view(old_text, new_text):
    ops = align(parse(clean(old_text)), parse(clean(new_text)))
    out, stats = [], Counter()
    for op, a, b in ops:
        if op == "from":
            if a["kind"] != "h":
                first = " ".join(a["text"].split()[:9])
                out.append(f'<p class="stub">Moved {b} on this page: {inline(first)}…</p>')
        elif op == "del":
            stats["removed"] += 1
            out.append(block_html(a, "del"))
        elif op == "ins":
            stats["added"] += 1
            out.append(block_html(b, "ins"))
        elif op == "moved" and b["kind"] == "h":
            out.append(block_html(b))
        elif op == "moved":
            stats["moved"] += 1
            out.append('<p class="stub">Moved here</p>')
            out.append(table_diff(a, b) if a["kind"] == "table" else f"<p>{word_diff(a['text'], b['text'])}</p>")
        elif a["text"] == b["text"]:
            stats["unchanged"] += 1
            out.append(block_html(b))
        else:
            stats["changed"] += 1
            if a["kind"] == "table":
                out.append(table_diff(a, b))
            elif a["kind"] == "h":
                lv = min(b["level"] + 1, 4)
                out.append(f"<h{lv}>{word_diff(a['text'], b['text'])}</h{lv}>")
            elif a["kind"] in ("eq", "code", "fig"):
                out.append(block_html(a, "del") + block_html(b, "ins"))
            elif ratio(a["text"], b["text"]) < 0.5:
                out.append(block_html(a, "del") + block_html(b, "ins"))
            else:
                out.append(f"<p>{word_diff(a['text'], b['text'])}</p>")
    return "\n".join(out), stats


def stat_line(s):
    parts = [f"{s[k]} {k}" for k in ("changed", "added", "removed", "moved", "unchanged") if s[k]]
    return " · ".join(parts) + " blocks"


current = Path(DRAFT or Path(DOCS, REL)).read_text(encoding="utf-8")
full_html, full_stats = view(git_show("origin/main"), current)
trial_html, trial_stats = view(git_show("HEAD"), current)
BADGE = "draft page" if DRAFT else "trial page"
TRIAL_SECTION = "" if DRAFT else (f'<section class="view" id="v-trial" hidden><p class="count">{stat_line(trial_stats)}</p>'
                                  f'<article class="sheet">{trial_html}</article></section>')
SEG = "" if DRAFT else """<div class="seg" role="group" aria-label="Compare the page with">
<button type="button" data-view="v-original" aria-pressed="true">Against the original GitBook page</button>
<button type="button" data-view="v-trial" aria-pressed="false">Against PR #5 (trial changes only)</button>
</div>"""
SUB = ("New draft compared word by word with the original GitBook page. The draft is not in the docs yet."
       if DRAFT else
       "Generated from the page text in the docs repository, compared word by word.")
print("vs original:", dict(full_stats))
print("vs PR #5:", dict(trial_stats))

CSS = """
/* Layout: a single review column, with the controls above the page they act on. */
:root{--bg:#f4f6f8;--sheet:#fff;--fg:#1b2127;--muted:#5c6773;--rule:#d5dbe1;--accent:#2b5c88;
--del-bg:#fbe3e0;--del-fg:#a3211a;--ins-bg:#dcf2e3;--ins-fg:#17653a;--mv-bg:#e4ecf5;
--serif:"IBM Plex Serif",Georgia,"Times New Roman",serif;--sans:"IBM Plex Sans",system-ui,"Segoe UI",sans-serif;
--mono:"IBM Plex Mono",Consolas,"Courier New",monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#12161a;--sheet:#1a2026;--fg:#e4e9ee;--muted:#9aa6b2;
--rule:#333d47;--accent:#8fbbe3;--del-bg:#4a2120;--del-fg:#ffb4ab;--ins-bg:#16402b;--ins-fg:#9de3b6;--mv-bg:#25313e;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#12161a;--sheet:#1a2026;--fg:#e4e9ee;--muted:#9aa6b2;--rule:#333d47;--accent:#8fbbe3;
--del-bg:#4a2120;--del-fg:#ffb4ab;--ins-bg:#16402b;--ins-fg:#9de3b6;--mv-bg:#25313e;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font-family:var(--sans);line-height:1.6}
.wrap{max-width:52rem;margin:0 auto;padding-block:2rem 4rem;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:grid;gap:1.25rem}
header{display:grid;gap:.35rem}
.eyebrow{font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:0}
h1{font-family:var(--serif);font-weight:600;font-size:1.9rem;line-height:1.2;margin:0;text-wrap:balance}
.sub{color:var(--muted);margin:0;font-size:.92rem}
.controls{display:flex;flex-wrap:wrap;gap:.75rem 1.25rem;align-items:center;font-size:.9rem}
.seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--rule);border-radius:6px;overflow:hidden}
.seg button{font:inherit;background:transparent;color:var(--fg);border:0;padding:.4rem .75rem;cursor:pointer}
.seg button[aria-pressed="true"]{background:var(--accent);color:var(--sheet)}
button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.legend{display:flex;flex-wrap:wrap;gap:.9rem;align-items:center;color:var(--muted);font-size:.86rem;margin:0}
.count{color:var(--muted);font-size:.86rem;margin:0;font-variant-numeric:tabular-nums}
.sheet{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding-block:1.75rem 2.25rem;padding-inline:clamp(1rem,4vw,2.5rem);font-family:var(--serif);min-width:0}
.sheet p{margin:0 0 1rem}
.sheet h2,.sheet h3,.sheet h4{font-family:var(--sans);line-height:1.3;margin:1.8rem 0 .7rem}
.sheet h2{font-size:1.4rem;margin-top:0}
.sheet h3{font-size:1.1rem}
del{background:var(--del-bg);color:var(--del-fg);text-decoration:line-through;text-decoration-thickness:1px}
ins{background:var(--ins-bg);color:var(--ins-fg);text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:2px}
del,ins{padding:0 .12em;border-radius:2px;-webkit-box-decoration-break:clone;box-decoration-break:clone}
p.del,p.ins,.eq.del,.eq.ins,pre.del,pre.ins{border-radius:3px;padding:.5rem .65rem}
p.del,.eq.del,pre.del{background:var(--del-bg)}
p.ins,.eq.ins,pre.ins{background:var(--ins-bg)}
p.del del,p.ins ins{background:none;padding:0}
.tag{display:inline-block;font:600 .68rem/1.5 var(--sans);letter-spacing:.05em;text-transform:uppercase;margin-right:.5rem;color:var(--muted)}
.del .tag{color:var(--del-fg)}.ins .tag{color:var(--ins-fg)}
.eq{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:.75rem;margin:0 0 1rem}
.eq-body{overflow-x:auto;min-width:0;text-align:center;grid-column:2}
.eq .tag{grid-column:1;margin:0}
.eq-no{grid-column:3;font:.82rem var(--mono);color:var(--muted);white-space:nowrap}
.del .eq-no{color:var(--del-fg)}.ins .eq-no{color:var(--ins-fg)}
math{font-family:"Cambria Math","STIX Two Math","Latin Modern Math",serif;font-size:1.08em}
.m.raw{font:.85em var(--mono)}
code,pre{font-family:var(--mono);font-size:.86em}
pre{margin:0 0 1rem;overflow-x:auto;padding:.6rem .75rem;background:var(--bg);border-radius:3px}
.xref{color:var(--accent);border-bottom:1px dotted currentColor}
a{color:var(--accent)}
.table-wrap{overflow-x:auto;margin:0 0 1rem}
table{border-collapse:collapse;width:100%;font-family:var(--sans);font-size:.88rem}
th,td{text-align:left;vertical-align:top;border:1px solid var(--rule);padding:.4rem .55rem}
tr.ins td,tr.ins th{background:var(--ins-bg)}
tr.del td,tr.del th{background:var(--del-bg)}
tr.ins ins,tr.del del{background:none;padding:0}
.stub{font:italic .84rem var(--sans);color:var(--muted);background:var(--mv-bg);padding:.3rem .6rem;border-radius:3px}
figure{margin:0 0 1rem;text-align:center}
figure img{max-width:min(100%,44rem);background:#fff;border-radius:3px}
figcaption{font:.82rem var(--sans);color:var(--muted);margin-top:.3rem}
.clean del,.clean .del,.clean .stub{display:none}
.clean ins,.clean p.ins,.clean .eq.ins,.clean pre.ins,.clean tr.ins td,.clean tr.ins th{background:none;color:inherit;text-decoration:none;padding-inline:0}
.clean .tag{display:none}
"""

JS = """
function renderMath(){document.querySelectorAll('.m').forEach(function(el){try{
el.innerHTML=katex.renderToString(el.getAttribute('data-tex'),{displayMode:el.hasAttribute('data-display'),output:'mathml',throwOnError:false,strict:false})
}catch(e){el.classList.add('raw')}})}
function show(name){document.querySelectorAll('.view').forEach(function(v){v.hidden=v.id!==name});
document.querySelectorAll('.seg button').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.view===name))})}
document.querySelectorAll('.seg button').forEach(function(b){b.addEventListener('click',function(){show(b.dataset.view)})});
document.getElementById('clean').addEventListener('change',function(e){document.querySelectorAll('.sheet').forEach(function(s){s.classList.toggle('clean',e.target.checked)})});
if(window.katex){renderMath()}else{document.querySelectorAll('.m').forEach(function(el){el.classList.add('raw')})}
"""

PAGE = f"""<title>{SHORT_NAME} Redline</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400&family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Serif:wght@400;600&display=swap">
<style>{CSS}</style>
<div class="wrap">
<header>
<p class="eyebrow">SWAT+ theory documentation · {BADGE}</p>
<h1>{PAGE_NAME}</h1>
<p class="sub">{SUB} Code facts are from SWAT+ commit 6f515368. GitBook's own renderer may lay the math out differently.</p>
</header>
<div class="controls">
{SEG}
<label><input type="checkbox" id="clean"> Hide removed text</label>
</div>
<p class="legend"><span><del>Removed text</del></span><span><ins>Added text</ins></span><span class="xref">Link to another GitBook page</span></p>
<section class="view" id="v-original">
<p class="count">{stat_line(full_stats)}</p>
<article class="sheet">{full_html}</article>
</section>
{TRIAL_SECTION}
</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.js"></script>
<script>{JS}</script>
"""
Path(OUT).write_text(PAGE, encoding="utf-8")
print("wrote", OUT, len(PAGE), "bytes")
print("del:", full_html.count("<del>"), "ins:", full_html.count("<ins>"), "| trial del:", trial_html.count("<del>"), "ins:", trial_html.count("<ins>"))
