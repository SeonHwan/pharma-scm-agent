#!/usr/bin/env bash

out=${1:?"사용법: $0 <결과 파일>"}
k="kubectl --context kind-pharma-cluster -n pharma-ns"
now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
key=$(grep '^PHARMA_API_KEY=' deploy/k8s/api.env | cut -d= -f2-)

for i in 1 2 3; do
  tmp=$(mktemp)
  echo "$(now) ${i}회차: /ask 보냄"
  printf 'header = "x-api-key: %s"\n' "$key" |
    $k exec -i caller-pod -- curl -s --max-time 70 -K - \
      -H 'content-type: application/json' \
      -d '{"question":"창고 WH-INC의 가용 재고 총량(단위)은 얼마인가?"}' \
      -w '\nHTTP=%{http_code} seconds=%{time_total}\n' \
      http://api-service:8000/ask > "$tmp" &
  ask=$!
  sleep 1
  restart_at=$(now)
  $k rollout restart deployment/api-deploy
  wait $ask
  echo "$(now) /ask 종료: $(tail -1 "$tmp")"
  { echo "run=$i restart=$restart_at end=$(now)"; cat "$tmp"; echo; } >> "$out"
  rm -f "$tmp"
  $k rollout status deployment/api-deploy --timeout=300s
  echo "30초 대기"
  sleep 30
done
