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

if [ "$(git config --get core.hooksPath || true)" != .githooks ] || [ ! -x .githooks/pre-push ]; then
  echo "[push] 저장소 훅 설치를 확인한다 (bash tests/installHooks.sh)" >&2
  exit 1
fi
delivery=$(git push --porcelain origin "$sha:refs/heads/$ref")
echo "$delivery"

if ! command -v gh >/dev/null 2>&1; then
  echo "[push] $ref 로 올렸다. gh 가 없어 CI 링크를 찾지 못한다. GitHub Actions 의 CI Fast 에서 확인한다"
  [ "$WAIT" = 0 ] || exit 1
  exit 0
fi

runId=""
for _ in $(seq 1 15); do
  runId=$(gh run list --workflow ci-fast.yml --branch "$ref" --commit "$sha" --event push --limit 1 --json databaseId --jq '.[0].databaseId // empty' 2>/dev/null || true)
  [ -n "$runId" ] && break
  sleep 2
done
if [ -z "$runId" ]; then
  echo "[push] $ref 로 올렸다. CI Fast run 을 아직 찾지 못했다: gh run list --branch $ref"
  [ "$WAIT" = 0 ] || exit 1
  exit 0
fi
url=$(gh run view "$runId" --json url --jq '.url')
echo "[push] $ref 로 올렸다. CI Fast: $url"
if [ "$WAIT" = 0 ]; then
  if [ "$workflowChange" = 1 ]; then
    echo "[push] 이 커밋은 .github/workflows 를 바꿔 master 가 자동으로 이동하지 않는다."
    echo "       bash tests/push.sh --wait 로 확인하고 반영한다"
  else
    echo "[push] 통과하면 master 가 자동으로 이동한다. 기다리려면 bash tests/push.sh --wait"
  fi
  exit 0
fi

runPath="repos/:owner/:repo/actions/runs/$runId"
# 같은 후보를 다시 전송하면 GitHub는 새 push 이벤트를 만들지 않는다.
if grep -q '^=' <<< "$delivery"; then
  previous=$(gh api "$runPath" --jq 'select(.status == "completed") | .run_attempt')
  if [ -n "$previous" ]; then
    echo "[push] 기존 후보의 기준을 갱신하기 위해 전체 회차를 다시 실행한다"
    gh run rerun "$runId"
    for _ in $(seq 1 15); do
      attempt=$(gh api "$runPath" --jq '.run_attempt')
      [ "$attempt" -gt "$previous" ] && break
      sleep 2
    done
    [ "$attempt" -gt "$previous" ] || exit 1
  fi
fi

if ! gh run watch "$runId" --exit-status --interval 20 >/dev/null; then
  echo "[push] CI Fast 실패. 원격 반영 여부를 재확인한다: $url" >&2
elif [ "$workflowChange" = 1 ]; then
  echo "[push] 검사 통과. 워크플로 변경 커밋이라 로컬에서 master 로 올린다"
  attempt=$(gh api "$runPath" --jq '.run_attempt')
  DARTLAB_PROMOTION_MODE=local DARTLAB_PROMOTION_RUN="$runId" DARTLAB_PROMOTION_ATTEMPT="$attempt" \
    git push origin "$sha:refs/heads/master" || echo "[push] 전송 실패. 원격 반영 여부를 재확인한다" >&2
fi

git fetch --no-tags -q origin master
remote=$(git rev-parse origin/master)
if git merge-base --is-ancestor "$sha" "$remote"; then
  if [ "$workflowChange" = 1 ]; then
    git push origin --delete "$ref" || echo "[push] 검사용 브랜치 $ref 삭제 실패"
  fi
  echo "[push] 원격 master(${remote:0:12}) 에 ${sha:0:12} 가 포함되어 있다"
  exit 0
fi
echo "[push] master(${remote:0:12}) 에 반영되지 않았다. 기준 변경 시 bash tests/push.sh --wait 로 전체 재검사한다: $url" >&2
exit 1
