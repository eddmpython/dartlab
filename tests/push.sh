#!/usr/bin/env bash
# push.sh: 현재 커밋을 검사용 브랜치(check/<sha12>)로 올린다.
# GitHub CI Fast(분할 test-fast 포함)가 모두 통과하면 advance job 이 master 를 이 커밋으로
# fast-forward 한다. 실패하면 master 는 그대로다. 로컬 pre-push 는 바뀐 파일만 검사한다.
#
# 사용법:
#   bash tests/push.sh          올리고 CI 링크만 출력한다 (기다리지 않는다)
#   bash tests/push.sh --wait   CI 결과까지 기다리고 master 이동을 확인한다
#
# .github/workflows 를 바꾼 커밋은 GITHUB_TOKEN 이 master 로 올리지 못한다. --wait 를 주면
# 검사 통과 다음 이 스크립트가 로컬 자격증명으로 master 에 push 한다.
set -eu
cd "$(git rev-parse --show-toplevel)"

WAIT=0
for arg in "$@"; do
  case "$arg" in
    --wait) WAIT=1 ;;
    *)
      echo "[push] 알 수 없는 인자: $arg (사용법: bash tests/push.sh [--wait])" >&2
      exit 2
      ;;
  esac
done

git fetch --no-tags -q origin master
sha=$(git rev-parse HEAD)
if git merge-base --is-ancestor "$sha" origin/master; then
  echo "[push] ${sha:0:12} 는 이미 origin/master 에 들어 있다"
  exit 0
fi
if ! git merge-base --is-ancestor origin/master "$sha"; then
  echo "[push] origin/master 가 HEAD 의 조상이 아니다. git pull --rebase origin master 다음 다시 실행한다" >&2
  exit 1
fi

ref="check/${sha:0:12}"
workflowChange=0
if [ -n "$(git diff --name-only origin/master "$sha" -- .github/workflows)" ]; then
  workflowChange=1
fi

git push origin "$sha:refs/heads/$ref"

if ! command -v gh >/dev/null 2>&1; then
  echo "[push] $ref 로 올렸다. gh 가 없어 CI 링크를 찾지 못한다. GitHub Actions 의 CI Fast 에서 확인한다"
  exit 0
fi

runId=""
for _ in $(seq 1 15); do
  runId=$(gh run list --workflow ci-fast.yml --branch "$ref" --limit 1 --json databaseId --jq '.[0].databaseId // empty' 2>/dev/null || true)
  [ -n "$runId" ] && break
  sleep 2
done
if [ -z "$runId" ]; then
  echo "[push] $ref 로 올렸다. CI Fast run 을 아직 찾지 못했다: gh run list --branch $ref"
  exit 0
fi
url=$(gh run view "$runId" --json url --jq '.url')
echo "[push] $ref 로 올렸다. CI Fast: $url"
if [ "$WAIT" = 0 ]; then
  if [ "$workflowChange" = 1 ]; then
    echo "[push] 이 커밋은 .github/workflows 를 바꿔 master 가 자동으로 이동하지 않는다."
    echo "       통과하면 git push origin ${sha:0:12}:master 로 올린다 (또는 bash tests/push.sh --wait)"
  else
    echo "[push] 통과하면 master 가 자동으로 이동한다. 기다리려면 bash tests/push.sh --wait"
  fi
  exit 0
fi

if ! gh run watch "$runId" --exit-status --interval 20 >/dev/null; then
  echo "[push] CI Fast 실패. master 는 그대로다: $url" >&2
  exit 1
fi

if [ "$workflowChange" = 1 ]; then
  echo "[push] 검사 통과. 워크플로 변경 커밋이라 로컬에서 master 로 올린다"
  git push origin "$sha:refs/heads/master"
  git push origin --delete "$ref" || echo "[push] 검사용 브랜치 $ref 삭제 실패. 직접 삭제한다"
  exit 0
fi

git fetch --no-tags -q origin master
remote=$(git rev-parse origin/master)
if git merge-base --is-ancestor "$sha" "$remote"; then
  echo "[push] 검사 통과. master 가 ${sha:0:12} 로 이동했다"
  exit 0
fi
echo "[push] 검사는 통과했지만 master(${remote:0:12}) 가 이동하지 않았다. advance job 로그를 확인한다: $url" >&2
exit 1
