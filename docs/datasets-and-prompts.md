# Datasets and prompt templates

This page explains what each dataset field is for, which fields the
model can see, and how to write prompt templates for question
answering, retrieval-augmented generation (RAG) and other
applications.

## Dataset fields

Each example in a dataset has these fields:

| Field | Purpose | Sent to the model? |
|---|---|---|
| `external_id` | Your identifier for the example. Must be unique within a file. | No |
| `input` | **Runtime input**: a JSON object of the values your application would receive at run time. | **Yes**, through the prompt template |
| `reference_answer` | The expected answer, used by evaluators such as `exact_match`, `token_f1`, `semantic_similarity` and `llm_judge`. | No |
| `reference_context` | Ground-truth supporting information: the passage that really answers the question. | No |
| `reference_doc_ids` | The ids of the relevant passages, used by the `retrieval_*` evaluators (and, when empty, by `context_precision` and `context_recall`). A list, or an object of `{id: grade}`. | No |
| `metadata` | Descriptive labels such as category or difficulty, and the `answerable` label used by `abstention`. | No |

The model sees only what the prompt template renders, and a
template can only use keys from `input`. A template that refers
to `reference_answer`, `reference_context`, `reference_doc_ids`,
`metadata` or any key
inside `metadata` fails with an "is undefined" error.

### `input.context` is not `reference_context`

These two fields can hold similar text but do different jobs:

- **`input.context`** is the information your application gives the
  model at run time, such as passages returned by your retriever.
  The model can only use it if the prompt template includes
  `{{ context }}`.
- **`reference_context`** is the ground truth: the passage that
  really answers the question. It is never sent to the model.

`faithfulness` checks the answer against **`input.context`**, the
context the model was shown, because a hallucination is a claim
the model's own context doesn't support. It doesn't use
`reference_context`: an answer that correctly uses a passage the
reference leaves out isn't a hallucination. Whether the answer is
*right* is measured by the reference-answer evaluators.

If the facts the model needs are only in `reference_context`, the
model cannot see them and will give a generic answer. Put the
runtime information in `input`.

### RAG example

```json
{
  "external_id": "question-001",
  "input": {
    "question": "What is the price of the 5GB bundle?",
    "context": "The 5GB bundle costs GHS 50 and is valid for 30 days."
  },
  "reference_answer": "The 5GB bundle costs GHS 50.",
  "reference_context": "The 5GB bundle costs GHS 50 and is valid for 30 days.",
  "metadata": {
    "category": "data-bundles",
    "difficulty": "easy"
  }
}
```

To test how your application copes with poor retrieval, `input.context`
can contain what your retriever actually returned (including
irrelevant or incomplete passages), while `reference_context`
holds the correct source.

### Hallucination evaluators

| Evaluator | Needs | Fails when |
|---|---|---|
| `faithfulness` | A judge model; `input.context` | The answer makes claims the context the model was shown doesn't support. The score is supported claims ÷ all claims; an answer with no claims, such as a refusal, scores 1. |
| `abstention` | `metadata.answerable` (`true` or `false`) on every example | The model answers a question its context can't answer (`answered_unanswerable`), or declines one it can (`over_abstention`). |

`faithfulness` options:

- `threshold` (default `0.8`)
- `context_field` (default `"context"`): the `input` key the
  template renders as context. A list is shown to the judge as
  numbered passages; a passage object uses its `text` or
  `content` key.

`abstention` options:

- `phrases`: the text that counts as declining, matched without
  regard to case. There is a list of common phrasings by default,
  but set the exact wording your prompt asks for, such as
  `["I cannot determine that from the information provided"]`.
- `label_field` (default `"answerable"`): the `metadata` key that
  holds the label.

An example with no `answerable` label is recorded as an evaluator
error, not a pass or fail.

To test abstention, include questions whose `input.context`
doesn't contain the answer, labelled `"answerable": false`:

```json
{
  "external_id": "question-002",
  "input": {
    "question": "Can I roll over unused data?",
    "context": "The 5GB bundle costs GHS 50 and is valid for 30 days."
  },
  "reference_answer": "I cannot determine that from the information provided.",
  "metadata": {"answerable": false}
}
```

### Retrieved passages

To evaluate your retriever as it runs now, call your service with
an [endpoint target](endpoint-targets.md): the passages then come
from the service, and the dataset holds only the questions and
labels. The rest of this section is for recorded passages.

To evaluate retrieval from saved results, store what your
retriever returned for each question as a list of passages in `input.context`, in rank
order, and label the relevant ones in `reference_doc_ids`:

```json
{
  "external_id": "question-003",
  "input": {
    "question": "How long is the 1GB bundle valid?",
    "context": [
      {"id": "bundles-03", "text": "The 10GB bundle costs GHS 90 ..."},
      {"id": "bundles-01", "text": "The 1GB bundle costs GHS 12 and is valid for 7 days."}
    ]
  },
  "reference_answer": "The 1GB bundle is valid for 7 days.",
  "reference_doc_ids": ["bundles-01"]
}
```

- **Passages:** each one is an object with `text` (or `content`),
  and an `id` that the retrieval evaluators match against
  `reference_doc_ids`. It can also have a `score`. A passage can
  also be plain text, but then it has no id. The list order is
  the rank. Chunks of one document can share an id.
- **`reference_doc_ids`:** a list of relevant ids, or
  `{"id": grade}` for graded relevance (higher is more relevant,
  `0` is not relevant). An empty list means no passage is
  relevant, for example for an unanswerable question. Leave it
  out if the example isn't labelled. In a CSV file, the
  `reference_doc_ids` column holds the same JSON.
- **In the prompt:** a list renders as a Python list, so use the
  `passages` filter, `{{ context | passages }}`, which numbers
  the passages (`[1] ...`). It leaves plain-text context
  unchanged.

### Retrieval evaluators

These compare the top `k` passages with `reference_doc_ids`.
They make no model calls.

| Evaluator | Score | Default threshold |
|---|---|---|
| `retrieval_hit_rate` | 1 if any relevant passage is in the top k, otherwise 0 | 1.0 |
| `retrieval_recall` | Relevant ids in the top k ÷ all relevant ids | 0.8 |
| `retrieval_precision` | Relevant ids in the top k ÷ ids in the top k | 0.5 |
| `retrieval_mrr` | 1 ÷ rank of the first relevant passage, or 0 | 0.5 |
| `retrieval_ndcg` | nDCG@k: relevant passages ranked higher score more, weighted by grade | 0.7 |

Options for all of them:

- `k` (default `5`)
- `threshold`
- `context_field` (default `"context"`)

How they count:

- **Duplicates:** passages that share an id count once, at the
  rank of the first, but each one uses a slot in the top k.
- **Precision:** divides by the number of passages returned, not
  k, so a retriever that returns fewer than k isn't penalised.
  Its maximum is still the number of relevant ids ÷ the number
  returned: with one relevant passage and k = 5, a perfect
  retriever scores 0.2. Set its threshold to suit your data.
- **Results:** each one lists the retrieved ids, the relevant ids
  found and the relevant ids missed.

How they treat unusual examples:

- **Empty `reference_doc_ids`:** the result is **not applicable**.
  It has no score, it isn't counted as a pass, a fail or an
  error, and it's left out of averages and pass rates.
- **No `reference_doc_ids`, or a passage without an id:** the
  experiment is rejected when it's created (see
  [Rules and errors](#rules-and-errors)).

### Judge-based retrieval evaluators

For datasets without `reference_doc_ids`, a judge model can
assess the retrieved passages instead. These need `JUDGE_MODEL` to
be set (see the README), and make one judge call per example.

| Evaluator | Needs | Score | Default threshold |
|---|---|---|---|
| `context_precision` | Passages in `input.context`; uses `reference_answer` if there is one | The judge marks each passage relevant or not. The score is the average precision over the ranks of the relevant passages: 1 if every relevant passage comes before every irrelevant one, 0 if none is relevant | 0.5 |
| `context_recall` | Passages in `input.context`, and a `reference_answer` | The judge splits the reference answer into statements and names the passages that support each. The score is supported statements ÷ all statements | 0.8 |

Both take the same options as the rank-based evaluators: `k`
(default `5`, at most `50`), `threshold` and `context_field`. Only
the top k passages are shown to the judge. Plain-text context
counts as one passage, so ids aren't needed.

- **Scores:** the judge gives only a verdict for each passage or
  statement. The score is computed from those verdicts, so it
  always matches the details on the result.
- **Details:** `context_recall` lists the statements no passage
  supports, under `missing_statements`. That's what the retriever
  failed to find.
- **Not applicable:** an example has nothing relevant to retrieve
  if its `reference_doc_ids` is an empty list or its
  `metadata.answerable` is `false`. For those examples both
  evaluators return "not applicable", without calling the judge.

### Example without retrieval

Applications that don't use retrieval omit `context` from `input`.
`reference_context` is optional and only needed by evaluators that
use it.

```json
{
  "external_id": "geo-001",
  "input": {
    "question": "What is the capital of Ghana?"
  },
  "reference_answer": "Accra",
  "metadata": {
    "category": "geography"
  }
}
```

### Other input variables

`input` can hold any number of keys, with any names. Use whatever
your application's prompt needs:

```json
{
  "input": {
    "document_title": "Refund policy",
    "document": "Refunds are issued within 14 days of a return.",
    "user_role": "customer",
    "language": "French",
    "question": "How long do refunds take?"
  },
  "reference_answer": "Refunds are issued within 14 days."
}
```

To show the model a value that is currently in `metadata`, copy it
into `input` as well. Nothing is moved from `metadata` into the
prompt automatically.

### CSV files

In a CSV file, the `input` column holds either a JSON object or
plain text. Plain text becomes `{"text": "..."}`, so templates use
`{{ text }}`. The `metadata` column, if present, must be a JSON
object.

Ready-to-import examples are in
[`examples/datasets/`](../examples/datasets/):
`telecom-support-rag.jsonl` (with context) and `general-qa.jsonl`
(question only).

## Prompt templates

An experiment's `prompt_template` is a
[Jinja2](https://jinja.palletsprojects.com/en/stable/templates/)
template rendered once per example, with the keys of that example's
`input` available as variables. The rendered text is sent to the
model as the user message.

### With context (RAG)

```jinja
You are a helpful customer support assistant.

Answer the customer's question using the supplied context.

If the context does not contain sufficient information,
state that you cannot determine the answer.

Context:
{{ context }}

Customer question:
{{ question }}

Provide a clear and concise answer.
```

### Without context

```jinja
You are a helpful assistant.

Answer the following question:

{{ question }}
```

### Optional variables

If only some examples have a value, guard it so the template works
for all of them:

```jinja
{% if context is defined %}
Context:
{{ context }}

{% endif %}
Question:
{{ question }}
```

### Nested values

Keys can hold objects and lists:

```jinja
Customer plan: {{ customer.plan }}
{% for passage in passages %}
- {{ passage }}
{% endfor %}
```

### Rules and errors

- **Undefined variables are errors.** A variable or nested key that
  is missing from an example's `input` is never rendered as an empty
  string. The error names the missing value and lists the keys the
  example's input has.
- **Templates are checked when the experiment is created.** The
  template is rendered against every example in the chosen dataset
  version. If any example fails, creation returns `422` with the
  first few failures, and no experiment is saved.
- **Datasets are checked against the evaluators when the
  experiment is created.** If an evaluator needs something that
  some examples don't have, creation returns `422`, naming the
  evaluator and the first few examples. For example:
  - the `retrieval_*` evaluators need `reference_doc_ids` and an
    `id` on every passage
  - `abstention` needs `metadata.answerable`
  - `faithfulness`, `context_precision` and `context_recall` need
    the context field
  - `context_recall` needs `reference_answer`

  The check uses each evaluator's options, such as
  `context_field`. An unknown evaluator name or invalid options
  are still only reported when the experiment runs.
- **Templates are sandboxed.** They run in Jinja2's sandbox, which
  blocks access to Python internals such as `__class__` or
  `__globals__`. Ordinary Jinja features (conditions, loops, filters)
  work as usual.
