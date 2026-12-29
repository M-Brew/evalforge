"""
A small RAG service to try EvalForge's endpoint targets with.

It retrieves from passages.json by keyword overlap (each matching
word weighted by how rare it is) and answers with the best
passage, or declines when nothing matches well enough. No model
or API key is needed, so results are the same on every run.

    uvicorn server:app --app-dir examples/rag_service --port 8100

POST /query with EvalForge's request body:

    {"input": {"question": "..."}, "parameters": {"top_k": 3}}

Parameters:

- top_k (default 3, at most 20): passages returned.
- min_score (default 1.5): below this best score, the service
  declines to answer.
- mode: "rag" (default) or "retrieval", which returns no answer.

Set RAG_SERVICE_MODEL (a LiteLLM model, such as
openai/gpt-4o-mini) to generate answers from the retrieved
passages with a model instead.
"""

import json
import math
import os
import re
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


PASSAGES = json.loads(
    (Path(__file__).parent / "passages.json").read_text()
)

REFUSAL = "I cannot determine that from the information provided."

STOPWORDS = frozenset(
    "a an and are be can do does for from how i in is it my of "
    "on or the to what when where which who why will with you "
    "your much many get".split()
)


def tokens(text: str) -> list[str]:
    return [
        word
        for word in re.findall(r"[a-z0-9*#]+", text.lower())
        if word not in STOPWORDS
    ]


PASSAGE_TOKENS = [set(tokens(p["text"])) for p in PASSAGES]

IDF = {
    word: math.log(len(PASSAGES) / sum(word in t for t in PASSAGE_TOKENS)) + 1
    for word in set().union(*PASSAGE_TOKENS)
}


def retrieve(question: str, top_k: int) -> list[dict[str, Any]]:
    query = set(tokens(question))

    scored = [
        (sum(IDF[word] for word in query & passage_tokens), passage)
        for passage, passage_tokens in zip(PASSAGES, PASSAGE_TOKENS)
    ]

    scored.sort(key=lambda item: (-item[0], item[1]["id"]))

    return [
        {"id": passage["id"], "text": passage["text"], "score": round(score, 3)}
        for score, passage in scored[:top_k]
        if score > 0
    ]


def generate(question: str, contexts: list[dict[str, Any]], model: str) -> tuple[str, dict]:
    from litellm import completion

    passages = "\n".join(
        f"[{n}] {c['text']}" for n, c in enumerate(contexts, start=1)
    )

    response = completion(
        model=model,
        temperature=0,
        max_tokens=200,
        messages=[{
            "role": "user",
            "content": (
                "Answer the customer's question using only these "
                f"passages. If they do not contain the answer, reply "
                f"exactly: \"{REFUSAL}\"\n\n{passages}\n\n"
                f"Question: {question}"
            ),
        }],
    )

    usage = getattr(response, "usage", None)

    return response.choices[0].message.content or "", {
        "input_tokens": getattr(usage, "prompt_tokens", None),
        "output_tokens": getattr(usage, "completion_tokens", None),
    }


class Parameters(BaseModel):
    top_k: int = Field(default=3, ge=1, le=20)
    min_score: float = Field(default=1.5, ge=0)
    mode: str = Field(default="rag", pattern="^(rag|retrieval)$")


class Query(BaseModel):
    input: dict[str, Any]
    parameters: Parameters = Field(default_factory=Parameters)
    example_id: str | None = None


app = FastAPI(title="Example RAG service")


@app.get("/health")
def health():
    return {"status": "ok", "passages": len(PASSAGES)}


@app.post("/query")
def query(body: Query):
    question = body.input.get("question")

    if not isinstance(question, str) or not question.strip():
        raise HTTPException(422, "input.question is required.")

    started = time.perf_counter()
    contexts = retrieve(question, body.parameters.top_k)
    retrieval_ms = (time.perf_counter() - started) * 1000

    response: dict[str, Any] = {
        "contexts": contexts,
        "timings": {"retrieval_ms": round(retrieval_ms, 2)},
    }

    if body.parameters.mode == "retrieval":
        return response

    best = contexts[0]["score"] if contexts else 0.0
    model = os.environ.get("RAG_SERVICE_MODEL")

    if best < body.parameters.min_score:
        response["answer"] = REFUSAL

    elif model:
        response["answer"], response["usage"] = generate(question, contexts, model)

    else:
        response["answer"] = contexts[0]["text"]

    return response
