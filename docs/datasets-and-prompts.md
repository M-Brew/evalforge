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
| `reference_context` | Ground-truth supporting information, used by evaluators such as `faithfulness`. | No |
| `metadata` | Descriptive labels such as category or difficulty. | No |

The model sees only what the prompt template renders, and a
template can only use keys from `input`. A template that refers
to `reference_answer`, `reference_context`, `metadata` or any key
inside `metadata` fails with an "is undefined" error.

### `input.context` is not `reference_context`

These two fields can hold similar text but do different jobs:

- **`input.context`** is the information your application gives the
  model at run time, such as passages returned by your retriever.
  The model can only use it if the prompt template includes
  `{{ context }}`.
- **`reference_context`** is the ground truth an evaluator checks
  the answer against. It is never sent to the model.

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
- **Templates are sandboxed.** They run in Jinja2's sandbox, which
  blocks access to Python internals such as `__class__` or
  `__globals__`. Ordinary Jinja features (conditions, loops, filters)
  work as usual.
