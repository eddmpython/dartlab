# DartLab 내부 아키텍처

이 문서는 기여자와 엔진 개발자를 위한 내부 구조 설명이다. 사용자는 내부 레이어를 알지 않아도 `Company`, 다섯 분석 렌즈, `Story`, `Simulate`, `Ask`로 전체 조사 흐름을 완료할 수 있다.

## 설계 모델 열람

[구성 단위](infra/architecture/components.c4)와 [계산·조회 모델](infra/architecture/dartlab.c4)을 함께 열어
[구조도](infra/architecture/views.c4)에서 공시 자료의 전달 경로를 확인한다.
대화형 구조도에서 요소 위에 마우스 포인터를 두고 확대 아이콘을 선택하면 연결된 상세 화면으로 이동한다.
구조도는 자료의 전달 방향을 표시한다. 연결선 자체가 Python import를 허용하지는 않는다.

| 검토할 질문 | 구조도 이동 경로 | 실행 근거 |
|---|---|---|
| 새 소스의 담당과 계층은 명확한가? | 공시 정규화 → `processing` → `endpoints` | [소스 담당과 Python 의존 검사](tests/audit/guard/project.py) |
| 회사 분석과 보고서에 실제 구현을 어떻게 연결하는가? | Python 공개 진입점 → [`implementationBindings`](infra/architecture/components.c4) | [회사 실행](tests/architecture/testCompanyServices.py)과 [자료 소유자 검증](tests/architecture/test_productBindings.py) |
| 공용 화면이 특정 앱에 의존하는가? | DataHub → 터미널 → `webComponents` | [화면 의존과 호출 검사](tests/audit/uiArchitecture.mjs) |
| 두 누적액을 차감할 수 있는가? | 보고서 → 공시 재무 시계열 → `sourceReview` | [분기 차분과 정정](tests/providers/dart/finance/test_flowEvidence.py) |
| 이자와 비지배지분을 한 번씩만 반영했는가? | AI 도구 → 기업 잉여현금흐름 → `cashflowBasis` | [독립 검산](tests/analysis/test_dcfArchitecture.py) |
| 보고서와 AI가 같은 주당 가치를 반환하는가? | `valuationToday` → `valuationTarget` | [등록 도구와 MCP 실행](tests/ai/test_valuationParity.py) |
| 거래금액이 없을 때 집중도 순위가 표시되는가? | 기업과 시장 분석 → `supplyToday` → `supplyTarget` | [금액 관측과 건수](ui/packages/surfaces/src/map/supplyConcentration.test.ts) |
| 검사 중 다른 변경이 먼저 반영되면 어떻게 처리하는가? | `conformance` → `changeReview` → `promotion` | [자동·로컬 전송 시험](tests/pipeline/test_promotionEvidence.py) |

## 구조와 동작을 함께 변경하는 방법

1. Python 최상위 모듈은 `packages`, 그 외 소스 경로는 `roots`로 담당을 지정한다.
   세부 계산 파일을 이동하면 [모델](infra/architecture/dartlab.c4)의 `code`를 변경한다. 디렉터리는 탐색 경로다.
   같은 파일의 다른 함수는 `implementedBy`로 파일 담당 요소를 직접 참조하고 `entry`에 함수 이름을 지정한다.
2. `targetOwner`와 `targetEntry`로 조회 경로가 호출해야 하는 함수를 명시한다.
   [구조 검사](tests/audit/architecturePilot.py)는 담당과 함수 존재 여부를, 실행 시험은 실제 입력과 결과를 검증한다.
   [Guard](tests/audit/guard/rules.py)의 계층 규칙은 독립적으로 유지한다.
3. 후보와 기준 커밋의 차이를 확인한다. 상향 참조, 격리 위반, 미확정 동적 호출이나 필수 근거 누락이 있으면 반영을 중단한다.
   기준을 변경하려면 이전 시험도 새 구현에서 통과하는지 확인한다. 원격 기준이 이동하면 새 기준으로 재검사한다.

저장소 루트에서 Node 22와 Python 개발 환경을 사용한다. 로컬 기준은 `origin/master`이며
`DARTLAB_ARCH_BASE`로 비교할 커밋을 지정할 수 있다. 로컬에 LikeC4 1.46.0이 설치되어 있으면
`DARTLAB_LIKEC4`에 해당 패키지의 `bin/likec4.mjs` 경로를 지정할 수 있다.

```sh
npm ci --workspace landing --ignore-scripts --no-audit --no-fund
uv run --no-sync python -X utf8 tests/run.py gate architecture-pilot
npx --yes likec4@1.46.0 start infra/architecture
```

구현 연결도만 이미지로 확인하려면 Playwright의 Chromium을 설치한 환경에서 다음 명령을 실행한다.

```sh
npx --yes likec4@1.46.0 export png --flat -f implementationBindings --light -o "${TMPDIR:-/tmp}/dartlab-architecture" infra/architecture
```

CI Fast의 `architecture-report`에서 파일 담당, 모듈 의존과 함수별 경계 변경을 확인한다.
로컬에서는 `uv run --no-sync python -X utf8 tests/audit/architecturePilot.py --census --report <저장할 JSON 경로>`를 실행한다.
정기 대조의 기준은 직전 커밋이다. 상세한 [검증 범위](src/dartlab/skills/specs/operation/testing.md)와
[운영 계약](src/dartlab/skills/specs/operation/architecture.md)을 따른다.

## 제품 구조와 코드 구조

제품은 다음 흐름으로 설명한다.

```text
비교 가능한 공시 데이터 -> 다섯 분석 렌즈 -> 판단 워크플로
```

코드는 순환 import와 책임 혼합을 막기 위해 단방향 레이어를 유지한다.

| 내부 구간 | 주요 폴더 | 책임 |
|---|---|---|
| L0 | `core` | 타입, 오류, 메모리, 공통 실행 규율 |
| L1 | `gather`, `providers` | DART, EDGAR, 가격, 매크로 원천 접근 |
| L1.5 | `scan`, `frame`, `synth`, `reference` | 횡단 비교, 정규화, 공유 계약과 레지스트리 |
| L2 | `analysis`, `credit`, `industry`, `quant`, `macro` | 서로 독립적인 다섯 분석 렌즈 |
| L2.5 | `dataHub` | L1부터 L2까지의 데이터 제품을 catalog, query, PIT와 원격 실행 계약으로 연합 |
| L3 | `story`, `simulate` | 하위 렌즈 결과 조립과 결정론 시나리오 실행 |
| L4 | `ai`, `mcp`, `channel` | 질문, 검증, 외부 전달 |

레이어 번호는 import 방향을 지키는 개발 규율이지 제품 등급이나 사용자 학습 순서가 아니다.

## 다섯 렌즈의 격리

`analysis`, `credit`, `industry`, `quant`, `macro`는 각자 계산과 의미 검증을 소유한다. 형제 렌즈를 직접 import해 종합 판단을 만들지 않는다. 다섯 렌즈는 대표 축 결과에 공통 `product` 외피를 추가하지만 엔진별 기존 결과와 세부 축은 그대로 보존한다.

공통 계약은 `src/dartlab/synth/lensContract.py`에 있다. 계약은 구조와 시간 경계만 검증하며 엔진별 점수나 의미를 대신 계산하지 않는다.

## 조립 책임

`story`는 필요한 렌즈의 `product`를 수집하고 같은 Company 세션의 원본 결과를 재사용한다. 공개 Story JSON과 ReportModel에는 제품 계약만 노출하며 원본 계산 결과는 내부 재사용용으로 남긴다. `simulate`는 렌즈 가정과 시나리오를 가정 원장에 보존하지만 결정론 DriverSheet를 몰래 덮어쓰지 않는다. AI는 제품 결론과 시간 경계를 `valueRef`, `dateRef`로 인용한다.

## 핵심 가드

- 형제 렌즈 간 비승인 import 금지
- Story 자체 숫자 계산 금지
- missing, blocked, stale을 0이나 정상으로 변환 금지
- 공통 종합점수 금지
- UI에서 Python 렌즈 의미 재구현 금지
- 같은 target과 period의 Company fetch 재사용

세부 규율과 검사 명령은 [CLAUDE.md](CLAUDE.md)와 [Skill OS](src/dartlab/skills/specs/)를 따른다.
