#!/usr/bin/env bash

dir=${1:?"사용법: $0 <Kustomize 폴더>"}
k="kubectl --context kind-pharma-cluster -n pharma-ns"

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
trap 'log "종료 코드 $?"' EXIT

log "적용: $dir"
$k apply -k "$dir" || { log "적용 실패"; exit 2; }

if $k rollout status deployment/api-deploy --timeout=300s; then
  log "교체 성공"
  exit 0
fi

log "교체 실패 판정, 되돌리기 시작"
$k rollout undo deployment/api-deploy
if $k rollout status deployment/api-deploy --timeout=300s; then
  log "되돌리기 완료"
else
  log "되돌리기도 제한 시간 안에 끝나지 않음. 직접 확인 필요"
fi
exit 1
