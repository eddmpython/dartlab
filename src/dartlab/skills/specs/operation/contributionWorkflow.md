---
id: operation.contributionWorkflow
title: 기여 작업 흐름과 커밋 규칙
kind: curated
scope: builtin
status: observed
category: operation
purpose: DartLab 변경 작업에서 코드 규칙, 검증 범위, 커밋 방식을 일관되게 적용한다.
whenToUse:
  - 기여 작업 흐름
  - 커밋 규칙
  - 코드 변경 전 운영 규칙 확인
  - 공개 산출물 작성 규칙
  - 릴리즈 버전과 태그 발행
inputs:
  - 변경 목적
  - 변경 대상 파일
  - 검증 범위
outputs:
  - 적용한 운영 규칙
  - 검증 결과
  - 커밋 단위와 메시지
  - push 판단과 근거
capabilityRefs: []
toolRefs:
  - git
  - test-lock
knowledgeRefs:
  - start.dartlabSkillOs
  - operation.code
  - operation.architecture
  - operation.testing
sourceRefs:
  - dartlab://skills/operation.contributionWorkflow
procedure:
  - start.dartlabSkillOs에서 공식 Skill OS 진입점을 확인한다.
  - operation.code, operation.architecture, operation.testing 중 변경 범위에 맞는 규칙을 먼저 읽는다.
  - 변경은 한 논리 단위로 묶고, unrelated dirty worktree는 되돌리지 않는다.
  - 검증은 변경 범위에 맞게 최소 충분하게 실행하고 결과를 남긴다.
  - 검증한 본인 변경을 명시 경로로 커밋하고 한국어 메시지로 남긴다.
  - 전체 미푸시 범위를 검토한 뒤 일반 push까지 완료하며 별도 확인을 다시 요청하지 않는다.
  - 릴리즈 지시가 있으면 PyPI 발행 완료 버전에서 patch 한 단계만 올리고 필수 배포 검증을 마친다.
requiredEvidence:
  - skillRef
  - testRef
  - gitDiffRef
  - executionRef
  - sourceRef
expectedOutputs:
  - 변경 요약
  - 검증 명령과 결과
  - 커밋 메시지
runtimeCompatibility:
  server:
    status: supported
  localPython:
    status: supported
  mcp:
    status: supported
  webAi:
    status: supported
  pyodide:
    status: unsupported
    notes:
      - 저장소 파일 변경과 git 커밋은 로컬 작업환경에서 수행한다.
failureModes:
  - Skill OS 규칙 확인 없이 코드 변경을 시작함
  - 전체 add로 unrelated 변경을 커밋에 포함함
  - 검증 결과 없이 완료 처리함
  - push를 항상 별도 요청 대기로 단순화하거나 전체 미푸시 범위를 확인하지 않음
  - 공개 산출물에 도구·모델·작성자 생성 표식을 남김
forbidden:
  - "`git add .` 또는 `git add -A` 로 넓게 staging하지 않는다."
  - unrelated 변경을 되돌리거나 같은 커밋에 섞지 않는다.
  - 커밋 메시지와 공개 문서에 assistant identity, 모델명, vendor명, generated-by 표식을 쓰지 않는다.
  - 실패한 검증을 통과한 것처럼 적지 않는다.
  - 운영자의 정확한 목표 버전 지시 없이 major 또는 minor를 올리지 않는다.
examples:
  - 코드 변경 전 operation.code와 operation.testing을 확인한다.
  - "문서 변경 커밋은 `문서: README Skill OS 안내 정리`처럼 범주와 내용을 함께 적는다."
  - "완결된 master 작업은 검증 후 커밋과 일반 push까지 완료한다. UI 변경은 실제 화면 검수도 수행한다."
source:
  type: skill_os
  format: markdown
lastUpdated: '2026-10-01'
testUniverse:
  market: KR
  stockCodes:
    - "005930"
---

## 원칙

기여 작업은 Skill OS에서 시작한다. 저장소의 공식 규칙은 `start.dartlabSkillOs`를 통해 찾고, 변경 범위에 맞는 `operation.*` skill을 확인한 뒤 작업한다.

문서 소유권: 공개 계약은 Skill OS, 공개 진입·공통 안전 경계는 루트 `CLAUDE.md`, 운영자 개인 약속은 로컬 memory다. 같은 규칙을 두 층에 복제하지 않는다.

코드 변경은 기존 구조와 책임 경계를 우선한다. 새 abstraction은 중복이나 복잡도를 실제로 줄일 때만 추가하고, unrelated 정리 작업은 같은 변경에 섞지 않는다.

## 코드 규칙

- 식별자와 파일명은 기존 DartLab 규칙을 따른다. Python 함수·메서드·변수·파일명은 camelCase, 클래스는 PascalCase, 모듈 상수는 ALL_CAPS를 기본으로 한다.
- 공개 API, 대표 반환 형태, 오류·제한 동작은 Skill OS와 capability/docstring이 어긋나지 않게 유지한다.
- 계층 경계는 `operation.architecture`를 따른다. L2 엔진 간 직접 import, L1.5 sibling cross import, 표현/전송 helper의 비즈니스 로직 유입을 회귀로 본다.
- provider와 대용량 데이터 경로는 `operation.code`의 메모리-safe 룰을 따른다. eager cross-scan, full dataframe 기본 반환, baseline 증가를 새 코드에 만들지 않는다.

## 검증 규칙

- 테스트는 변경 범위에 맞게 좁게 시작하고, shared behavior나 계층 경계를 건드리면 architecture/audit gate까지 넓힌다.
- 긴 테스트나 pytest 직접 실행이 필요한 경우 `tests/test-lock.sh`를 우선 사용한다.
- Guard Index 관련 회귀 작업은 `operation.testing`, `operation.code`, `operation.architecture`의 절차를 함께 적용한다.
- 실패한 검증은 숨기지 않는다. 기존 실패인지, 이번 변경으로 생긴 실패인지 구분해 기록한다.

## 커밋 규칙

- 저장소 기본 작업 브랜치는 `master`다. 별도 로컬 브랜치와 worktree를 만들지 않는다. 원격의 검사용
  브랜치 `check/<sha12>`는 push 흐름(아래 Push 판단 규칙)이 만들고 지우는 것이며 작업 브랜치가 아니다.
  외부 기여자는 fork의 `master`에서 작업하고 PR로 제출한다.
- 커밋은 한 논리 단위로 나눈다. 기능 변경과 생성 산출물 동기화가 분리 가능한 경우 별도 커밋으로 둔다.
- 변경 작업의 기본 완료 범위는 검토, 검증, 커밋, 일반 push까지다. 별도 커밋·push 요청을 기다리지 않는다.
- staging은 명시 경로만 사용한다. 예: `git add README.md src/dartlab/skills/specs/operation/contributionWorkflow.md`.
- 전체 staging 명령 (`git add .`, `git add -A`)은 사용하지 않는다.
- 커밋 메시지는 한국어로 작성하고, 변경 범주와 내용을 함께 담는다. 예: `문서: Skill OS 운영 안내 추가`.
- 커밋 메시지와 공개 산출물에는 assistant identity, 모델명, vendor명, generated-by 표식을 남기지 않는다.

## Push 판단 규칙

완결된 작업은 아래 검증을 마친 뒤 별도 승인 없이 일반 push한다. 이는 DartLab 변경 작업에 대한
기본 위임이며, 전역 안내의 "push는 별도 권한"을 매번 새 확인이 필요한 것으로 해석하지 않는다.

1. 운영자가 push 보류를 명시했으면 해제 지시 전까지 보류한다. force push, tag 이동, 공개 이력
   재작성은 이 기본 위임에 포함되지 않으며 운영자의 직접 지시가 필요하다.
2. 현재 브랜치와 원격을 확인한다. 기본 작업 대상은 `master`와 `origin/master`다.
   `git log origin/master..HEAD`와 `git diff --name-only origin/master..HEAD`로 전체 미푸시 범위를
   검토한다. 다른 작업의 미검증 커밋이 함께 나가는지도 확인한다.
3. 변경에 맞는 테스트와 필수 게이트를 통과시킨다. 실패는 수정하고 해당 검증을 다시 실행한다.
   검증 우회 플래그로 push하지 않는다.
4. 사용자 화면이나 화면 배선(`landing/src`, `ui/packages/surfaces`, `ui/packages/runtime`,
   `ui/apps/local`)이 바뀌었으면 `operation.uiQa`에 따라 실제 화면과 핵심 동작을 직접 검수한다.
   검수를 통과한 UI 변경도 별도 승인 없이 일반 push한다.
5. 관련 없는 미커밋 변경은 보존하고 staging에서 제외한다. 그런 파일이 있다는 이유만으로 검증한
   본인 커밋의 push를 보류하지 않는다. 본인 커밋이 그 미커밋 변경에 의존하면 먼저 의존성을 해소한다.
6. `bash tests/push.sh`로 올리고 원격 반영을 확인한 뒤 커밋 ID와 검증 결과를 보고한다. 인증·권한 문제,
   원격 충돌, 실제 검증 실패 등으로 진행할 수 없으면 구체적인 원인을 보고한다.

### push 흐름

`master`에 직접 올리지 않고 검사용 브랜치를 거친다. 전체 검사는 로컬이 아니라 GitHub CI Fast가 한다.

1. `bash tests/push.sh`는 HEAD를 원격 `check/<sha12>`로 올린다. 이때 pre-push는 버전 정책과
   `tests/run.py push-check`(바뀐 `.py`의 ruff format·check와 영향 받는 test-fast 테스트)만 실행한다.
2. `check/**` push가 CI Fast를 시작하면 해당 회차의 `master` 전체 커밋 ID를 고정한다.
   `architecture-pilot`은 `DARTLAB_ARCH_BASE`로 이 기준을 받아 후보와 대조한다.
   모든 필수 게이트(test-fast 8묶음 포함)가 통과하면
   `advance` job(`.github/scripts/ops/advanceMaster.py`)이 `master`를 그 커밋으로 fast-forward하고,
   GITHUB_TOKEN push가 깨우지 못하는 master push 워크플로(CI Full, CodeQL, 발행 알림, 랜딩 배포)를
   `workflow_dispatch`로 실행한 다음 검사용 브랜치를 지운다. 하나라도 실패하면 `master`는 그대로다.
3. `.github/workflows`를 바꾼 커밋은 GITHUB_TOKEN이 `master`로 올리지 못한다. `advance`는 경고만 남기고,
   `bash tests/push.sh --wait`가 CI 통과를 확인한 다음 로컬 자격증명으로 `master`에 push한다.
4. 두 반영 경로에서 `.githooks/pre-push`가 실제 원격·후보 커밋과 `refs/heads/master`를 확인한다.
   기준판의 `.github/scripts/ops/promotionEvidence.py`가 GitHub API에서 같은 저장소·후보·실행 ID·회차의
   `check/<sha12>` push와 작업별 실행 단계를 조회한다. 기준판과 후보판의 필수 검사 합집합을 모두 확인한다.
   자동 반영 시 현재 진행 중인 `advance`, 로컬 반영 시 완료된 성공 실행만 인정한다. 검증기와
   `architecture-pilot`이 모두 없던 최초 도입 기준판에 한해 후보판 검증기를 실행한다.
5. `--wait`는 성공·실패 후 원격을 다시 조회해 후보 포함 여부를 확인한다. 기준이 변경되면 기존 승인은
   무효다. 새 기준이 후보의 조상이면 `bash tests/push.sh --wait`를 다시 실행한다. 이미 전송한 동일
   후보의 작업이 완료됐으면 전체 회차를 새로 실행한다. 조상이 아니면 원격 변경을 통합한 후 재검사한다.
   직접 push에 기존 성공 기록을 사용할 때도 같은 검증을 적용한다. 기록이 없으면 기존 전체
   `tests/run.py preflight`를 유지한다. 훅을 설치하지 않은 별도 클라이언트는 이 검증의 범위 밖이다.

일반 push는 현재 커밋뿐 아니라 모든 미푸시 조상 커밋을 함께 올린다. 소유권이나 검증이 불명확한
변경을 섞지 않고, 해결할 수 있는 문제는 작업 안에서 해결한 뒤 push까지 이어간다.

## 릴리즈 버전과 완료 강행 규칙

릴리즈는 운영자의 발행 지시가 있을 때만 한다. 일반 commit과 push의 기본 위임은 발행 위임이 아니다.
발행 지시가 있어도 별도의 정확한 목표 버전 지시가 없으면 **PyPI에 발행 완료된 버전의 patch만
정확히 1 올린다.** 현재 `0.12.0` 다음은 `0.12.1`, 그다음은 `0.12.2`다. 기능 추가, 변경 규모,
SemVer의 일반 원칙은 minor(가운데) 또는 major(첫 번째)를 올릴 권한이 아니다.

- minor/major 변경은 운영자가 정확한 목표 버전을 직접 지시한 경우에만 별도 정책 변경으로 다룬다.
  `releasePolicy.py`에는 이를 추정해서 허용하는 플래그나 환경변수를 두지 않는다.
- 문제를 먼저 해결하고 검증을 완료한 뒤 버전을 한 번 확정한다. 발행 중인 버전을 건너뛰거나
  수정 라운드마다 번호를 올리지 않는다. 공개한 태그를 이동하거나 삭제하지 않는다.
- 검사 정본은 `tests/audit/releasePolicy.py`다. staged `pyproject.toml`과 `uv.lock`, 실제 push ref,
  배포 태그를 각각 읽는다. PyPI 발행 버전을 확인할 수 없으면 성공으로 추정하지 않는다.
- Git hook 정본은 `.githooks` 한 곳이다. `bash tests/installHooks.sh`로 설치하고
  `git config --get core.hooksPath`가 `.githooks`인지 확인한다. 이전 `tests/hooks` 경로는 사용하지 않는다.
- pre-commit은 버전과 공개 산출물을 검사한다. pre-push는 버전을 검사하고, 검사용 브랜치 push에는
  `tests/run.py push-check`를, `master` push에는 CI 통과 확인 또는 `tests/run.py preflight` 전체를 실행한다.
  skip 환경변수, `--no-verify`, 종료코드 손실로 검증을 우회하지 않는다.
- 배포는 버전 검사, CI Full, CI Nightly의 전체 실데이터 shard, wheel 설치·번들·런타임 검증이
  끝나야 진행된다. 발행 후에는 PyPI 새 환경 설치, 실제 공개 호출, GitHub 첨부를 확인한다.
- `preflight`는 fast 필수 게이트이며 전체 제품 검증의 동의어가 아니다. 전체 검증 요청에는
  full/nightly matrix와 실제 사용까지 대조하고, 실패·skip·자격증명 부재·미검증 범위를 따로 보고한다.
  non-blocking 검사 실패나 테스트가 수집되지 않은 결과를 정상 동작의 증거로 세지 않는다.

로컬 Git hook은 Git의 `--no-verify` 자체를 제거할 수 없다. 원격 배포에서도 같은 버전 검사를
실행해 로컬 hook 미설치가 발행 권한으로 바뀌지 않게 한다. 정책 코드 자체의 변경도 운영자의
명시 지시에 종속되며, 에이전트가 검사 통과를 위해 승인 사실을 만들어서는 안 된다.

## 공개 산출물 작성

README, Skill OS, landing page, blog, JSON index는 사용자가 직접 읽는 공개 산출물이다. 표현은 주체 중립적으로 쓴다.

운영 실패나 폐기 이력은 필요한 경우에만 짧게 남긴다. 내부 사유, 방어적 문구, 도구 중심의 표현보다 현재 운영 원칙과 사용자가 따라야 할 절차를 먼저 적는다.

## 자동화 경계

저장소 공통 강제 수단은 Git에 추적되는 `tests/**`, `.github/workflows/**`, lint와 audit 설정이다.
새 clone에서 실행할 수 없는 개인 설정과 로컬 hook은 공통 계약으로 간주하지 않는다.

`.claude/**`와 개인 memory는 운영자 로컬 보조 장치일 수 있지만 이 skill의 정본도, CI 통과의 증거도
아니다. 로컬 hook이 막았다는 사실만으로 제품 결함을 확정하지 않고, 로컬 hook이 통과했다는 사실만으로
검증 완료를 선언하지 않는다.

모든 기여자에게 강제해야 하는 규칙은 추적되는 test 또는 audit로 구현하고 CI에 연결한다. 문서에는
현재 저장소에서 재현 가능한 강제 수단만 적는다. 검증 우회 플래그로 추적되는 gate를 건너뛰지 않는다.
