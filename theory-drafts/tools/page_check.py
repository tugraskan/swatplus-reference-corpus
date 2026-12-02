"""Mechanical checks for theory pages: code links, Fortran snippets, local links, equation numbers, wording."""
import re
import subprocess
import sys
from pathlib import Path

def clean(p):
    s = str(p)
    return Path(s[4:]) if s.startswith("\\\\?\\") else Path(s)


docs_root, swat_repo, commit = clean(sys.argv[1]), sys.argv[2], sys.argv[3]
pages = [clean(p) for p in sys.argv[4:]]

LINK_RE = re.compile(r"blob/([0-9a-f]{7,40})/src/([A-Za-z0-9_]+\.f90)(?:#L(\d+)(?:-L(\d+))?)?")
EQNUM_RE = re.compile(r"\$\$\s+(\d:\d+\.\d+\.\d+)\s*$|^\s*\$\$.*\$\$\s+(\d:\d+\.\d+\.\d+)\s*$", re.M)
BANNED = re.compile(r"\b(ANT|RAG|Hermes|Laguna|firsthand|first-hand|we checked|our review|literature database)\b")
cache = {}


def src_lines(c, f):
    if (c, f) not in cache:
        p = subprocess.run(["git", "-C", swat_repo, "show", f"{c}:src/{f}"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        cache[(c, f)] = p.stdout.splitlines() if p.returncode == 0 else None
    return cache[(c, f)]


def norm(s):
    return "".join(s.split("!!")[0].split()).lower()


def eq_numbers(text):
    return sorted(set(re.findall(r"\$\$[^\n]*?\$\$\s+(\d:\d+\.\d+\.\d+)", text)))


for page in pages:
    text = page.read_text(encoding="utf-8")
    rel = page.relative_to(docs_root)
    issues = []
    # 1. code links
    links = [(m.start(), m[1], m[2], int(m[3]) if m[3] else None, int(m[4]) if m[4] else None)
             for m in LINK_RE.finditer(text)]
    for _, c, f, a, b in links:
        if not commit.startswith(c) and not c.startswith(commit[:7]):
            issues.append(f"code link {f} uses commit {c[:8]}, not the pinned one")
        lines = src_lines(commit, f)
        if lines is None:
            issues.append(f"code link: {f} does not exist at {commit[:8]}")
        elif a and (b or a) > len(lines):
            issues.append(f"code link: {f}#L{a}-L{b} past end of file ({len(lines)} lines)")
        elif a and not any(norm(x) for x in lines[a - 1:(b or a)]):
            issues.append(f"code link: {f}#L{a}{'-L' + str(b) if b else ''} covers only blank/comment lines")
    # 2. fortran blocks vs nearest preceding code link
    for m in re.finditer(r"```fortran\n(.*?)```", text, re.S):
        prior = [l for l in links if l[0] < m.start() and l[3]]
        if not prior:
            issues.append("fortran block with no preceding line link")
            continue
        _, _, f, a, b = prior[-1]
        lines = src_lines(commit, f) or []
        window = [norm(x) for x in lines[a - 1:(b or a)]]
        for bl in m[1].splitlines():
            n = norm(bl)
            if not n:
                continue
            if n not in window:
                where = [i + 1 for i, x in enumerate(lines) if norm(x) == n]
                issues.append(f"snippet line not in linked {f}#L{a}-L{b or a}: '{bl.strip()[:60]}'"
                              + (f" (found at line {where})" if where else " (NOT FOUND in file)"))
    # 3. local links
    for target in re.findall(r"\]\(((?:\.\./|\./)[^)#]+?)(?:#[^)]*)?\)", text):
        t = (page.parent / target).resolve()
        if not (t.exists() or t.with_suffix(".md").exists() or (t / "README.md").exists()):
            issues.append(f"broken local link: {target}")
    # 4. equation numbers vs the committed page
    orig = subprocess.run(["git", "-C", str(docs_root), "show", f"HEAD:{rel.as_posix()}"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    lost = sorted(set(eq_numbers(orig)) - set(eq_numbers(text)))
    added = sorted(set(eq_numbers(text)) - set(eq_numbers(orig)))
    if lost:
        issues.append(f"numbered equations missing vs original: {lost}")
    if added:
        issues.append(f"new numbered equations vs original: {added}")
    # 5. wording and math delimiters
    for w in sorted(set(BANNED.findall(text))):
        issues.append(f"review-process wording: '{w}'")
    if text.count("$$") % 2:
        issues.append("odd number of $$ delimiters")
    if re.search(r"(?<!\$)\$(?!\$)[^$\n]+(?<!\$)\$(?!\$)", text.replace("$$", "")):
        issues.append("single-$ inline math (GitBook needs $$)")
    print(f"## {rel.name}: {len(links)} code links, {text.count('```fortran')} fortran blocks, "
          f"equations {eq_numbers(text)}")
    for i in issues:
        print("   -", i)
    if not issues:
        print("   (no mechanical issues)")
