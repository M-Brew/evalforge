# Endpoint targets: evaluating your RAG service

A model experiment renders a prompt template and sends it to a
model. An **endpoint experiment** sends each example to your own
application's HTTP endpoint instead. Your retriever, reranker and
model all run, and EvalForge evaluates what comes back: the
answer, and the passages that were retrieved.

Experiments that differ only in the target's `parameters` (for
example `top_k`) compare retrieval settings the same way two
prompts are compared: on the same dataset version, with the
comparison and regression reports.

## From the web UI

On a project, choose **New experiment**, then pick what to evaluate:

- **Generation only**: a model experiment (a prompt template and a model), as before.
- **Retrieval only**: an endpoint in `retrieval` mode. Only the
  evaluators that score passages are offered.
- **Retrieval + generation**: an endpoint in `rag` mode. Both the
  passages and the answer are evaluated.

For the two endpoint modes, enter the URL, the parameters, and
the response mapping (under **Response mapping**) if your JSON
differs from the default. **Test endpoint** sends the dataset
version's first example once, as described in
[Testing a target](#testing-a-target). The evaluator list comes
from `GET /api/v1/evaluators`. Judge evaluators are greyed out
when the server has no `JUDGE_MODEL`. If the dataset doesn't
have what an evaluator needs, the error is shown next to that
evaluator. A result's detail view lists the passages the
endpoint returned, marks which are relevant, and lists any
relevant ids that were missed.

## Creating one through the API

Give a `target` instead of `model_provider`, `model_name`,
`prompt_template` and `model_parameters`:

```json
{
  "project_id": "...",
  "dataset_version_id": "...",
  "name": "rag top_k 5",
  "target": {
    "type": "http",
    "url": "https://rag.example.com/query",
    "mode": "rag",
    "parameters": {"top_k": 5},
    "timeout_seconds": 30
  },
  "evaluators": [
    {"name": "retrieval_recall", "config": {"k": 5}},
    {"name": "faithfulness"},
    {"name": "abstention"}
  ]
}
```

| Field | Default | Meaning |
|---|---|---|
| `url` | required | `http` or `https`; see [Which URLs are allowed](#which-urls-are-allowed) |
| `mode` | `rag` | `rag`: the endpoint retrieves and answers. `retrieval`: it returns only passages |
| `parameters` | `{}` | Sent with every request |
| `timeout_seconds` | `30` | Per request, at most 300 |
| `response` | see below | Where the answer and passages are in the response |

**Retrieval mode** produces no answer, so only evaluators that
don't need one can be used with it: the `retrieval_*` evaluators,
`context_precision` and `context_recall`. Others, such as
`exact_match` or `faithfulness`, are rejected when the experiment
is created.

## The dataset

Examples hold what your application receives at run time. That
is usually just the question:

```json
{
  "external_id": "end-002",
  "input": {"question": "How long is the 1GB bundle valid?"},
  "reference_answer": "The 1GB bundle is valid for 7 days.",
  "reference_doc_ids": ["bundles-01"],
  "metadata": {"answerable": true}
}
```

- **No passages in the dataset:** the passages come from the
  endpoint, so `input` doesn't need them. Anything that is in
  `input`, such as a recorded `context`, is sent to the endpoint
  unchanged.
- **Ids must match your retriever's:** `reference_doc_ids` has to
  use the same ids your retriever returns, or the `retrieval_*`
  evaluators can't match anything.
- **Labels are still checked at creation:** for example,
  `reference_doc_ids` for the `retrieval_*` evaluators and
  `metadata.answerable` for `abstention`. See
  [datasets-and-prompts.md](datasets-and-prompts.md#retrieval-evaluators).

## Request

For each example, EvalForge sends a `POST` with a JSON body:

```json
{
  "input": {"question": "How long is the 1GB bundle valid?"},
  "parameters": {"top_k": 5},
  "example_id": "end-002"
}
```

- `input` is the example's `input`. References and metadata are
  never sent.
- `example_id` is the example's `external_id`, or `null`.
- The `Idempotency-Key` header is the same on every retry of one
  example, so the endpoint can skip duplicate work if it wants to.

## Response

By default the endpoint returns:

```json
{
  "answer": "It is valid for 7 days.",
  "contexts": [
    {"id": "bundles-01", "text": "The 1GB bundle costs GHS 12 and is valid for 7 days.", "score": 0.82}
  ],
  "usage": {"input_tokens": 410, "output_tokens": 12, "cost": 0.0003}
}
```

- **`contexts`:** required, in rank order. Each one is an object,
  or plain text, which then has no id. An empty list is a valid
  answer: it scores 0 on the retrieval evaluators.
- **`answer`:** required in `rag` mode.
- **`usage`:** optional. It's recorded as the result's tokens and
  cost.

If your service uses other names, map them with `response`
instead of writing a wrapper:

```json
"response": {
  "answer_path": "data.reply",
  "contexts_path": "data.sources",
  "id_key": "doc_id",
  "text_key": "content",
  "score_key": "relevance",
  "usage_path": null
}
```

Paths are dot-separated keys, with numbers for list items
(`results.0.passages`).

EvalForge saves the answer and the passages on each result, so a
resumed run evaluates exactly what was returned and doesn't call
the endpoint again. Latency is measured for each call.

## Testing a target

Before running a whole dataset, call the endpoint with one
example:

```
POST /api/v1/targets/test
{"project_id": "...", "dataset_version_id": "...", "target": {...}}
```

It returns what an experiment would read: the answer, the
passages, the latency and the usage. If the call or the response
mapping fails, it returns `ok: false` and the reason. When the
response arrived but couldn't be read, `response_excerpt` shows
it, so you can see where the values are. Add `example_id` to
choose the example; by default it uses the first one.

## Retries and errors

- **Retried with backoff**, up to `MODEL_MAX_RETRIES` attempts:
  timeouts, connection errors, and HTTP 408, 425, 429, 500, 502,
  503 and 504.
- **Fail the example at once:** other HTTP errors, a redirect, a
  response that isn't JSON or is larger than
  `TARGET_MAX_RESPONSE_BYTES`, and a response the mapping can't
  read.
- **The error message:** the result's error says what happened
  and quotes the start of the response.

## Which URLs are allowed

Workers make these requests from inside your deployment, so a URL
could otherwise reach the database, Redis or a cloud metadata
service. EvalForge applies these rules:

- **Allowed URLs:** only `http` and `https`, with no credentials
  or fragment in the URL.
- **Address checks:** the host is resolved before each request,
  and every address it resolves to must be public. Private,
  loopback, link-local (including `169.254.169.254`),
  carrier-grade NAT and reserved addresses are blocked unless
  allowed below.
- **Where the request goes:** EvalForge connects to the address it
  checked, not to whatever DNS returns later. It never goes
  through a proxy and doesn't follow redirects.

Settings:

| Setting | Default | Effect |
|---|---|---|
| `TARGET_ALLOW_PRIVATE_NETWORKS` | `true` outside production, `false` in production | Allow private and loopback addresses, such as a service on `localhost` |
| `TARGET_ALLOWED_HOSTS` | empty (any public host) | Comma-separated hosts endpoints may use, such as `rag.internal,*.corp.example`. Only these can be called, and they may be on private addresses |
| `TARGET_MAX_RESPONSE_BYTES` | 5 MB | Largest response read |

To call a service on your own network in production, list it in
`TARGET_ALLOWED_HOSTS` rather than allowing all private addresses.

**Credentials:** endpoints that need an API key aren't supported
yet. Targets have no headers, so keys never get stored in
experiment configurations that the API returns. Support is
planned as encrypted, write-only project secrets.

## Trying it

[`examples/rag_service`](../examples/rag_service/README.md) is a
small keyword-retrieval service over the telecom passages, with a
`top_k` parameter. It needs no API key.

1. **Start the service:** run it locally, or with
   `docker compose --profile examples up -d rag-service`.
2. **Upload the dataset:**
   `examples/test-data/datasets/telecom-endpoint.jsonl`.
3. **Create and compare the experiments:**
   `telecom-endpoint-top1.json` and `telecom-endpoint-top3.json`.
   The second has higher recall and lower precision.

`RUN=1 ./examples/test-data/seed.sh` does all of this. Set
`RAG_SERVICE_URL=http://rag-service:8100/query` when the API and
worker run in Docker.
