"""Equation-inventory pilot: find every equation in a sample of the literature release,
merge duplicates, and compare them with the SWAT+ equations we already have.

Runs entirely against ANT (see ant.py); Claude only reads the summary it writes.

Stages (each caches its output under reports/equation_pilot/, so a rerun resumes):
  sample    N random completed papers, plus a few seeded with well-known SWAT equations
  pages     every page's extracted text from the literature release
  detect    flag pages that look like they hold equations (rules, no AI); a random
            sample of unflagged pages also goes to the model, to measure what the rules miss
  extract   every flagged page is read twice, by Chandra OCR from the page image (keeps
            exponents and fractions) and from the PDF text layer (exact characters), and
            gemma4:26b writes out each equation as JSON from both readings
  dedupe    group the same equation across papers: exact LaTeX match, then embedding
            neighbours judged by gemma4:26b
  compare   each unique equation a watershed model could use vs the GitBook theory equations
            mapped to SWAT+ code, judged by gpt-oss:120b (have / variant / new / unclear);
            "new" ones are also checked against the SWAT+ source search
  report    CSVs for review plus summary.md

Usage:
    python scripts/equation_pilot/pilot.py --papers 95
    python scripts/equation_pilot/pilot.py --redo compare   # rerun that stage and later ones
    # Collect every equation in the release, no comparison; rerun the same command after any stop:
    python scripts/equation_pilot/pilot.py --all --collect-only --out reports/equation_collection

A dropped connection (SSH tunnel, VPN, ANT busy) pauses the run until ANT answers again; every page is
saved as it is read, so a stopped run resumes where it left off.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import random
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ant  # noqa: E402
import numeric  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "equation_pilot"
DOC_BUILDER = Path.home() / "swatplus-doc-builder"
THEORY_CSV = DOC_BUILDER / "docs" / "equation_inventory" / "gitbook_theoretical_equations.csv"
EQ_MAP = DOC_BUILDER / "overlays" / "equation_map.json"

STAGES = ["sample", "pages", "detect", "extract", "dedupe", "compare", "report"]
SEED = 20261102
MAX_WORK_ID = 14200   # work ids run to about the release size; ids that miss are skipped
MAX_PAGES = 100       # per paper, so one long report cannot dominate the pilot
GEMMA_MODEL = "gemma4:26b"
GPT_MODEL = "gpt-oss:120b"

# Papers that should contain equations SWAT+ already has: a known-answer check.
SEED_QUERIES = {
    "MUSLE": "MUSLE sediment yield equation 11.8 Qsurf qpeak area HRU KUSLE CUSLE PUSLE LSUSLE",
    "SCS curve number": "SCS curve number runoff equation retention parameter S Rday - 0.2 S",
    "Penman-Monteith": "Penman-Monteith equation potential evapotranspiration aerodynamic resistance canopy resistance",
    "Hargreaves": "Hargreaves equation potential evapotranspiration extraterrestrial radiation temperature",
    "Manning": "Manning's equation channel flow velocity hydraulic radius slope roughness coefficient",
}

STAT_NAMES = re.compile(r"\b(NSE|Nash|KGE|Kling|PBIAS|percent bias|RMSE|RSR|p-factor|r-factor)\b", re.I)


# ---------------------------------------------------------------- small helpers

def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


class Appender:
    """Thread-safe JSONL appender, so long stages keep their progress if interrupted."""

    def __init__(self, path: Path):
        self.path, self.lock = path, threading.Lock()

    def add(self, row: dict) -> None:
        with self.lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def ask_json(base: str, model: str, prompt: str, system: str, max_tokens: int = 8000,
             reasoning_effort: str | None = None) -> dict | None:
    for temperature in (0.0, 0.3):
        try:
            return parse_json(ant.chat(base, model, prompt, system=system, json_mode=True,
                                       max_tokens=max_tokens, temperature=temperature,
                                       reasoning_effort=reasoning_effort))
        except (json.JSONDecodeError, ValueError):
            continue
        except requests.HTTPError:
            return None   # 4xx, e.g. a prompt over the context window: give up on this item, keep going
    return None


def first_list(d) -> list:
    """The first list of dicts inside a tool result (tools name it 'results', 'ranked', ...)."""
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for v in d.values():
            if isinstance(v, list) and (not v or isinstance(v[0], dict)):
                return v
    return []


class Timer:
    def __init__(self):
        path = OUT / "timings.json"
        self.data = json.loads(path.read_text()) if path.exists() else {}

    def record(self, stage: str, seconds: float, **counts) -> None:
        self.data[stage] = {"seconds": round(seconds, 1), **counts}
        (OUT / "timings.json").write_text(json.dumps(self.data, indent=1))


# ---------------------------------------------------------------- stages

def paper_meta(wid, why: str, seed_page=None) -> dict | None:
    """Metadata for one completed paper (None for a missing id or a paper not completed), so every
    equation can be linked back: title, authors, journal, year, DOI, and the PDF checksum for page links."""
    mcp = mcp_local()
    try:
        d = mcp.call("get_literature_pdf", paper=wid, pages="1")
    except RuntimeError:
        return None
    if not isinstance(d, dict) or d.get("processing_status") != "completed":
        return None
    p = {"work_id": d["work_id"], "title": d.get("title"), "doi": d.get("doi"),
         "year": d.get("publication_year"), "page_count": d.get("page_count"),
         "sha256": d.get("sha256"), "why": why, "seed_page": seed_page}
    add_record_meta(mcp, p)
    return p


def add_record_meta(mcp: ant.Mcp, p: dict) -> None:
    try:
        w = mcp.call("read_literature_record", work_id=p["work_id"], sections=["work"])["sections"]["work"]
    except (RuntimeError, KeyError, TypeError):
        w = {}
    p["authors"] = (w.get("authors") or "").strip("; ")
    p["venue"] = w.get("venue")
    p["language"] = w.get("language")
    # The release lacks authors for about half the papers and a DOI or title for some, but every PDF has
    # a file name like "2005_Chaplot_JHydrol_impact-dem-mesh-size-....pdf": year, first author, journal.
    p["source_file"] = w.get("file_name")
    m = re.match(r"(\d{4})_", p["source_file"] or "")
    if not p.get("year") and m:
        p["year"] = int(m.group(1))


def stage_all_papers(workers: int) -> list[dict]:
    """Every completed paper in the release. Ids run a little past works_total, so keep going until a
    long run of ids misses."""
    total = ant.Mcp().call("literature_status")["works_total"]
    papers, wid, misses = [], 1, 0
    with ThreadPoolExecutor(workers) as pool:
        while misses < 500 or wid <= total:
            ids = list(range(wid, wid + 200))
            wid += 200
            ids_done = list(pool.map(lambda i: (i, paper_meta(i, "all")), ids))
            for i, p in ids_done:
                misses = 0 if p else misses + 1
                if p:
                    papers.append(p)
            print(f"[{time.strftime('%H:%M:%S')}] ids to {wid - 1}: {len(papers)} completed papers", flush=True)
    return papers


def stage_sample(mcp: ant.Mcp, n_random: int, n_seeds: int) -> list[dict]:
    papers, seen = [], set()

    def meta(wid, why, seed_page=None):
        p = paper_meta(wid, why, seed_page)
        if not p or p["work_id"] in seen:
            return None
        seen.add(p["work_id"])
        return p

    for name, query in list(SEED_QUERIES.items())[:n_seeds]:
        for hit in first_list(mcp.call("search_literature", query=query, top_k=5)):
            m = re.search(r"\d+", str(hit.get("page") or hit.get("citation") or ""))
            p = meta(hit.get("work_id"), f"seed: {name}", int(m.group()) if m else None)
            if p:
                papers.append(p)
                break

    rng, tries = random.Random(SEED), 0
    while sum(p["why"] == "random" for p in papers) < n_random and tries < n_random * 20:
        tries += 1
        p = meta(rng.randint(1, MAX_WORK_ID), "random")
        if p:
            papers.append(p)
    return papers


def stage_pages(papers: list[dict], workers: int) -> int:
    pdir = OUT / "pages"
    pdir.mkdir(exist_ok=True)

    def fetch(p):
        path = pdir / f"{p['work_id']}.json"
        if path.exists():
            return len(json.loads(path.read_text(encoding="utf-8")))
        last = min(p.get("page_count") or MAX_PAGES, MAX_PAGES)
        pages = []
        for a in range(1, last + 1, 25):
            b = min(a + 24, last)
            try:
                d = mcp_local().call("read_literature_pages", paper=p["work_id"], pages=f"{a}-{b}")
                pages += [{"page": x["page"], "label": x.get("page_label"), "text": x.get("text") or ""}
                          for x in d.get("pages", [])]
            except RuntimeError as e:
                pages.append({"page": a, "label": None, "text": "", "error": str(e)[:300]})
        path.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
        return len(pages)

    with ThreadPoolExecutor(workers) as pool:
        return sum(pool.map(fetch, papers))


EQNUM_TAIL = re.compile(r"\(\s*[A-Z]?\d{1,3}(?:[.\-]\d{1,3})?[a-z]?\s*\)\s*$")
EQNUM_ALONE = re.compile(r"^\(\s*[A-Z]?\d{1,3}(?:[.\-]\d{1,3})?[a-z]?\s*\)$")
MATH_CHARS = re.compile(r"[α-ωΑ-Ω∑∏∫√∂∆Δ≤≥≈×÷·±∞⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉]")
PRIVATE_USE = re.compile(r"[\ue000-\uf8ff\ufffd]")
WHERE = re.compile(r"^(where|in which|with)\b", re.I)
# "X = <something symbolic>", anywhere in the text: the right side starts with a letter, Greek
# letter, bracket or operator, so reported values such as "NSE = 0.82" do not count.
EQ_SPOT = re.compile(r"[A-Za-zα-ωΑ-Ω\)\]}_]\s*=\s*[-−(\[{]?\s*[A-Za-zα-ωΑ-Ω∑∏∫√∂∆Δ\\]")
EQ_REF = re.compile(r"\b(Eqs?|Equations?)\.?\s*[\[(]?\s*\d", re.I)


def page_signals(text: str) -> dict:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    long_words = lambda l: len(re.findall(r"[A-Za-z]{4,}", l))  # noqa: E731
    eq_lines = [l for l in lines if "=" in l and len(l) < 160 and long_words(l) < 8]
    eqnum = sum(1 for l in lines if EQNUM_ALONE.match(l)
                or (EQNUM_TAIL.search(l) and ("=" in l or MATH_CHARS.search(l))))
    where = sum(1 for l in lines if WHERE.match(l))
    short = sum(1 for l in lines if len(l) <= 3)
    pua = len(PRIVATE_USE.findall(text))
    eq_spots = len(EQ_SPOT.findall(text))
    eq_refs = len(EQ_REF.findall(text))
    reasons = [name for name, hit in [
        ("numbered", eqnum >= 1),
        ("eq_lines", len(eq_lines) >= 2 or (where >= 1 and len(eq_lines) >= 1)),
        ("symbolic_equals", eq_spots >= 1),
        # Text that cites "Eq. [2]" but has no "=" at all: the equations are likely images
        # (scanned papers, or a text layer flattened to one line).
        ("eq_ref_no_text", eq_refs >= 1 and "=" not in text),
    ] if hit]
    scrambled = (short >= 12 and short / max(len(lines), 1) > 0.2) or pua >= 3
    return {"eqnum": eqnum, "eq_lines": len(eq_lines), "where": where, "eq_spots": eq_spots,
            "eq_refs": eq_refs, "short_lines": short, "private_use": pua, "reasons": reasons,
            "flagged": bool(reasons), "scrambled": scrambled}


def stage_detect(papers: list[dict], n_probe: int) -> list[dict]:
    rows, unflagged = [], []
    for p in papers:
        for pg in json.loads((OUT / "pages" / f"{p['work_id']}.json").read_text(encoding="utf-8")):
            if not pg["text"].strip():
                continue
            s = page_signals(pg["text"])
            row = {"work_id": p["work_id"], "page": pg["page"], **s, "probe": False}
            (rows if s["flagged"] else unflagged).append(row)
    rng = random.Random(SEED)
    for row in rng.sample(unflagged, min(n_probe, len(unflagged))):
        row["probe"] = True
        rows.append(row)
    return rows


EXTRACT_SYSTEM = "You extract equations from one page of a scientific paper about watershed and hydrological modelling. Reply with JSON only."

EXTRACT_PROMPT = """Page {page} of "{title}".

List every mathematical equation or formula on this page that defines or computes a quantity
(display equations, and inline formulas such as "Q = a P^b"). Skip plain reported values
(e.g. "NSE = 0.82", "R2 = 0.9", "slope = 2%"), inequalities and constraints (e.g. "X >= 0"),
set definitions, citations, units on their own, and anything in a reference list.

For each equation give:
- "number": its printed equation number, or null
- "latex": the equation in LaTeX, as faithful to the page as possible; keep every exponent,
  subscript, bracket and fraction exactly where the page puts it
- "computes": a short phrase naming what it calculates, e.g. "surface runoff (SCS curve number)"
- "variables": [{{"symbol": ..., "meaning": ..., "units": ...}}] from the page's own definitions
  (the "where ..." text); leave out symbols the page does not define
- "kind": one of
    "process": a physical, chemical, biological or management process, flux, storage or property
    "definition": a simple ratio or naming of terms
    "empirical_fit": a regression fitted to one study's own data, e.g. "yield = 0.014 (ET - 44)"
    "method": a step of a numerical, optimisation, calibration, sampling or uncertainty method
    "statistic": a performance metric or its parts (NSE, R2, PBIAS, RMSE, KGE and its alpha,
                 beta and r terms ...)
    "unit_conversion" or "other"
- "model_relevant": true if a watershed, water-quality or crop model could use this equation to
  compute a process, flux, storage, property or parameter (runoff, evapotranspiration, erosion,
  nutrient cycling, plant growth, routing, soil or water properties ...); false for method steps,
  performance metrics, study-specific fits, bibliometrics and other analysis of the study itself
- "readable": false if the page is too scrambled to be sure of the equation, else true

Also give "page_scrambled": true if the mathematical text on the page looks garbled (symbols split
across lines, missing operators, stray characters).

Return {{"equations": [...], "page_scrambled": true|false}}. With no equations, return
{{"equations": [], "page_scrambled": false}}.

{readings}"""

ONE_READING = """PAGE TEXT:
<<<
{text}
>>>"""

TWO_READINGS = """Two readings of the same page follow.
READING A comes from the page image (OCR). It keeps the layout of equations (exponents,
subscripts, fractions, brackets) but can misread single characters.
READING B is the PDF's own text layer. Its characters are exact, but superscripts, subscripts,
square roots and fraction bars are often lost or moved, so an exponent or root can end up on the
wrong term or vanish.
Copy each equation from READING A. Use READING B only to correct a single letter or digit that A
clearly misread. Never take an exponent, root, bracket or fraction from B when A shows it.

READING A (page image):
<<<
{ocr}
>>>

READING B (text layer):
<<<
{text}
>>>"""


def ocr_text(chandra_html: str) -> str:
    t = re.sub(r"</(div|p|h\d|li|tr)>", "\n", chandra_html)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"[ \t]+", " ", html.unescape(t)).strip()


def page_png(work_id: int, page: int, render: str) -> bytes:
    """One original page as a 200-dpi PNG. "local" downloads that page as a PDF and renders it here;
    on 2026-11-02 ANT's own renderer failed for every paper ("PDFium: Data format error")."""
    if render == "ant":
        im = mcp_local().call("get_literature_page_image", paper=work_id, page=page, dpi=200)
        return ant.get_bytes(im["download_url"])
    d = mcp_local().call("get_literature_pdf", paper=work_id, pages=str(page))
    return ant.render_png(ant.get_bytes(d["download_url"]), dpi=200)


def stage_extract(papers: list[dict], detect: list[dict], workers: int, ocr_cap: int | None,
                  render: str, snapshot_every: int) -> dict:
    by_id = {p["work_id"]: p for p in papers}
    texts = {}
    for p in papers:
        for pg in json.loads((OUT / "pages" / f"{p['work_id']}.json").read_text(encoding="utf-8")):
            texts[(p["work_id"], pg["page"])] = pg["text"]

    raw_path = OUT / "extract_raw.jsonl"
    # Pages that hit an unexpected error are retried on the next run; everything else is kept.
    done = {(r["work_id"], r["page"]) for r in read_jsonl(raw_path) if not r.get("error")}
    ocr_dir = OUT / "ocr"   # Chandra's reading of each page, so a rerun does not OCR again
    ocr_dir.mkdir(exist_ok=True)
    log = Appender(raw_path)
    calls = Counter()

    def read_page(r):
        try:
            _read_page(r)
        except Exception as e:   # one bad page must not stop a multi-day run
            calls["page_errors"] += 1
            log.add({"work_id": r["work_id"], "page": r["page"], "source": "text", "probe": r["probe"],
                     "ok": False, "error": f"{type(e).__name__}: {e}"[:300], "equations": []})
        if snapshot_every and calls["gemma_extract"] and calls["gemma_extract"] % snapshot_every == 0:
            with log.lock:
                write_equations_csv(final_equations(papers), papers, OUT / "equations_so_far.csv")

    def _read_page(r):
        """Flagged pages: OCR the page image and give gemma both readings. Probes (pages the
        rules did not flag) only need to show whether an equation is there, so text alone."""
        work_id, page = r["work_id"], r["page"]
        if (work_id, page) in done:
            return
        text, ocr, ocr_error = texts[(work_id, page)], None, None
        cached = ocr_dir / f"{work_id}_{page}.txt"
        if not r["probe"] and cached.exists():
            ocr = cached.read_text(encoding="utf-8")
        elif not r["probe"] and (ocr_cap is None or calls["chandra_ocr"] < ocr_cap):
            try:
                res = ant.ocr_png(page_png(work_id, page, render))
                calls["chandra_ocr"] += 1
                if res.get("error"):
                    raise RuntimeError(f"{res.get('error_type')}: {res['error']}")
                ocr = ocr_text(res["text"])
                cached.write_text(ocr, encoding="utf-8")
            except Exception as e:
                ocr_error = str(e)[:300]
                calls["ocr_failed"] += 1
        readings = (TWO_READINGS.format(ocr=ocr[:12000], text=text[:12000]) if ocr
                    else ONE_READING.format(text=text[:14000]))
        t0 = time.time()
        d = ask_json(ant.GEMMA, GEMMA_MODEL,
                     EXTRACT_PROMPT.format(page=page, title=by_id[work_id]["title"], readings=readings),
                     EXTRACT_SYSTEM, reasoning_effort="none")
        calls["gemma_extract"] += 1
        log.add({"work_id": work_id, "page": page, "source": "image+text" if ocr else "text",
                 "probe": r["probe"], "reasons": r.get("reasons"), "ocr_error": ocr_error,
                 "ok": d is not None, "seconds": round(time.time() - t0, 1),
                 "page_scrambled": bool(d and d.get("page_scrambled")),
                 "equations": (d or {}).get("equations") or []})

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(read_page, detect))
    return {"pages_sent": len(detect), **calls}


_tls = threading.local()


def mcp_local() -> ant.Mcp:
    """One MCP session per worker thread."""
    if not hasattr(_tls, "mcp"):
        _tls.mcp = ant.Mcp()
    return _tls.mcp


def final_equations(papers: list[dict]) -> list[dict]:
    """One row per equation found on a page."""
    by_id = {p["work_id"]: p for p in papers}
    best = {(r["work_id"], r["page"]): r for r in read_jsonl(OUT / "extract_raw.jsonl")}
    rows = []
    for (work_id, page), r in sorted(best.items()):
        for i, e in enumerate(r["equations"]):
            if not isinstance(e, dict) or not (e.get("latex") or "").strip():
                continue
            kind = e.get("kind") or "other"
            if kind != "statistic" and STAT_NAMES.search(f"{e.get('computes', '')} {e.get('latex', '')}"):
                kind = "statistic"
            rows.append({"eq_uid": f"{work_id}:p{page}:{i}", "work_id": work_id, "page": page,
                         "title": by_id[work_id]["title"], "year": by_id[work_id]["year"],
                         "doi": by_id[work_id]["doi"], "authors": by_id[work_id].get("authors"),
                         "venue": by_id[work_id].get("venue"), "probe": r["probe"], "source": r["source"],
                         "number": e.get("number"), "latex": e["latex"].strip(),
                         "computes": (e.get("computes") or "").strip(), "variables": e.get("variables") or [],
                         "kind": kind, "readable": e.get("readable") is not False,
                         "model_relevant": e.get("model_relevant") is not False and kind != "statistic"})
    return rows


def norm_latex(s: str) -> str:
    s = re.sub(r"\\(left|right|displaystyle|quad|qquad)", "", s)
    s = re.sub(r"\\[,;!:]", "", s)
    s = re.sub(r"\\(mathrm|text|textit|mathit|operatorname|mathbf|boldsymbol)\s*\{([^{}]*)\}", r"\2", s)
    s = s.replace("\\cdot", "*").replace("\\times", "*")
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"\{(\w)\}", r"\1", s)
    return s.lower()


def eq_text(e: dict) -> str:
    vs = "; ".join(f"{v.get('symbol')}: {v.get('meaning')}" for v in e["variables"] if isinstance(v, dict))
    return f"{e['computes']}: {e['latex']}" + (f" (where {vs})" if vs else "")


def embed_all(texts: list[str], marker: str = "passage: ") -> np.ndarray:
    """Unit vectors from nemotron-embed, which expects a "query: " or "passage: " marker."""
    vecs = []
    for i in range(0, len(texts), 64):
        vecs += ant.embed([marker + t[:4000] for t in texts[i:i + 64]])
    a = np.asarray(vecs, dtype=np.float32)
    return a / np.linalg.norm(a, axis=1, keepdims=True)


PAIR_PROMPT = """Two equations from different scientific papers.

A: computes {a_comp}
   {a_tex}
   variables: {a_vars}

B: computes {b_comp}
   {b_tex}
   variables: {b_vars}

Are these the same equation? Notation, symbol names and algebraic arrangement may differ.
"same": the same relationship (same terms and constants, possibly rearranged or renamed)
"variant": the same process but a different form, different coefficients or extra terms
"different": they compute different things

Return {{"verdict": "same|variant|different", "reason": "<one sentence>"}}"""


def stage_dedupe(eqs: list[dict], workers: int, auto_same: float, pair_low: float, max_pairs: int) -> dict:
    parent = list(range(len(eqs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(i)] = find(j)

    first = {}
    for i, e in enumerate(eqs):
        k = (e["kind"] == "statistic", norm_latex(e["latex"]))
        if k in first:
            union(i, first[k])
        else:
            first[k] = i
    exact_merges = len(eqs) - len(first)

    idx = [i for i, e in enumerate(eqs) if e["kind"] not in ("statistic", "unit_conversion")]
    vec = embed_all([eq_text(eqs[i]) for i in idx]) if idx else np.zeros((0, 1), dtype=np.float32)
    np.save(OUT / "eq_vectors.npy", vec.astype(np.float16))

    # Nearest neighbours a block of rows at a time: the full similarity matrix for ~90,000 equations
    # would be about 32 GB.
    pairs, similar = set(), defaultdict(list)
    for start in range(0, len(idx), 1024):
        block = vec[start:start + 1024] @ vec.T
        k = min(8, block.shape[1])
        top = np.argpartition(-block, k - 1, axis=1)[:, :k]
        for row in range(block.shape[0]):
            a, n = start + row, 0
            for b in sorted(top[row], key=lambda c: -block[row, c]):
                s = float(block[row, b])
                if s < pair_low or n >= 3:
                    break
                if b == a:
                    continue
                ea, eb = eqs[idx[a]], eqs[idx[b]]
                if ea["work_id"] == eb["work_id"] and ea["page"] == eb["page"]:
                    continue
                pairs.add((min(idx[a], idx[b]), max(idx[a], idx[b]), s))
                similar[idx[a]].append(f"{eb['eq_uid']} ({s:.2f})")
                n += 1

    auto = [(i, j, s) for i, j, s in pairs if s >= auto_same]
    for i, j, _ in auto:
        union(i, j)
    below = sorted([(i, j, s) for i, j, s in pairs if s < auto_same and find(i) != find(j)],
                   key=lambda x: -x[2])
    to_judge = below[:max_pairs]

    def judge(p):
        i, j, s = p
        a, b = eqs[i], eqs[j]
        vars_ = lambda e: "; ".join(f"{v.get('symbol')}={v.get('meaning')}" for v in e["variables"]  # noqa: E731
                                    if isinstance(v, dict)) or "not defined"
        d = ask_json(ant.GEMMA, GEMMA_MODEL, PAIR_PROMPT.format(
            a_comp=a["computes"], a_tex=a["latex"], a_vars=vars_(a),
            b_comp=b["computes"], b_tex=b["latex"], b_vars=vars_(b)), EXTRACT_SYSTEM, max_tokens=3000,
            reasoning_effort="none")
        return {"a": a["eq_uid"], "b": b["eq_uid"], "cos": round(s, 4),
                "verdict": (d or {}).get("verdict"), "reason": (d or {}).get("reason")}

    t0 = time.time()
    with ThreadPoolExecutor(workers) as pool:
        judged = list(pool.map(judge, to_judge))
    uid = {e["eq_uid"]: n for n, e in enumerate(eqs)}
    for r in judged:
        if r["verdict"] == "same":
            union(uid[r["a"]], uid[r["b"]])
    write_jsonl(OUT / "pairs_judged.jsonl", judged)

    for n, e in enumerate(eqs):
        e["cluster"] = find(n)
        e["similar"] = similar.get(n, [])
    write_jsonl(OUT / "equations.jsonl", eqs)
    return {"equations": len(eqs), "exact_merges": exact_merges, "candidate_pairs": len(pairs),
            "auto_merged_pairs": len(auto), "pairs_judged": len(judged),
            "pairs_not_judged_over_cap": len(below) - len(judged),
            "verdicts": dict(Counter(r["verdict"] for r in judged)),
            "judge_seconds": round(time.time() - t0, 1),
            "clusters": len({e["cluster"] for e in eqs})}


def load_refs() -> list[dict]:
    maps = {m["equation_id"]: m for m in json.loads(EQ_MAP.read_text(encoding="utf-8"))["mappings"]}
    refs, seen = [], set()
    with THEORY_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            # Unnumbered formulas (MUSLE, the soil water balance, ...) have no equation_id.
            rid = r["equation_id"] or r["inventory_id"]
            if not r["formula_latex"].strip() or rid in seen:
                continue
            seen.add(rid)
            m = maps.get(r["equation_id"], {})
            refs.append({"id": rid, "title": r["page_title"], "latex": r["formula_latex"],
                         "label": m.get("label", ""), "routine": m.get("routine", ""),
                         "source_lines": m.get("source_lines", ""), "map_status": m.get("status", "")})
    return refs


COMPARE_PROMPT = """A published paper gives this equation:
  computes: {comp}
  LaTeX: {tex}
  variables: {vars}

These are the closest equations in the SWAT+ theoretical documentation. Each id is mapped to
the SWAT+ Fortran routine shown.
{cands}

Decide:
"have": one of them is the same equation: the same terms combined the same way, with the same
        exponents and constants (symbols, arrangement and a stated unit conversion may differ)
"variant": one of them computes the same quantity for the same part of the system, but the
           paper's equation has a different form, different coefficients or extra terms
"new": none of them computes this quantity for this part of the system
"unclear": the paper's equation looks incomplete or garbled, so it cannot be compared reliably

Return {{"label": "have|variant|new|unclear", "match": "<id or null>", "reason": "<one sentence>"}}"""

NUMERIC_PROMPT = """Two equations that may be the same.

P (from a published paper): computes {comp}
  {p_tex}
  variables: {p_vars}

R (SWAT+ theoretical documentation, "{r_title}"):
  {r_tex}

Write the right-hand side of each as a Python expression for its left-hand quantity, using ONE
shared set of input names: when P and R use different symbols for the same input (e.g. Q_surf and
Q_i for surface runoff), give it the same name in both. Inputs that appear in only one equation
still get a name. Use only numbers, input names, + - * / **, parentheses and exp, log, log10, sqrt,
sin, cos, tan, abs, min, max, pi. A sum over i of one term may be written as that term. If the
left-hand sides are different quantities, or either equation cannot be written this way, set
"comparable" to false.

Return {{"comparable": true|false, "inputs": [...], "p": "<expression>", "r": "<expression>",
"note": "<one sentence>"}}"""

CODE_PROMPT = """A published paper gives this equation, which is not in the SWAT+ theoretical documentation:
  computes: {comp}
  LaTeX: {tex}

Search results from the SWAT+ source code and documentation:
{hits}

Does SWAT+ implement this same equation in any of these results? Answer "yes" only if a result
computes this same quantity with the same functional form; a shared variable name, a generic
constraint or a related calculation is not enough.
Return {{"in_swat": "yes|no|unclear", "where": "<file or null>", "reason": "<one sentence>"}}"""


def apply_numeric(r: dict) -> None:
    """Final label from the judge's label plus the numeric check of its match."""
    checks = r.get("numeric") or []
    if not checks:
        return
    first, kind = checks[0], numeric.classify(checks[0])
    first["class"] = kind
    if kind in ("identical", "near_identical"):
        r["label"], r["match"] = "have", first["ref"]
        if kind == "near_identical":
            r["reason"] = f"same equation up to rounded constants (numeric check); judge: {r.get('reason')}"
    elif r["judge_label"] == "have" and kind == "proportional":
        r["label"] = "variant"
        r["reason"] = f"same form, differs by a constant factor {first['factor']} (units?)"
    elif r["judge_label"] == "have" and kind == "different":
        r["label"] = "check"   # judge and arithmetic disagree: a person decides


def stage_compare(eqs: list[dict], workers: int, max_code_checks: int) -> dict:
    refs = load_refs()
    ref_vec = embed_all([f"{r['title']}: {r['label']}. {r['latex']}" for r in refs])

    clusters = defaultdict(list)
    for e in eqs:
        clusters[e["cluster"]].append(e)
    reps = {}
    for c, members in clusters.items():
        reps[c] = max(members, key=lambda e: (e["readable"], e["source"] == "image+text", len(e["variables"])))
    # Only equations a watershed model could use go to the judge. The gate is model_relevant, not kind:
    # gemma tagged Penman-Monteith "method" and roughness-length relations "empirical_fit" in run 2.
    process = [c for c in clusters if reps[c]["kind"] not in ("statistic", "unit_conversion")
               and reps[c].get("model_relevant", True)]
    rep_vec = dict(zip(process, embed_all([eq_text(reps[c]) for c in process], marker="query: ")))

    def compare(c):
        rep = reps[c]
        if c not in rep_vec:
            label = rep["kind"] if rep["kind"] in ("statistic", "unit_conversion", "method", "empirical_fit") \
                else "not_model_relevant"
            return {"cluster": c, "label": label, "match": None, "reason": "not compared"}
        top = np.argsort(-(ref_vec @ rep_vec[c]))[:6]
        cands = "\n".join(f"[{refs[k]['id']}] {refs[k]['title']} | {refs[k]['label']} | routine "
                          f"{refs[k]['routine'] or '?'} | {refs[k]['latex']}" for k in top)
        vars_ = "; ".join(f"{x.get('symbol')}={x.get('meaning')}" for x in rep["variables"]
                          if isinstance(x, dict)) or "not defined"
        d = ask_json(ant.GPT_OSS, GPT_MODEL, COMPARE_PROMPT.format(
            comp=rep["computes"], tex=rep["latex"], vars=vars_, cands=cands), EXTRACT_SYSTEM)
        return {"cluster": c, "label": (d or {}).get("label") or "judge_failed",
                "match": (d or {}).get("match"), "reason": (d or {}).get("reason"),
                "nearest": [refs[k]["id"] for k in top[:3]]}

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(compare, list(clusters)))

    # The judge's label changed between runs on the same equations, so a numeric check settles it:
    # gpt-oss pairs the variables and writes both sides as expressions, numeric.compare evaluates them.
    ref_by_id = {r["id"]: r for r in refs}

    def numeric_check(r):
        # Only the judge's own match is checked. In run 5, checking "new" equations against their two
        # nearest references took 422 calls (43 min per 100 papers) and turned none of them into "have".
        if r["label"] in ("have", "variant") and r.get("match"):
            targets = [str(r["match"]).strip("[] ")]
        else:
            return
        rep, checks = reps[r["cluster"]], []
        vars_ = "; ".join(f"{x.get('symbol')}={x.get('meaning')}" for x in rep["variables"]
                          if isinstance(x, dict)) or "not defined"
        for rid in targets:
            ref = ref_by_id.get(rid)
            if not ref:
                continue
            d = ask_json(ant.GPT_OSS, GPT_MODEL, NUMERIC_PROMPT.format(
                comp=rep["computes"], p_tex=rep["latex"], p_vars=vars_, r_title=ref["title"], r_tex=ref["latex"]),
                EXTRACT_SYSTEM)
            if not d or not d.get("comparable"):
                checks.append({"ref": rid, "result": "not_comparable", "note": (d or {}).get("note")})
                continue
            try:
                res = numeric.compare(str(d.get("p")), str(d.get("r")), list(d.get("inputs") or []))
            except Exception as e:
                res = {"result": "error", "note": str(e)[:200]}
            checks.append({"ref": rid, **res, "p": d.get("p"), "r": d.get("r")})
        r["numeric"], r["judge_label"] = checks, r["label"]
        apply_numeric(r)

    t0 = time.time()
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(numeric_check, results))
    numeric_seconds = round(time.time() - t0, 1)

    new = [r for r in results if r["label"] == "new"][:max_code_checks]

    def code_check(r):
        rep = reps[r["cluster"]]
        try:
            hits = first_list(mcp_local().call("search_swat_corpus", query=rep["computes"] or rep["latex"], top_k=4))
        except Exception as e:
            r["code_check"] = f"search failed: {e}"[:200]
            return
        text = "\n".join(f"[{h.get('collection')}] {h.get('file_path')}\n{(h.get('text') or '')[:700]}" for h in hits)
        d = ask_json(ant.GPT_OSS, GPT_MODEL, CODE_PROMPT.format(comp=rep["computes"], tex=rep["latex"], hits=text),
                     EXTRACT_SYSTEM)
        r["code_check"] = (d or {}).get("in_swat")
        r["code_where"] = (d or {}).get("where")
        r["code_reason"] = (d or {}).get("reason")
        if r["code_check"] == "yes":
            r["label"] = "in_code_not_docs"

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(code_check, new))
    write_jsonl(OUT / "compare.jsonl", results)
    return {"clusters": len(results), "labels": dict(Counter(r["label"] for r in results)),
            "numeric_results": dict(Counter(c.get("class", c["result"]) for r in results
                                            for c in r.get("numeric", []))),
            "relabelled_by_numeric": {f"{a}->{b}": n for (a, b), n in Counter(
                (r["judge_label"], r["label"]) for r in results if r.get("judge_label")
                and r["judge_label"] != r["label"]).items()},
            "numeric_seconds": numeric_seconds, "code_checks": len(new), "references": len(refs)}


LABEL_ORDER = ["new", "in_code_not_docs", "check", "variant", "unclear", "have", "judge_failed", "not_model_relevant",
               "empirical_fit", "method", "statistic", "unit_conversion"]


EQUATION_COLUMNS = ["eq_uid", "group", "latex", "computes", "variables", "number", "kind", "model_relevant",
                    "readable", "read_from", "similar_to", "work_id", "page", "title", "authors", "venue", "year",
                    "doi", "source_file", "page_pdf"]


def write_equations_csv(eqs: list[dict], papers: list[dict], path: Path) -> None:
    """The collected equations, one row each, with what they compute, their variables, and the paper
    and page they came from (page_pdf opens that page on the ANT network)."""
    sha = {p["work_id"]: p["sha256"] for p in papers}
    by_id = {p["work_id"]: p for p in papers}
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(EQUATION_COLUMNS)
        for e in eqs:
            vars_ = "; ".join(f"{v.get('symbol')} = {v.get('meaning')}" + (f" [{v['units']}]" if v.get("units") else "")
                              for v in e["variables"] if isinstance(v, dict))
            p = by_id[e["work_id"]]
            w.writerow([e["eq_uid"], e.get("cluster", ""), e["latex"], e["computes"], vars_, e["number"], e["kind"],
                        e["model_relevant"], e["readable"], e["source"], "; ".join(e.get("similar", [])),
                        e["work_id"], e["page"], p.get("title"), p.get("authors"), p.get("venue"), p.get("year"),
                        p.get("doi"), p.get("source_file"),
                        f"{ant.ANT}/literature/pdf/{sha[e['work_id']]}/pages/{e['page']}"])
    tmp.replace(path)   # never leave a half-written table if the run stops here


def stage_report(papers: list[dict], timer: Timer) -> None:
    eqs = read_jsonl(OUT / "equations.jsonl")
    comp = {r["cluster"]: r for r in read_jsonl(OUT / "compare.jsonl")}
    sha = {p["work_id"]: p["sha256"] for p in papers}
    page_url = lambda e: f"{ant.ANT}/literature/pdf/{sha[e['work_id']]}/pages/{e['page']}"  # noqa: E731

    write_equations_csv(eqs, papers, OUT / "equations.csv")

    clusters = defaultdict(list)
    for e in eqs:
        clusters[e["cluster"]].append(e)
    rows = []
    for c, members in clusters.items():
        rep = max(members, key=lambda e: (e["readable"], e["source"] == "image+text", len(e["variables"])))
        r = comp.get(c, {})
        rows.append({"cluster": c, "label": r.get("label", "not_compared"),
                     "papers": len({m["work_id"] for m in members}), "occurrences": len(members),
                     "computes": rep["computes"], "latex": rep["latex"], "kind": rep["kind"],
                     "readable": rep["readable"], "match": r.get("match"), "reason": r.get("reason"),
                     "judge_label": r.get("judge_label"),
                     "numeric": "; ".join(f"{c['ref']}: {c['result']}" for c in r.get("numeric", [])),
                     "code_check": r.get("code_check"), "code_where": r.get("code_where"),
                     "example": f"{rep['work_id']} p{rep['page']}: {rep['title']}", "page_pdf": page_url(rep)})
    rank = {l: n for n, l in enumerate(LABEL_ORDER)}
    rows.sort(key=lambda r: (rank.get(r["label"], 99), -r["papers"]))
    with (OUT / "unique_equations.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["cluster"])
        w.writeheader()
        w.writerows(rows)

    # ---- summary
    detect = read_jsonl(OUT / "detect.jsonl")
    raw = read_jsonl(OUT / "extract_raw.jsonl")
    pages_total = sum(len(json.loads((OUT / "pages" / f"{p['work_id']}.json").read_text(encoding="utf-8")))
                      for p in papers)
    probes = [r for r in raw if r["probe"] and r["source"] == "text"]
    probe_hits = [r for r in probes if any(isinstance(e, dict) and e.get("kind") in ("process", "definition")
                                           for e in r["equations"])]
    random_ids = {p["work_id"] for p in papers if p["why"] in ("random", "all")}
    papers_with_eq = {e["work_id"] for e in eqs if e["kind"] not in ("statistic", "unit_conversion")}
    labels = Counter(r["label"] for r in rows)
    t = timer.data

    lines = [
        "# Equation pilot: summary",
        "",
        f"Literature release literature-20261029-final; {len(papers)} papers "
        f"({len(random_ids)} random, {len(papers) - len(random_ids)} seeded with known equations).",
        "",
        "## Counts",
        f"- Pages read: {pages_total}",
        f"- Pages the rules flagged as holding equations: {sum(not r['probe'] for r in detect)} "
        f"({sum(not r['probe'] for r in detect) / max(pages_total, 1):.0%})",
        f"- Rule misses: {len(probe_hits)} of {len(probes)} randomly probed unflagged pages had a process equation",
        f"- Flagged pages read from the page image as well as the text: "
        f"{sum(r['source'] == 'image+text' for r in raw)} (OCR failed: {sum(bool(r.get('ocr_error')) for r in raw)})",
        f"- Model replies that were not valid JSON: {sum(not r['ok'] for r in raw if r['source'] == 'text')}",
        f"- Equations found: {len(eqs)} ({dict(Counter(e['kind'] for e in eqs))})",
        f"- Equations marked unreadable after OCR: {sum(not e['readable'] for e in eqs)}",
        f"- Random papers with at least one non-statistic equation: {len(papers_with_eq & random_ids)} "
        f"of {len(random_ids)}",
        f"- Unique equations after merging duplicates: {len(rows)}",
        f"- Labels: {dict(labels)}",
        "",
        "## Duplicate merging",
        f"- {json.dumps(t.get('dedupe', {}))}",
        "",
        "## Known-answer check (seeded papers)",
    ]
    for p in papers:
        if not p["why"].startswith("seed"):
            continue
        found = [e for e in eqs if e["work_id"] == p["work_id"]]
        lab = Counter(comp.get(e["cluster"], {}).get("label") for e in found)
        lines.append(f"- {p['why']}: work {p['work_id']} ({p['year']}) {(p['title'] or '')[:90]} -> "
                     f"{len(found)} equations, labels {dict(lab)}")
        for e in found[:10]:
            r = comp.get(e["cluster"], {})
            lines.append(f"  - p{e['page']} {e['computes']}: `{e['latex'][:120]}` -> {r.get('label')} "
                         f"{r.get('match') or ''}")
    lines += ["", "## Time per stage (seconds)", ""]
    lines += [f"- {k}: {v}" for k, v in t.items()]
    if t and random_ids:
        model_secs = sum(t.get(k, {}).get("seconds", 0) for k in ("extract", "dedupe", "compare"))
        per_paper = model_secs / len(papers)
        lines += ["", f"Model time per paper at this concurrency: {per_paper:.0f} s. Straight-line scaling to "
                      f"14,126 papers: {per_paper * 14126 / 3600:.0f} hours (pair judging grows faster than "
                      f"linearly with more equations, so treat this as a floor)."]
    lines += ["", "## Sample of equations labelled new (for spot checks)", ""]
    for r in [r for r in rows if r["label"] == "new"][:15]:
        lines.append(f"- [{r['papers']} paper(s)] {r['computes']}: `{r['latex'][:140]}` ({r['example'][:90]})")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main

def main() -> None:
    global OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--papers", type=int, default=95, help="random papers (seeded ones are added)")
    ap.add_argument("--probe", type=int, default=40, help="unflagged pages sent to the model anyway")
    ap.add_argument("--workers", type=int, default=4, help="concurrent gemma requests")
    ap.add_argument("--judge-workers", type=int, default=2, help="concurrent gpt-oss requests")
    ap.add_argument("--ocr-cap", type=int, default=None, help="most page images to OCR (default: all flagged)")
    ap.add_argument("--render", choices=["local", "ant"], default="local",
                    help="render page images here (pypdfium2) or with ANT's get_literature_page_image")
    ap.add_argument("--auto-same", type=float, default=0.97, help="cosine above which duplicates merge unjudged")
    ap.add_argument("--pair-low", type=float, default=0.80, help="cosine below which pairs are not considered")
    ap.add_argument("--max-pairs", type=int, default=None,
                    help="near-duplicate pairs gemma judges (default 400, or 0 with --collect-only)")
    ap.add_argument("--all", action="store_true", help="every completed paper in the release, not a sample")
    ap.add_argument("--collect-only", action="store_true",
                    help="collect and group the equations; skip the comparison with SWAT+")
    ap.add_argument("--snapshot-every", type=int, default=500,
                    help="rewrite equations_so_far.csv after this many pages (0: never)")
    ap.add_argument("--max-code-checks", type=int, default=150)
    ap.add_argument("--seeds", type=int, default=len(SEED_QUERIES), help="how many seeded papers to add")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--redo", choices=STAGES, help="rerun this stage and every later one")
    args = ap.parse_args()

    OUT = args.out
    OUT.mkdir(parents=True, exist_ok=True)
    timer = Timer()
    redo_from = STAGES.index(args.redo) if args.redo else len(STAGES)
    mcp = ant.Mcp()

    def need(stage: str, path: Path) -> bool:
        return STAGES.index(stage) >= redo_from or not path.exists()

    def run(stage, fn):
        t0 = time.time()
        print(f"[{time.strftime('%H:%M:%S')}] {stage} ...", flush=True)
        counts = fn() or {}
        timer.record(stage, time.time() - t0, **counts)
        print(f"[{time.strftime('%H:%M:%S')}] {stage} done in {time.time() - t0:.0f}s {counts}", flush=True)

    def sample():
        papers = stage_all_papers(args.workers) if args.all else stage_sample(mcp, args.papers, args.seeds)
        write_jsonl(OUT / "papers.jsonl", papers)
        return {"papers": len(papers)}

    if need("sample", OUT / "papers.jsonl"):
        run("sample", sample)
    papers = read_jsonl(OUT / "papers.jsonl")
    if any("source_file" not in p for p in papers):   # paper lists made before this metadata was kept
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda p: add_record_meta(mcp_local(), p), [p for p in papers if "source_file" not in p]))
        write_jsonl(OUT / "papers.jsonl", papers)

    def pages():
        n = stage_pages(papers, args.workers)
        (OUT / "pages_done").write_text("ok")
        return {"pages": n}

    if need("pages", OUT / "pages_done"):
        run("pages", pages)

    def detect_():
        rows = stage_detect(papers, args.probe)
        write_jsonl(OUT / "detect.jsonl", rows)
        return {"flagged": sum(not r["probe"] for r in rows), "probes": sum(r["probe"] for r in rows)}

    if need("detect", OUT / "detect.jsonl"):
        run("detect", detect_)
    detect = read_jsonl(OUT / "detect.jsonl")

    def extract():
        if args.redo in ("sample", "pages", "detect", "extract"):
            (OUT / "extract_raw.jsonl").unlink(missing_ok=True)
        counts = stage_extract(papers, detect, args.workers, args.ocr_cap, args.render, args.snapshot_every)
        (OUT / "extract_done").write_text("ok")
        return counts

    if need("extract", OUT / "extract_done"):
        run("extract", extract)

    max_pairs = args.max_pairs if args.max_pairs is not None else (0 if args.collect_only else 400)
    if need("dedupe", OUT / "equations.jsonl"):
        eqs = final_equations(papers)
        run("dedupe", lambda: stage_dedupe(eqs, args.workers, args.auto_same, args.pair_low, max_pairs))
    eqs = read_jsonl(OUT / "equations.jsonl")

    if not args.collect_only and need("compare", OUT / "compare.jsonl"):
        run("compare", lambda: stage_compare(eqs, args.judge_workers, args.max_code_checks))

    run("report", lambda: stage_report(papers, timer))
    print(f"wrote {OUT / 'summary.md'}")


if __name__ == "__main__":
    main()
