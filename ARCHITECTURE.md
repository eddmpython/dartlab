# DartLab 내부 아키텍처

이 문서는 기여자와 엔진 개발자를 위한 내부 구조 설명이다. 사용자는 내부 레이어를 알지 않아도 `Company`, 다섯 분석 렌즈, `Story`, `Simulate`, `Ask`로 전체 조사 흐름을 완료할 수 있다.

## 설계 모델 열람

[LikeC4 모델](infra/architecture/dartlab.c4)과 [조회 화면 정의](infra/architecture/views.c4)에서 공시 자료의 전달 경로를 확인한다.
대화형 구조도에서 요소 위에 마우스 포인터를 두고 확대 아이콘을 선택하면 연결된 상세 화면으로 이동한다.
`index`에서 보고서와 AI 도구를 선택하면 가치평가의 현재 구조와 목표 구조를 각각 확인할 수 있다.
기업과 시장 분석을 선택하면 공급망 자료가 회사 카드와 비교표에 전달되는 과정을 확인할 수 있다.
`conformance`는 기존 검사와 추가할 검사를 구분한다. ‘검토할 차이’를 선택하면
`changeReview`에서 기준 커밋과 변경 후보를 대조하는 절차를 확인할 수 있다.
‘독립 검산’을 선택하면 `forecastReview`에서 추정 현금흐름의 결측과 0원이 각각 제외되는 단계를 확인할 수 있다.

| 검토할 질문 | 이동 경로 |
|---|---|
| 두 분기 금액의 연결·별도 기준이 같은가? | 현재 가치평가 → 공시 재무 시계열 → `sourceReview` |
| 이자비용과 부채를 어떻게 반영하는가? | 목표 가치평가 → 기업 잉여현금흐름 → `cashflowBasis` |
| 검사 중 다른 변경이 먼저 반영되면 어떻게 하는가? | 코드 변경의 판정 근거 → 변경 판정 → `promotion` |

화살표는 자료와 근거의 전달 방향이다. 실선은 현재 경로, 빨간 실선은 확인된 문제, 점선은 목표 경로다.
모델에 등록한 파일은 한 요소의 `code`에서만 지정한다. 디렉터리는 탐색 시작점이며 하위 파일 전체의 담당을 의미하지 않는다.
같은 파일의 기능을 별도 요소로 설명할 때는 `implementedBy`로 파일 담당 요소를 참조하고 `entry`에 구현 심볼을 지정한다.
예를 들어 `estimateValues`의 구현은 `assumptions`가 담당하는 파일의 `_proformaFcf`다.
`targetOwner`는 목표 책임을 담당할 요소를 지정한다. 해당 요소에 진입점이 여러 개면 `targetEntry`로 구분한다.
목표 연결은 구현과 호출 검증이 완료될 때 현재 연결로 전환한다.
그림에 생략한 관계의 허용 여부는 [운영 계약](src/dartlab/skills/specs/operation/architecture.md)과
[Guard 검사](tests/audit/guard/rules.py)에서 확인한다. 설계 검토용 모델의 변경은 실행 권한이나 검사 예외를 부여하지 않는다.

저장소 루트에서 다음 명령으로 검증하고 대화형 구조도를 조회한다. 도구는 개발 문서에만 사용한다.

```sh
npx --yes likec4@1.46.0 validate infra/architecture
npx --yes likec4@1.46.0 start infra/architecture
```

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
