# Equation collection recovery report

## Outcome

- Recovered problem pages: **281 of 281**
- Unresolved problem pages: **0**
- Extraction-failure pages recovered by `equation-recovery-v4`: **107**
- OCR-failure pages recovered by `equation-recovery-v5-gpu-ocr`: **174**
- Source page rows preserved: **34,130**
- Derived equation occurrences: **83,027**
- Recovered-page equation items: **977**
- Collect-only unique equation clusters: **68,353**

## Provenance and immutability

The source collection was read only. Its `extract_raw.jsonl` SHA-256 remained:

`909dcdbe10fbf3040641cab6e55faa33e6373f07ccf3173373dc210e5dde5e8b`

Recovery attempts are append-only. The selected 281 recovered pages used:

- `gemma4:26b`: 89 pages
- `gpt-oss:120b`: 84 pages
- `gemma26`: 52 pages
- `oss20`: 51 pages
- `mini8`: 5 non-empty pages

Empty `mini8` results were treated as low-confidence and required confirmation by a larger independent model before selection.

## QA

Fifteen QA flags were preserved rather than silently discarded:

- 13 invalid variable-list items
- 1 nonstandard equation kind
- 1 invalid equation item

They affect four pages: `2005:p6`, `3059:p6`, `5397:p2`, and `10420:p7`. See `recovery_qa.jsonl` for exact values.

## Deduplication scope

The derived occurrences were clustered using exact normalized LaTeX and `nemotron-embed-bf16` semantic embeddings:

- Exact merges: 12,800
- Candidate semantic pairs: 57,142
- Automatically merged high-similarity pairs: 8,239
- Final clusters: 68,353

This was a **collect-only** rebuild. No model pair judgments or SWAT+ comparison labels were run; 42,240 below-threshold/capped candidate pairs remain unjudged and are recorded in `dedupe_summary.json`.

## Verification

- Recovery tests: 10 passed
- Manifest keys match resolution keys: yes
- Every derived equation occurrence has a cluster: yes
- `unique_equations.csv` row count matches the cluster count: yes
- Independent local code review: approved
