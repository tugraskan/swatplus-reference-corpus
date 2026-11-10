# Equation pilot: findings (2026-11-02)

Run: `scripts/equation_pilot/pilot.py --papers 95` (95 random papers plus 5 seeded with known equations) against
literature release `literature-20261029-final`. Raw numbers are in `summary.md`. Review sheet: `unique_equations.csv`.

## What worked
- The pipeline ran entirely on ANT (gemma4:26b, gpt-oss:120b, nemotron-embed, Chandra OCR). Claude read only this summary.
- 100 papers, 1,522 pages, 486 equations, 468 unique, in about 35 minutes of ANT time.
- 53 of the 95 random papers had at least one non-statistic equation.
- Known equations that were read correctly matched correctly: soil water balance, Hargreaves, bulk density, porosity.
- Duplicate merging behaved sensibly: 33 pairs judged (16 same, 13 variant, 4 different).

## Problems to fix before scaling up
1. **The PDF text layer loses exponents.** MUSLE came back as `area_hru^0.56` instead of `(Q_surf q_peak area_hru)^0.56`,
   and the curve-number runoff equation lost its square. Both were then wrongly labelled "variant". When Chandra read
   the same MUSLE page from its image in the 2-paper test, the result was correct.
   Fix: read every flagged page from the page image, not only pages that look scrambled.
2. **"New" is mostly noise.** 317 of the 468 unique equations came back "new" (126 process, 176 definition,
   15 other). The sample is dominated by optimisation-algorithm steps (SCE-UA), statistic components (KGE alpha and
   beta), site-specific yield regressions and bibliometric fits. Five papers produced 119 of them. Real candidates
   are in there (macropore flow capacity, transpiration from LAI, Richards' equation), but they are buried.
   Fix: before the comparison, add a gate asking whether a watershed model could implement this as a process, and tag
   empirical site regressions and method/algorithm equations separately.
3. **Scanned papers are missed.** The Penman-Monteith seed (work 237, 1989) had no equation text on any page, so
   nothing was flagged. Also, 2 of 40 randomly probed unflagged pages had an equation, which suggests roughly 5% of
   unflagged pages are missed.
   Fix: send pages of scanned papers through OCR before the detection rules run, and loosen the rules.
4. **The judge is sometimes too lenient.** `X >= 0` was matched to `res_nutrient.f90`, and a garbled
   `S = 1000/CN - 25.4` was accepted as "have".
   Fix: a stricter prompt, and a human check of a sample of "have" and "in_code_not_docs" labels.
5. **OCR calls dropped.** 4 of 18 Chandra calls failed with "Response ended prematurely".
   Fix: retry those calls.

## Cost
- Claude: one build session plus short summary reads.
- ANT: 21 s of model time per paper at current settings, about 82 hours for all 14,126 papers, and more once fix 1
  adds OCR to every flagged page. The comparison step (gpt-oss:120b) took 60% of the time. Filtering noise out first
  (fix 2) shrinks that step.

## Runs 2 and 3 (after the fixes)

Run 1 outputs are in `run1/`, run 2 in `run2/`, and run 3 at the top level.

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Pages flagged | 182 | 242 | 242 |
| Flagged pages also read from the page image | 18 | 81 (a leftover cap of 80) | 81 (ANT rendering failed for the other 161) |
| Equations / unique | 486 / 468 | 593 / 566 | 591 / 564 |
| Random papers with a non-statistic equation | 53 of 95 | 63 of 95 | 63 of 95 |
| have / variant / new | 19 / 36 / 317 | 22 / 31 / 123 | 33 / 52 / 198 |
| Not compared (method, study-only fit, statistic, not model-relevant) | 91 | 386 | 277 |

- Fixed: MUSLE, curve-number runoff, `S = 25.4(1000/CN - 10)` and MUSLE-style sediment yield are now read correctly and
  labelled "have". The 1989 Penman-Monteith paper went from 1 equation to 41, and its components (r_a, z_om, d, r_c,
  R_a, d_r, e°, Δ, γ, λ) match the right GitBook equations.
- Run 2's filter used gemma's `kind` and dropped 100 model-relevant equations (Penman-Monteith tagged "method",
  roughness lengths tagged "empirical_fit"). Run 3 filters on `model_relevant` only.
- Still wrong: Hargreaves came back with its square root misplaced, because its page only had the text reading. That
  page needs the image reading.
- **Blocker:** during run 3, ANT's `get_literature_page_image` began failing for every paper with "PDF could not be
  opened for rendering (PDFium: Data format error)", including pages that rendered at 13:45. PDF downloads still work
  and the files are valid, so the fault is in ANT's rendering step. Once rendering works again, re-read the 161 pages
  that have only the text reading: drop the `"source": "text"`, non-probe rows from `extract_raw.jsonl`, delete
  `extract_done`, then run `pilot.py --redo dedupe`.
- Rule misses: 3 of 40 probed unflagged pages had a process equation (about 7%).
- Model time: 16 s per paper, about 63 hours for 14,126 papers, plus OCR time once every flagged page is read
  from its image.

## Run 4 (every flagged page also read from its image)

Pages are now rendered locally (`--render local`: pypdfium2 renders a one-page PDF downloaded from ANT, which works
around ANT's broken renderer). Run 3 outputs are in `run3/`; run 4 is at the top level.

| | Run 3 | Run 4 |
|---|---|---|
| Flagged pages also read from the page image | 81 of 242 | 242 of 242 (no OCR failures) |
| Equations / unique | 591 / 564 | 628 / 592 |
| have / variant / new / unclear | 33 / 52 / 198 / 2 | 39 / 42 / 212 / 2 |
| Not compared (statistic, method, study-only fit, not model-relevant, unit conversion) | 277 | 293 |

- Known answers: MUSLE, both curve-number equations and MUSLE-style sediment yield are "have". Most Penman-Monteith
  parts (1989 paper) are "have" or "variant" against the right GitBook ids.
- **Gemma does not always trust the image reading.** On the Hargreaves page, Chandra read
  `\sqrt{T_{max} - T_{min}}` correctly, yet gemma still wrote `\sqrt{T_{max}} - T_{min}` from the text layer.
  Next fix: take each equation from the image reading and use the text layer only to fix single characters. The test
  of that change was blocked because the SSH tunnel to the model servers was down on 2026-11-03.
- **The judge is not stable across runs.** The soil water balance was "have" in runs 1 to 3 and "variant" in run 4.
  The same wrong Hargreaves LaTeX was "have" in run 1 and "new" in run 4. Next fix: a numeric check (evaluate both
  equations on random inputs once their variables are paired) to settle "have", plus a second judgement when the
  first is "new".
- Cost: 21 s of ANT model time per paper, about 82 hours for 14,126 papers at the current concurrency (4 gemma,
  2 gpt-oss workers). Rendering locally adds about 0.5 s per flagged page.

## Run 5 (image-first extraction, numeric check)

Run 4 outputs are in `run4/`; run 5 is at the top level. `compare_run5_before_rounding.jsonl` keeps run 5's labels
before the rounding rule below was applied (no model was rerun for that).

- Extraction now copies each equation from Chandra's image reading and uses the text layer only for single characters.
  Chandra's OCR is cached in `ocr/`, so reruns skip it.
- Numeric check (`numeric.py`): gpt-oss pairs the variables of the paper equation and of the judge's matching GitBook
  equation and writes both as expressions. A whitelisted AST evaluator then compares them on 24 random inputs:
  identical, near_identical (within 1%: rounded constants such as 0.67 for 2/3 or 117 for 116.9), proportional
  (constant factor, often units) or different. The final label follows the arithmetic: identical or near_identical
  gives "have"; when the judge said "have", proportional gives "variant" and different gives "check" (a person decides).
- Of 85 numeric checks on the judge's have/variant matches: 28 identical, 4 near_identical, 20 different,
  33 not comparable (the model could not write one side as an expression).
- Labels: **have 34** (32 confirmed by arithmetic), variant 50, check 2, unclear 4, **new 211**, in_code_not_docs 3.
  Not compared: statistic 85, method 75, study-only fit 34, not model-relevant 93, unit conversion 4.
- Known answers: MUSLE, soil water balance, curve-number runoff, S, MUSLE-style sediment yield, bulk density, porosity,
  r_a, r_c, d_r, Δ, γ all "have". Hargreaves is still wrong: Chandra's reading in this run put the root on
  `T_max` only (it read it correctly in two earlier calls), so OCR itself is not fully consistent.
- Checking "new" equations numerically against their two nearest references cost 422 calls (43 min) and changed
  nothing, so it was dropped.
- **Cost for the full release:** about 32 s of ANT model time per paper without that step, about 126 hours
  (~5 days) for 14,126 papers at 4 gemma and 2 gpt-oss workers. The time is split roughly between page reading
  (Chandra and gemma) and the gpt-oss judge. Claude usage stays at the build and summary level.

## SWAT+ code side
A separate discussion recommends "code cards": one per quantity the SWAT+ code calculates, about 4,500 statements in
about 300 routines, matched to paper equations by meaning, units and numeric checks rather than variable names.
