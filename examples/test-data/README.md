# Test data

Files for exercising EvalForge by hand (UI or curl) or automatically with
[`seed.sh`](seed.sh).

```bash
./examples/test-data/seed.sh          # projects, uploads, experiment creation; no model calls
RUN=1 ./examples/test-data/seed.sh    # also runs experiments and comparisons (needs worker + API key)
```

The script prints PASS/FAIL per check and the IDs it created, so you can open
them in the frontend. Slugs get a timestamp suffix, so it can be re-run.

## Projects — `projects/`

| File | Use |
|---|---|
| `valid.json` | Explicit slug; generated slug; name with surrounding spaces and a blank description (stored as `null`). |
| `invalid.json` | Each item has an `_expect` note (remove it before sending). Blank name, bad slugs, unknown field, name over 150 chars, duplicate slug (409). |
| `updates.json` | `PATCH` bodies: rename keeps the slug, clear the description, change the slug, null name/slug (422), unknown field (422). |

## Datasets — `datasets/`

| File | Rows | What it tests | Prompt variables |
|---|---|---|---|
| `telecom-support-v1.jsonl` | 12 | RAG with `context`, 4 categories, easy→hard; `tel-012` is a retrieval miss (answer not in context) | `question`, `context` |
| `telecom-support-v2.jsonl` | 14 | Upload to the **same dataset** as v1 → version 2. Drops `tel-003`, corrects `tel-009`'s reference, adds `tel-013`–`tel-015` (one has a distractor passage) | `question`, `context` |
| `short-answer-qa.jsonl` | 10 | One-word/number answers, no context; suited to `exact_match` | `question` |
| `sentiment.csv` | 8 | CSV with **plain-text** `input` (becomes `{"text": ...}`), empty and populated `metadata`, quoted commas, a Unicode dash | `text` |
| `multi-field-qa.csv` | 4 | CSV with a **JSON object** `input` column, UTF-8 BOM, French text, `reference_context` | `document_title`, `document`, `language`, `question` |
| `mixed-input-keys.jsonl` | 3 | Uploads fine, but the examples have different input keys (one is a bare string). Use it to test template validation | varies |

`datasets/invalid/` contains files that should all be rejected with 422 and a clear
message. The message is in brackets.

- `malformed-json.jsonl` ("Invalid JSON on line 3")
- `not-an-object.jsonl` ("Line 2 must contain a JSON object")
- `duplicate-external-ids.jsonl`
- `empty-input-object.jsonl` (row 2 has `input: {}`)
- `missing-input.jsonl`
- `metadata-not-object.jsonl`
- `metadata-invalid-json.csv`
- `missing-input-column.csv`
- `header-only.csv` and `empty.jsonl` ("no examples")
- `not-utf8.csv` (Latin-1)
- `unsupported-format.txt`

`seed.sh` also generates an 11 MB file to check the 413 size limit. That file isn't stored in the repo.

## Experiments — `experiments/`

Payloads for `POST /api/v1/experiments`. Replace `{{PROJECT_ID}}` and
`{{DATASET_VERSION_ID}}` before sending. They default to `openai` / `gpt-4o-mini`, at
temperature 0. Only `exact_match`, `token_f1` and `semantic_similarity` are
registered unless a judge model is configured.

| File | Dataset | Purpose |
|---|---|---|
| `telecom-baseline.json` | telecom v1 or v2 | Good RAG prompt; `semantic_similarity` (0.75) + `token_f1` (0.5) |
| `telecom-candidate-no-context.json` | same version as baseline | Drops `{{ context }}` → should show **score regressions** in comparison |
| `telecom-candidate-high-temp.json` | same version as baseline | Temperature 1.2 → noisier scores, latency/cost differences |
| `telecom-baseline-ollama.json` | telecom | Same as baseline on a local `ollama/llama3.2` |
| `short-answer-exact-match.json` | short-answer-qa | `exact_match` (case-insensitive) + `token_f1` |
| `sentiment-exact-match.json` | sentiment.csv | Uses `{{ text }}` from plain-text CSV input |
| `multi-field-qa.json` | multi-field-qa.csv | Four input variables, answers in the requested language |
| `mixed-inputs-guarded.json` | mixed-input-keys | `{% if context is defined %}` guard → accepted |
| `comparison.json` | — | Body for `POST /experiments/comparisons` (fill in two experiment IDs on the **same dataset version**) |

The files in `experiments/invalid/` should fail.

| File | Expected |
|---|---|
| `invalid-template-missing-variable.json` + mixed-input-keys | 422: template can't render for 2 examples |
| `invalid-template-references-answer.json` | 422: `reference_answer` isn't visible to templates |
| `invalid-template-syntax.json` | 422: Jinja syntax error |
| `invalid-duplicate-evaluators.json` / `invalid-no-evaluators.json` / `invalid-blank-name.json` | 422 schema errors |
| `probe-unknown-evaluator.json` (`bleu`) | **Accepted at creation**; fails only when run |
| `probe-llm-judge-not-configured.json` | Accepted; fails at run (no judge model configured) |
| `probe-bad-evaluator-config.json` (`threshold: "high"`) | Accepted; fails at run |

The `probe-*` files show that evaluator names and configs are only checked when
an experiment runs.
