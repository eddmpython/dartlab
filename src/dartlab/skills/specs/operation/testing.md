---
id: operation.testing
title: dartlab 테스트 · CI 운영 규칙
kind: curated
scope: builtin
status: observed
category: operation
purpose: dartlab 테스트 · CI 운영 규칙 운영 규칙을 Skill OS에서 확인하고 변경 전후 검증 게이트로 사용한다.
whenToUse:
  - dartlab 테스트 · CI 운영 규칙
  - testing
  - 1. 핵심 원칙 - 4 개로 간다
  - 2. 3-Tier CI 구조
  - Tier 1 - `ci-fast.yml` (PR + master push, 목표 ≤ 3 분)
  - Tier 2 - `ci-full.yml` (master push only, 목표 ≤ 10 분)
  - Tier 3 - `ci-nightly.yml` (cron 15:00 UTC = KST 00:00, 목표 ≤ 45 분)
inputs:
  - 작업 목적
  - 대상 엔진 또는 실행 환경
  - 검증 범위
outputs:
  - selected skill
  - capability/docstring handoff
  - verification gate
capabilityRefs: []
toolRefs:
  - search_reference
knowledgeRefs:
  - start.dartlabSkillOs
  - operation.architecture
  - operation.docstringStandard
  - operation.performanceProfile
sourceRefs:
  - dartlab://skills/operation.testing
procedure:
  - 1. 핵심 원칙 - 4 개로 간다 기준을 확인한다.
  - 2. 3-Tier CI 구조 기준을 확인한다.
  - Tier 1 - `ci-fast.yml` (PR + master push, 목표 ≤ 3 분) 기준을 확인한다.
  - Tier 2 - `ci-full.yml` (master push only, 목표 ≤ 10 분) 기준을 확인한다.
  - Tier 3 - `ci-nightly.yml` (cron 15:00 UTC = KST 00:00, 목표 ≤ 45 분) 기준을 확인한다.
  - '**module scope 권장**: 파일 단위 로드·해제.'
  - '**session scope 지양**: Company 여러 개 로드 누적 시 OOM.'
  - '**function scope**: 필요하면 사용, `gc.collect()` 권장.'
  - root `dartlab` logger 에 stderr `StreamHandler` 자동 부착 (최초 1 회).
requiredEvidence:
  - skillRef
  - executionRef
  - sourceRef
expectedOutputs:
  - 작업 경로
  - 확인한 근거
  - 검증 결과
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
    status: supported
    notes: []
failureModes:
  - Skill OS 검색 없이 과거 문서 경로를 직접 찾음
  - API schema를 skill 본문에 중복해 docstring/capability와 어긋남
  - 검증 게이트 없이 변경 또는 답변을 완료 처리함
forbidden:
  - 삭제된 운영 문서 경로를 공식 진입점으로 안내하지 않는다.
  - 공개 호출 방식, 대표 반환 형태, 오류/제한 동작을 skill과 불일치한 채 방치하지 않는다.
examples:
  - dartlab 테스트 · CI 운영 규칙 규칙 확인
  - testing 작업을 Skill OS에서 시작
source:
  type: absorbed_skills
  absorbedKey: testing
  format: markdown
lastUpdated: '2026-12-29'
testUniverse:
  market: KR
  stockCodes:
    - "005930"
---

## Skill OS 흡수 규칙

- 이 skill이 공식 진입점이다. 삭제된 운영 문서 경로를 다시 안내하지 않는다.
- 공개 호출 방식과 대표 반환 형태는 skill에서 확인하고, 세부 필드는 capability/docstring으로 검산한다.
- 분석이나 변경 결과는 ref, 실행 로그, 테스트 결과로 검증한다.

## 실행 순서

`preflight`는 fast 필수 게이트 전체다. 전체 제품 검증 요청이나 릴리즈 완료를 이것만으로
판정하지 않는다. `tier full/nightly`는 로컬 Python과 OS에서 실데이터 shard를 모두 실행한다.
다른 Python/OS 조합은 CI matrix 증거가 필요하다. `tier`는 선택한 non-blocking 검사도 실패하면
실패로 보고하며, CI의 개별 `gate`는 non-blocking 실패를 경고로 남긴다. skip과 dry-run은 동작
검증 성공이 아니다. 릴리즈의 최종 필수 범위는 `operation.contributionWorkflow`를 따른다.

- 1. 핵심 원칙: 4 개로 간다 기준을 확인한다.
- 2. 3-Tier CI 구조 기준을 확인한다.
- Tier 1: `ci-fast.yml` (PR + master push + 검사용 브랜치 `check/**` push, 목표 ≤ 3 분) 기준을 확인한다.
- Tier 2: `ci-full.yml` (master push only, 목표 ≤ 10 분) 기준을 확인한다.
- Tier 3: `ci-nightly.yml` (cron 15:00 UTC = KST 00:00, 목표 ≤ 45 분) 기준을 확인한다.
- **module scope 권장**: 파일 단위 로드·해제.
- **session scope 지양**: Company 여러 개 로드 누적 시 OOM.
- **function scope**: 필요하면 사용, `gc.collect()` 권장.
- root `dartlab` logger 에 stderr `StreamHandler` 자동 부착 (최초 1 회).

## L0~L1.5 완료 게이트

core/gather/providers(dart,edgar)/scan/frame/synth/reference 경계 변경은 Guard strict 명령을
통과해야 완료다. `edinet` 은 API 통신 불가 deferred provider 로 provider strict scope 에서 제외한다.

```bash
python -X utf8 tests/audit/dartlabGuard.py strict --scope l0-l15 --providers dart,edgar
```

Guard strict 는 cycle scan, architecture pytest, provider mirror, gather gate, provider gate, public API smoke 를 순서대로 실행하고 `externalGates[]` 에 원 명령과 결과를 남긴다. CI Fast 의 `architecture-l0-l15` job 은 이 gate 를 warning 이 아니라 failure 로 다룬다.

## Guard Index 회귀 방지 체계

pytest 는 회귀를 실패시키는 표면이고, 전수조사는 AST/import graph/baseline scanner 가 맡는다. 전체 `pytest tests/ -v` 실행은 메모리·시간 비용이 커서 품질 증명의 기본값으로 쓰지 않는다.

공식 gate 는 3 단계다.

- `quick`: 변경 파일과 reverse dependency 영향 테스트만 실행한다. 목표 5~15 초. 개발 중 기본 확인.
- `strict-l0-l15`: L0~L1.5 architecture/provider/gather/public API gate. PR 필수 fail gate.
- `full-census`: 전체 repo 전수조사. nightly/release 전 확인.

Guard Index 공식 interface:

```bash
python -X utf8 tests/audit/dartlabGuard.py quick
python -X utf8 tests/audit/dartlabGuard.py strict --scope l0-l15 --providers dart,edgar
python -X utf8 tests/audit/dartlabGuard.py full --baseline tests/audit/_baselines/dartlabGuard.json
python -X utf8 tests/audit/dartlabGuard.py strict --scope l0-l15 --providers dart,edgar --json
```

### push 전 검사와 test-fast 분할

로컬은 전체 test-fast를 실행하지 않는다. 검사용 브랜치 push 전 pre-push는
`tests/run.py push-check`만 실행한다. 기준(`origin/master`와의 merge-base)부터 바뀐 `.py`의
ruff format·check와, Guard Index가 고른 영향 테스트 가운데 test-fast marker에 해당하는 것만
실행한다. 영향 테스트가 없거나, 공용 계약이 바뀌어 전수가 필요하면 로컬 pytest를 건너뛴다.
전체 검사는 GitHub CI Fast가 맡는다.

CI Fast는 구조·테스트 참조·타입·의존성·보안 검사에 동일한 기준 커밋을 전달한다.
변경을 조회하지 못하거나 검사 도구가 유효한 결과를 생성하지 못하면 통합을 차단한다.
공개 함수 이름 검색은 테스트 참조를 확인한다. 변경 0건과 검사 실패를 구별하고 비교 기준을 보고서에 기록한다.
Pyright 오류와 경고, 의존성 진단, 설치 환경과 잠금 파일의 보안 감사 결과는 각각 0건이어야 한다. 기준과 동일한 진단도 차단한다. 타입 검사는 선택 기능의 패키지를 포함하며 뉴스 모델은 타입 정보가 포함된 배포 파일을 검사 전용 임시 경로에 설치한다.
Radon E/F 등급 함수와 Vulture 신뢰도 90% 이상 미사용 진단도 허용하지 않는다. 계층 간 의존 규칙은 `lint-imports`로 검사하며 규칙 위반과 검사 실패를 모두 차단한다.
화면 계약은 CI Fast의 `architecture-pilot`에서 검증한다. 공개 앱과 로컬 앱의 Svelte 오류와 경고를 모두 차단하고 `npm --workspace landing test`(공용 화면 `ui/packages/surfaces` 포함)와 `npm --workspace @dartlab/ui-runtime test`를 전부 실행한다. 공개 앱은 서비스 워커를 브라우저 화면과 분리해 WebWorker 타입으로 검사한다.

CI Fast의 `test-fast`는 `GATES["test-fast"].shards`(8) 묶음으로 나눠 동시에 실행한다.
`tests/shard.py`가 수집한 테스트를 파일 단위로 묶고 파일마다 테스트 수를 무게로 LPT 배정해
묶음마다 비슷한 양을 받게 한다. 같은 수집 결과에서는 어느 runner에서든 같은 배정이 나온다.
로컬 재현은 `tests/run.py gate test-fast --shard 3/8`이다. matrix의 shard 항목 수와
`shards` 값이 다르면 `audit-self`와 `test_runEntrypoint`가 막는다.

### Push 영향 테스트와 nightly 전수

`ci-full.yml`의 `test-full`은 push의 이전 commit부터 HEAD까지 변경 파일을 구하고,
Guard Index import graph의 역방향 전이 closure를 계산한다. 영향 module의 mirror 테스트
폴더와 그 module을 직접 import하는 테스트 파일만 실행한다. 기준 commit을 확인할 수 없거나
공용 계약인 `pyproject.toml`, `uv.lock`, `tests/conftest.py`, `tests/run.py`, root facade,
공용 fixture가 바뀌면 `tests/` 전수로 fail closed 한다. 실행 계획은
`impact-test-plan.json`과 Actions artifact에 남긴다.

`ci-nightly.yml`의 `test-full-nightly`는 선택기를 우회하고 같은 marker와 timeout 계약으로
`tests/` 전수를 매일 실행한다. 동적 import, 데이터 결합, 공유 fixture처럼 정적 graph가
설명하지 못하는 영향은 이 게이트가 보완한다.

nightly에서 push 선택 실행이 놓친 회귀가 발견되면 아래 순서로 선택 규칙에 되먹임한다.

1. 실패한 테스트 경로와 최초 실패 commit을 nightly artifact에서 확인한다.
2. 같은 commit의 `impacted-test-plan-*` artifact에서 변경 파일, 영향 module, 선택 target을 확인한다.
3. 누락 원인이 정적 import면 `reverseImportClosure` 회귀 표본을 추가한다.
4. 동적 결합이나 공용 계약이면 `selectImpactedTestTargets`의 명시 mapping 또는 full trigger를 추가한다.
5. 알려진 전이 사슬 테스트와 누락 재현 테스트를 먼저 통과시킨 뒤 규칙을 반영한다.

Unit marker 테스트는 fixture setup 이전부터 strict offline guard를 적용한다. 외부 통신이
계약인 테스트만 `network` marker를 함께 선언하며 fast unit 선택에서는 제외한다.

기존 audit script 는 제거하지 않는다. Guard Index 는 기존 script 를 rule source 로 사용하고, AST index 와 baseline ledger 결과를 같은 실행 표면으로 묶는다. `full-census` 는 nightly/release 용 전수조사이며 `tests/audit/_baselines/dartlabGuard.json` 을 대표 원장으로 사용한다.

## audit / lint 스크립트 인벤토리

`tests/audit/` 의 모든 audit·lint 스크립트는 본 spec 또는 명시한 다른 SSOT 에 등록되어야 한다. 표 외 신규 스크립트는 PR 차단. **`scripts/` 폴더 절대 금지**: 새 도구는 무조건 도메인 폴더 (`tests/audit/`, `src/dartlab/{engine}/`, `.github/scripts/`, `notebooks/_scripts/`, `landing/_scripts/`, `blog/_scripts/`, `.claude/`) 안에 둔다.

### Guard Index 가 subprocess 로 호출하는 게이트 (PR 필수)

`tests/audit/dartlabGuard.py` 의 `strict --scope l0-l15` 와 `full` 명령이 직접 실행한다. 단독 호출도 가능.

| 스크립트 | 룰 | 실행 트리거 |
|---|---|---|
| `tests/audit/architecturePilot.py` | 기준 커밋과 후보의 모델 담당, 함수 단위 예외, 필수 공시·평가·조회·전송 시험 | CI Fast `architecture-pilot`, 정기 구조 대조 |
| `tests/audit/cycleScan.py` | 모듈 import 양방향 사이클 검출 (단방향 허용). `--strict-toplevel` 옵션 | Guard `strict` 의 1 번째 게이트 |
| `tests/audit/folderMirror.py` | `providers/` 폴더 mirror 검증 (P-트랙 룰 2). `--providers dart,edgar --strict` | Guard `strict` 의 2 번째 |
| `tests/audit/gatherGate.py` | gather/ 도메인 8 룰 통합 audit (G+ 격상 후 G-트랙) | Guard `strict`/`full` |
| `tests/audit/providerGate.py` | P-트랙 11 룰 통합 gate (한 번에 11 audit). `--providers dart,edgar` | Guard `strict`/`full` |

### Provider P-트랙 룰별 단독 lint (providerGate 가 묶음 호출)

| 스크립트 | 룰 |
|---|---|
| `tests/audit/folderSize.py` | P-트랙 룰 3: 폴더 vs 단일 `.py` 임계 검증 |
| `tests/audit/initThin.py` | P-트랙 룰 4: `__init__.py` thin 검증 |
| `tests/audit/underscoreModules.py` | P-트랙 룰 5: `_*.py` 파일명 검증 |
| `tests/audit/limitDefault.py` | P-트랙 룰 8: provider collection-반환 메서드 `limit` keyword 기본값 검증 |
| `tests/audit/providerSymmetry.py` | P-PR 트랙: provider method-level symmetry 측정 게이트 |
| `tests/audit/behaviorCoverage.py` | P-PR 트랙: 행동 테스트 커버리지 (providers/ 공개 method ↔ tests/providers/ 매핑). `--mode baseline\|strict` |

### docstring 게이트

| 스크립트 | 룰 |
|---|---|
| `tests/audit/docstring4Section.py` | P-트랙 룰 6: 4 섹션 (Args/Returns/Raises/Example) 최소 게이트. PR 차단 |
| `tests/audit/docstring9Section.py` | G+ 트랙 룰 6b: 9 섹션 rich docstring 측정 (warn-only) |
| `tests/audit/docstringNineSection.py` | P-PR 트랙: providers 한정 9 섹션 측정 게이트 |
| `tests/audit/docstring_coverage.py` | W-C 트랙: 9 섹션 충족률 측정 |

상세 9섹션 표준은 [operation.docstringStandard](/skills/operation.docstringStandard)를 따른다.

### 코드 품질·구조 게이트

| 스크립트 | 룰 |
|---|---|
| `tests/audit/qualityGate.py` | radon 복잡도 + vulture 죽은 코드 자동 검사 |
| `tests/audit/releasePolicy.py` | PyPI 발행 버전 기준 patch 한 단계, staged/lock/tag 일치. Git hook과 배포 공통 |
| `tests/audit/commitPolicy.py` | 커밋 메시지와 공개 산출물 작성 규칙. 추적되는 Git hook에서 실행 |
| `tests/audit/coreBoundary.py` | core 경계 lint. `src/dartlab/core/`의 거주 자격은 `operation.architecture`를 따른다. |
| `tests/audit/overSplitInventory.py` | 과분할 폴더 인벤토리 (operation.code 룰 1) |
| `tests/audit/staleImports.py` | stale top-level import lint: `from dartlab import X` / `import dartlab as Y` 잔존 검출 |
| `tests/audit/stale_references.py` | 폐기된 API/이름이 코드에 잔존하는지 검증 |
| `tests/audit/namingConsistency.py` | 매개변수 의미 일관성 lint: `core/naming/aliases.json` 표준 사전 검사 |
| `tests/audit/snakeCaseInventory.py` | camelCase 100% 인벤토리: snake_case 식별자 카운트 |
| `tests/audit/structureMap.py` | dartlab 전체 구조 맵 자동 생성 (refactor 보조) |
| `tests/audit/testCoverageGate.py` | Track 6: `src/` 새 함수 vs `tests/` 참조 매핑 강제 |
| `tests/audit/lint_camelcase_ast.py` | camelCase + docstring AST lint, diff 기준 (legacy 비차단) |
| `tests/audit/lint_layer_designation.py` | 계층 명명 lint: alias 금지 강행 |
| `tests/audit/checkSilentFail.py` | Silent-fail 패턴 lint (2026-04-19 사고 회귀 차단) |

### Smoke · timing · 데이터 품질

| 스크립트 | 룰 |
|---|---|
| `tests/audit/bootstrapTiming.py` | Company 첫 호출 5 초 약속 wall-clock regression. `--threshold 5.0` p95 |
| `tests/audit/mutationSmoke.py` | `dartlab.core` 자작 mutation smoke (Windows 호환, Track 5) |
| `tests/audit/productSmoke.py` | 사용자 공개 API 제품 스모크. `fixtures`와 `empty` 모드는 strict offline으로 외부 네트워크를 차단한다. |
| `tests/audit/externalVenvSmoke.py` | 외부 venv 설치된 dartlab 8 엔진 smoke (nightly CI + 수동 공용) |
| `tests/audit/dataQualityAudit.py` | 전 엔진 데이터 전수조사 (208 호출 품질) |
| `tests/audit/validateNotebooks.py` | Jupyter 노트북 코드 셀 Python syntax 검증 |
| `tests/audit/publicApiCoverage.py` | 공개 API 시나리오 매핑 감사 |
| `tests/audit/memoryBudgetAudit.py` | `withMemoryBudget` 공개 시나리오 매핑 감사. 메모리 작업 진입은 `operation.performanceProfile`을 따른다. |

> **flaky 처리 SSOT** = `tests/conftest.py` 의 `network` 마커 → `reruns=2` (pytest-rerunfailures). 별도 자동 quarantine 시스템(옛 flakyAudit)은 두지 않는다. placeholder 였고 데이터소스(`flakyGates.json`) 부재로 작동 0이라 폐기(debt-honesty P2-8). flaky 의심 테스트는 `@pytest.mark.network` 부착으로 rerun 안전망에 든다.

### 진척 측정

| 스크립트 | 역할 |
|---|---|
| `src/dartlab/skills/measureProgress.py` | baseline 부채 · docstring backlog · pytest marker 분포 통합 시계열 |

## 프로젝트 아키텍처 검증

`uv run --no-sync python -X utf8 tests/run.py gate architecture-pilot`으로 실행한다.
비교 기준은 로컬 `origin/master` 또는 CI에서 고정한 `DARTLAB_ARCH_BASE`다. Node 22와 LikeC4 1.46.0을 사용한다.

- 최초 실행 전에 저장소 루트에서 `npm ci --workspace landing --workspace @dartlab/ui-local --workspace @dartlab/ui-runtime --ignore-scripts --no-audit --no-fund`로 화면 검사 의존성을 설치한다.
- `tests/audit/guard/project.py`의 소스 범위에서 누락·중복·빈 담당을 차단한다. Git 추적 파일과 로컬 미추적 소스를 포함하고 무시 파일은 제외한다.
- 라이브러리 전체의 상향·격리 대상 참조와 미해결 동적 호출을 파일, 호출자, 대상, 심볼, 방식과 실행 시점으로 비교한다. 비교 기준에 동일한 참조가 남아 있어도 위반이 하나 이상이면 실패한다. 허용 패키지는 실제 경로 검증 함수에 전달된 문자열 상수로 확인하며, 가변 허용 목록과 동명 함수로 대체한 검증은 인정하지 않는다.
- 모델에서 기존 현재 전달의 삭제, 역전, 계획 상태 전환을 차단한다. `ui`와 `landing/src`의 패키지 의존과 모델이 지정한 TypeScript·Svelte 호출 대상을 대조한다. 실행 결과는 별도로 검증한다.
- 보고서의 `initialization`에서 Python 모듈 및 클래스 본문의 직접 import 순환을 차단하고 변경 모듈의 직간접 참조 범위를 확인한다. 조건부·함수 내부 호출과 삭제한 모듈의 과거 영향은 이 수치에 포함하지 않는다.
- `tests/fixtures/cashFlow.json`의 분기 금액과 보류를 Python, 웹 상세표, 터미널, 기업 재무표에서 같은 기준으로 검증한다. 원본과 역순 모두 확인한다. 상세표와 Python은 보류 사유와 정정 후 차감에 사용한 접수번호도 대조한다.
- 운영 점검 요약은 실행별 최종 성공률, 제외 수, 연속 실패부터 다음 성공까지의 평균 관측 간격과 미복구 여부를 구분한다. 취소·진행 중인 실행은 분모에서 제외한다. 재시도별 성공률과 서비스 가동률은 이 표본으로 추정하지 않는다.
- 영향 시험 선택 결과와 무관하게 필수 표본을 실행한다. 기준 검사기나 시험이 변경되면 기존 검사도 후보 구현에서 확인한다. 생략과 근거 누락은 실패다.
- 독립 검산의 허용 오차는 해당 합성 표본에서만 적용한다. 최초 차이가 유지돼도 다른 연도의 오차 증가를 허용하지 않는다. 수치가 일부 개선돼도 허용 오차를 초과하면 실패다.
- `tests/architecture/test_productBindings.py`는 설치된 자료 공급자의 계층과 등록된 실행 대상을 대조한다. `tests/architecture/test_import_direction_layers.py`는 동일한 Guard 규칙으로 공개 호환 경로도 검사한다.
- 정기 검사는 Guard 전수 검사와 모델을 대조한다. 실제 자료 검산은 `tests/realData/test_analysis.py`에서 수집한 공시의 접수번호·원금액과 분기 차분 결과를 확인한다.
