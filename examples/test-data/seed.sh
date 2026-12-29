#!/usr/bin/env bash
# Exercise the EvalForge API end to end with the files in this folder.
#
#   ./examples/test-data/seed.sh            # projects, datasets, experiments (no model calls)
#   RUN=1 ./examples/test-data/seed.sh      # also run experiments and compare them (calls the model API)
#   API=http://localhost:8000/api/v1 ./examples/test-data/seed.sh
#
# Needs curl and jq, and the API running. RUN=1 needs the outbox
# dispatcher and a worker running, and a provider key (OPENAI_API_KEY by
# default) in the worker's environment.
#
# Endpoint experiments call the example RAG service
# (examples/rag_service) at RAG_SERVICE_URL, the address the API and
# worker use: http://localhost:8100/query by default, or
# http://rag-service:8100/query when they run in Docker Compose.
#
# Signs in as SEED_EMAIL (default seed@example.com), registering it on the
# first run. Set SEED_PASSWORD to use a password other than the default.
set -euo pipefail

API="${API:-http://localhost:8000/api/v1}"
RUN="${RUN:-0}"
RAG_SERVICE_URL="${RAG_SERVICE_URL:-http://localhost:8100/query}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SUFFIX="$(date +%s)"   # keeps slugs unique so the script can be re-run

pass=0; fail=0
check() {  # check <label> <expected-status> <actual-status>
  if [[ "$2" == "$3" ]]; then pass=$((pass+1)); printf '  \033[32mPASS\033[0m %-55s %s\n' "$1" "$3"
  else fail=$((fail+1)); printf '  \033[31mFAIL\033[0m %-55s expected %s, got %s\n' "$1" "$2" "$3"; fi
}
post_json() {  # post_json <path> <json> -> writes body to $BODY, prints status
  curl -s ${AUTH[@]+"${AUTH[@]}"} -o "$BODY" -w '%{http_code}' -X POST "$API$1" -H 'Content-Type: application/json' -d "$2"
}
upload() {  # upload <dataset_id> <file> -> prints status
  curl -s ${AUTH[@]+"${AUTH[@]}"} -o "$BODY" -w '%{http_code}' -X POST "$API/datasets/$1/versions/import" -F "file=@$2"
}
fill() {  # fill <template-file> <project_id> <version_id>
  jq --arg p "$2" --arg v "$3" '.project_id=$p | .dataset_version_id=$v' "$1"
}
BODY="$(mktemp)"; trap 'rm -f "$BODY" "${BIG:-}"' EXIT

echo "== Authentication"
SEED_EMAIL="${SEED_EMAIL:-seed@example.com}"
SEED_PASSWORD="${SEED_PASSWORD:-seed-password-change-me}"
CREDENTIALS="$(jq -n --arg e "$SEED_EMAIL" --arg p "$SEED_PASSWORD" '{email:$e,password:$p}')"
AUTH=()
s=$(post_json /auth/register "$CREDENTIALS")
[[ "$s" == 201 || "$s" == 409 ]] && echo "     user $SEED_EMAIL ready" || { echo "register failed: $s $(cat "$BODY")"; exit 1; }
s=$(post_json /auth/login "$CREDENTIALS")
check "sign in as $SEED_EMAIL" 200 "$s"
AUTH=(-H "Authorization: Bearer $(jq -r .access_token "$BODY")")
check "request without a token is rejected" 401 "$(curl -s -o /dev/null -w '%{http_code}' "$API/projects")"

echo "== Projects"
s=$(post_json /projects "$(jq --arg s "telecom-support-$SUFFIX" '.[0] | .slug=$s' "$HERE/projects/valid.json")")
check "create Telecom Support" 201 "$s"; TELECOM=$(jq -r .id "$BODY"); TELECOM_SLUG=$(jq -r .slug "$BODY")
s=$(post_json /projects "$(jq --arg n "General QA $SUFFIX" '.[1] | .name=$n' "$HERE/projects/valid.json")")
check "create General QA (slug generated: $(jq -r .slug "$BODY"))" 201 "$s"; GENERAL=$(jq -r .id "$BODY")
s=$(post_json /projects "$(jq --arg s "sentiment-$SUFFIX" '.[2] | .slug=$s' "$HERE/projects/valid.json")")
check "create Sentiment (name trimmed, blank desc -> null)" 201 "$s"; SENTIMENT=$(jq -r .id "$BODY")

n=$(jq length "$HERE/projects/invalid.json")
for i in $(seq 0 $((n-1))); do
  item=$(jq ".[$i]" "$HERE/projects/invalid.json"); label=$(jq -r ._expect <<<"$item")
  body=$(jq --arg s "$TELECOM_SLUG" 'del(._expect) | if .slug == "telecom-support" then .slug=$s else . end' <<<"$item")
  check "project: $label" "${label%% *}" "$(post_json /projects "$body")"
done
check "get project by id" 200 "$(curl -s ${AUTH[@]+"${AUTH[@]}"} -o "$BODY" -w '%{http_code}' "$API/projects/$TELECOM")"
check "get unknown project" 404 "$(curl -s ${AUTH[@]+"${AUTH[@]}"} -o "$BODY" -w '%{http_code}' "$API/projects/00000000-0000-0000-0000-000000000000")"

echo "== Datasets and uploads"
mkds() {  # mkds <project_id> <name> -> dataset id
  post_json /datasets "$(jq -n --arg p "$1" --arg n "$2" '{project_id:$p,name:$n,description:"Seeded test data"}')" >/dev/null
  jq -r .id "$BODY"
}
TEL_DS=$(mkds "$TELECOM" telecom-support)
check "upload telecom-support-v1.jsonl (12 examples)" 201 "$(upload "$TEL_DS" "$HERE/datasets/telecom-support-v1.jsonl")"
TEL_V1=$(jq -r .id "$BODY")
check "upload telecom-support-v2.jsonl (same dataset)" 201 "$(upload "$TEL_DS" "$HERE/datasets/telecom-support-v2.jsonl")"
TEL_V2=$(jq -r .id "$BODY"); echo "     version: $(jq -r .version "$BODY"), examples: $(jq -r .example_count "$BODY")"

RET_DS=$(mkds "$TELECOM" telecom-retrieval)
check "upload telecom-retrieval.jsonl (ranked passages, reference_doc_ids)" 201 "$(upload "$RET_DS" "$HERE/datasets/telecom-retrieval.jsonl")"; RET_V1=$(jq -r .id "$BODY")

END_DS=$(mkds "$TELECOM" telecom-endpoint)
check "upload telecom-endpoint.jsonl (questions only, for the endpoint)" 201 "$(upload "$END_DS" "$HERE/datasets/telecom-endpoint.jsonl")"; END_V1=$(jq -r .id "$BODY")

QA_DS=$(mkds "$GENERAL" short-answer-qa)
check "upload short-answer-qa.jsonl" 201 "$(upload "$QA_DS" "$HERE/datasets/short-answer-qa.jsonl")"; QA_V1=$(jq -r .id "$BODY")
MF_DS=$(mkds "$GENERAL" multi-field-qa)
check "upload multi-field-qa.csv (JSON input column, BOM)" 201 "$(upload "$MF_DS" "$HERE/datasets/multi-field-qa.csv")"; MF_V1=$(jq -r .id "$BODY")
MIX_DS=$(mkds "$GENERAL" mixed-input-keys)
check "upload mixed-input-keys.jsonl" 201 "$(upload "$MIX_DS" "$HERE/datasets/mixed-input-keys.jsonl")"; MIX_V1=$(jq -r .id "$BODY")
SEN_DS=$(mkds "$SENTIMENT" sentiment)
check "upload sentiment.csv (plain-text input)" 201 "$(upload "$SEN_DS" "$HERE/datasets/sentiment.csv")"; SEN_V1=$(jq -r .id "$BODY")

BAD_DS=$(mkds "$GENERAL" invalid-uploads)
for f in "$HERE"/datasets/invalid/*; do
  s=$(upload "$BAD_DS" "$f")
  [[ "$s" =~ ^4 ]] && s_ok=$s || s_ok=4xx
  check "reject $(basename "$f"): $(jq -r '.error.message|tostring' "$BODY" | tr '\n' ' ' | cut -c1-40)" "$s_ok" "$s"
done
BIG="$(mktemp).jsonl"
python3 -c "import json,sys; sys.stdout.write((json.dumps({'input':{'question':'x'*1000}})+'\n')*11000)" > "$BIG"
check "reject 11 MB file" 413 "$(upload "$BAD_DS" "$BIG")"
check "list examples (page_size=5)" 200 "$(curl -s ${AUTH[@]+"${AUTH[@]}"} -o "$BODY" -w '%{http_code}' "$API/datasets/$TEL_DS/versions/$TEL_V2/examples?page_size=5")"

echo "== Experiments"
mkexp() {  # mkexp <file> <project> <version> <expected> -> sets EXP_ID
  s=$(post_json /experiments "$(fill "$1" "$2" "$3")"); check "experiment $(basename "$1" .json)" "$4" "$s"
  EXP_ID=$(jq -r '.id // empty' "$BODY")
}
E=$HERE/experiments
mkexp "$E/telecom-baseline.json" "$TELECOM" "$TEL_V2" 201;               BASE=$EXP_ID
mkexp "$E/telecom-candidate-no-context.json" "$TELECOM" "$TEL_V2" 201;   CAND=$EXP_ID
mkexp "$E/telecom-candidate-high-temp.json" "$TELECOM" "$TEL_V2" 201;    CAND2=$EXP_ID
mkexp "$E/telecom-retrieval.json" "$TELECOM" "$RET_V1" 201;            RET_EXP=$EXP_ID
mkendpoint() {  # mkendpoint <file> <expected> -> sets EXP_ID; points the target at RAG_SERVICE_URL
  s=$(post_json /experiments "$(fill "$1" "$TELECOM" "$END_V1" | jq --arg u "$RAG_SERVICE_URL" '.target.url=$u')")
  check "experiment $(basename "$1" .json)" "$2" "$s"
  EXP_ID=$(jq -r '.id // empty' "$BODY")
}
mkendpoint "$E/telecom-endpoint-top1.json" 201;                           END1=$EXP_ID
mkendpoint "$E/telecom-endpoint-top3.json" 201;                           END3=$EXP_ID
s=$(post_json /experiments "$(fill "$E/telecom-endpoint-top1.json" "$TELECOM" "$END_V1" | jq '.target.mode="retrieval" | .evaluators += [{"name":"exact_match","config":{}}]')")
check "endpoint in retrieval mode rejects exact_match" 422 "$s"
mkexp "$E/short-answer-exact-match.json" "$GENERAL" "$QA_V1" 201;        QA_EXP=$EXP_ID
mkexp "$E/multi-field-qa.json" "$GENERAL" "$MF_V1" 201
mkexp "$E/mixed-inputs-guarded.json" "$GENERAL" "$MIX_V1" 201
mkexp "$E/sentiment-exact-match.json" "$SENTIMENT" "$SEN_V1" 201;       SEN_EXP=$EXP_ID
mkexp "$E/invalid/invalid-template-missing-variable.json" "$GENERAL" "$MIX_V1" 422
mkexp "$E/invalid/invalid-template-references-answer.json" "$GENERAL" "$QA_V1" 422
mkexp "$E/invalid/invalid-template-syntax.json" "$GENERAL" "$QA_V1" 422
mkexp "$E/invalid/invalid-duplicate-evaluators.json" "$TELECOM" "$TEL_V2" 422
mkexp "$E/invalid/invalid-no-evaluators.json" "$TELECOM" "$TEL_V2" 422
mkexp "$E/invalid/invalid-blank-name.json" "$TELECOM" "$TEL_V2" 422
mkexp "$E/invalid/invalid-retrieval-unlabelled.json" "$TELECOM" "$TEL_V2" 422   # no reference_doc_ids, text context
mkexp "$E/telecom-baseline.json" "$GENERAL" "$TEL_V2" 404   # version belongs to another project
mkexp "$E/invalid/probe-unknown-evaluator.json" "$TELECOM" "$TEL_V2" 201;          P1=$EXP_ID
mkexp "$E/invalid/probe-llm-judge-not-configured.json" "$TELECOM" "$TEL_V2" 201;   P2=$EXP_ID
mkexp "$E/invalid/probe-bad-evaluator-config.json" "$TELECOM" "$TEL_V2" 201;       P3=$EXP_ID

if [[ "$RUN" == "1" ]]; then
  echo "== Running experiments (calls the model provider)"
  # One at a time: a project may have only a few active experiments
  # (MAX_ACTIVE_EXPERIMENTS_PER_PROJECT).
  for id in $BASE $CAND $CAND2 $RET_EXP $QA_EXP $SEN_EXP $P1 $P2 $P3; do
    curl -s ${AUTH[@]+"${AUTH[@]}"} -o /dev/null -X POST "$API/experiments/$id/run"
    for _ in $(seq 1 90); do
      st=$(curl -s ${AUTH[@]+"${AUTH[@]}"} "$API/experiments/$id/progress" | jq -r .status)
      [[ "$st" == queued || "$st" == running || "$st" == pending ]] || break; sleep 2
    done
    echo "     $id -> $st"
  done
  echo "== Comparisons"
  for c in "$CAND" "$CAND2"; do
    s=$(post_json /experiments/comparisons "$(jq --arg b "$BASE" --arg c "$c" '.baseline_experiment_id=$b | .candidate_experiment_id=$c' "$E/comparison.json")")
    check "compare baseline vs $c" 200 "$s"
    jq '{regressions: .regression_report.total_regressions, improvements: .regression_report.total_improvements, operational: [.regression_report.operational_regressions[].metric], success_rate_delta: .summary.success_rate_delta}' "$BODY" 2>/dev/null || true
  done
  echo "== Endpoint target ($RAG_SERVICE_URL)"
  s=$(post_json /targets/test "$(jq -n --arg p "$TELECOM" --arg v "$END_V1" --arg u "$RAG_SERVICE_URL" '{project_id:$p,dataset_version_id:$v,target:{url:$u,parameters:{top_k:2}}}')")
  check "target test reaches the example service" "200 true" "$s $(jq -r .ok "$BODY")"
  [[ "$(jq -r .ok "$BODY")" == true ]] || echo "     $(jq -r .error "$BODY") (start it: see examples/rag_service/README.md)"
  for id in $END1 $END3; do
    curl -s ${AUTH[@]+"${AUTH[@]}"} -o /dev/null -X POST "$API/experiments/$id/run"
    for _ in $(seq 1 60); do
      st=$(curl -s ${AUTH[@]+"${AUTH[@]}"} "$API/experiments/$id/progress" | jq -r .status)
      [[ "$st" == queued || "$st" == running || "$st" == pending ]] || break; sleep 1
    done
    echo "     $id -> $st"
  done
  s=$(post_json /experiments/comparisons "$(jq -n --arg b "$END1" --arg c "$END3" '{baseline_experiment_id:$b,candidate_experiment_id:$c}')")
  check "compare endpoint top_k 1 vs 3" 200 "$s"
  jq '[.evaluators[] | {evaluator: .evaluator_name, top_k_1: .baseline_average, top_k_3: .candidate_average}]' "$BODY" 2>/dev/null || true

  s=$(post_json /experiments/comparisons "$(jq -n --arg b "$BASE" --arg c "$QA_EXP" '{baseline_experiment_id:$b,candidate_experiment_id:$c}')")
  check "compare across dataset versions (should be rejected)" 4xx "$([[ "$s" =~ ^4 ]] && echo 4xx || echo "$s")"
fi

echo
echo "Projects: telecom=$TELECOM general=$GENERAL sentiment=$SENTIMENT"
echo "Endpoint experiments: top_k 1=$END1 top_k 3=$END3"
echo "Versions: telecom v1=$TEL_V1 v2=$TEL_V2 retrieval=$RET_V1 endpoint=$END_V1 short-qa=$QA_V1 sentiment=$SEN_V1"
echo "Experiments: baseline=$BASE candidate-no-context=$CAND candidate-high-temp=$CAND2"
echo "$pass passed, $fail failed"
[[ $fail -eq 0 ]]
