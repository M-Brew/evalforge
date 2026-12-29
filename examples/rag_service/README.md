# Example RAG service

A small RAG service over the telecom passages in
[`passages.json`](passages.json), for trying EvalForge's endpoint
targets. It retrieves by keyword overlap and answers with the best
passage, or declines when nothing matches well. It needs no API
key, and gives the same results on every run.

## Run it

Locally, from the project root:

    uvicorn server:app --app-dir examples/rag_service --port 8100

The endpoint is then `http://localhost:8100/query`.

With Docker Compose, start it with the `examples` profile:

    docker compose --profile examples up -d rag-service

The worker reaches it at `http://rag-service:8100/query`.

Both addresses are private, so they work only while
`TARGET_ALLOW_PRIVATE_NETWORKS` is on, which is the default outside
production.

## Request and response

It takes EvalForge's request body and returns `answer` and
`contexts` in the default response mapping:

    curl -s localhost:8100/query -H 'content-type: application/json' \
      -d '{"input": {"question": "How long is the 1GB bundle valid?"}, "parameters": {"top_k": 2}}'

```json
{
  "contexts": [
    {"id": "bundles-01", "text": "Data bundles: the 1GB bundle costs GHS 12 and is valid for 7 days.", "score": 6.8},
    {"id": "bundles-02", "text": "...", "score": 3.5}
  ],
  "timings": {"retrieval_ms": 0.05},
  "answer": "Data bundles: the 1GB bundle costs GHS 12 and is valid for 7 days."
}
```

Parameters, which you set in an experiment target's `parameters`:

| Parameter | Default | Effect |
|---|---|---|
| `top_k` | 3 | Passages returned (1–20) |
| `min_score` | 1.5 | Below this best score, the answer is "I cannot determine that from the information provided." |
| `mode` | `rag` | `retrieval` returns no answer |

Set `RAG_SERVICE_MODEL` to a LiteLLM model (for example
`openai/gpt-4o-mini`) to generate answers from the passages
instead of returning the best one.

## Try it

`examples/test-data/datasets/telecom-endpoint.jsonl` has questions
labelled with the passage ids above. The experiments
`telecom-endpoint-top1.json` and `telecom-endpoint-top3.json`
differ only in `top_k`. Run both and compare them to see how
retrieval depth changes recall and precision. `seed.sh` does this
when `RUN=1` and the service is up.
