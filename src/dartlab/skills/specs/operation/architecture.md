---
id: operation.architecture
title: dartlab 아키텍처 — 전체 청사진
kind: curated
scope: builtin
status: observed
category: operation
purpose: dartlab 아키텍처 — 전체 청사진 운영 규칙을 Skill OS에서 확인하고 변경 전후 검증 게이트로 사용한다.
whenToUse:
  - dartlab 아키텍처 — 전체 청사진
  - architecture
  - 1. 레이어 — L0→L4 (L1.5와 L2.5 dataHub 포함) 구조로 간다
  - 2. 5 L2 분석엔진 — 두 소비자를 최고로 지원한다
  - 소비자별 차이
  - 3. 모듈 제공 패턴 — analysis 기준 (5 L2 엔진 동일)
  - 4. import 방향 — L0 ← L1 ← L1.5 ← L2 ← L2.5 dataHub ← L3 하향만 허용한다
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
sourceRefs:
  - dartlab://skills/operation.architecture
procedure:
  - 1. 레이어 — L0→L4 (L1.5와 L2.5 dataHub 포함) 구조로 간다 기준을 확인한다.
  - 2. 5 L2 분석엔진 — 두 소비자를 최고로 지원한다 기준을 확인한다.
  - 소비자별 차이 기준을 확인한다.
  - 3. 모듈 제공 패턴 — analysis 기준 (5 L2 엔진 동일) 기준을 확인한다.
  - 4. import 방향 — L0 ← L1 ← L1.5 ← L2 ← L2.5 dataHub ← L3 하향만 허용한다 기준을 확인한다.
  - data는 lower owner의 metadata와 공개 callable만 소비하고 simulate, story, AI를 역참조하지 않는다.
  - '**story 가 쓸 때** — L3 조합기로서 5 L2 분석엔진 + L1.5 4 형제 (scan/frame/synth/reference) 의 calc 결과를 블록으로 변환하여 보고서에 배치. 자체 해석·계산 0 — 모든 숫자는 하위 엔진 ref. story 가 단독으로 다중 결합 책임을 짊어져 L2 끼리 직접 import 가 만드는 순환참조를 차단.'
  - '**AI 가 쓸 때** — AI 가 주체. 엔진 결과를 의심하고, 원본 (`c.show`) 으로 검증하고, override 로 재계산.'
  - 엔진은 양쪽 모두에게 최고의 재료를 제공한다. 숫자와 근거를 투명하게 반환하여 story 는 배치하고 AI 는 검증할 수 있게.
  - calc 함수는 **독립 모듈** — 다른 calc 호출 가능하지만 순환 없음.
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
  - dartlab 아키텍처 — 전체 청사진 규칙 확인
  - architecture 작업을 Skill OS에서 시작
source:
  type: absorbed_skills
  absorbedKey: architecture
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

- 1. 레이어: L0→L4 (L1.5와 L2.5 dataHub 포함 7단) 구조로 간다 기준을 확인한다.
- 2. 5 L2 분석엔진 — 두 소비자를 최고로 지원한다 기준을 확인한다.
- 소비자별 차이 기준을 확인한다.
- 3. 모듈 제공 패턴 — analysis 기준 (5 L2 엔진 동일) 기준을 확인한다.
- 4. import 방향: L0 ← L1 ← L1.5 ← L2 ← L2.5 dataHub ← L3 하향만 허용한다 기준을 확인한다.
- **story 가 쓸 때** — L3 조합기로서 5 L2 분석엔진 + L1.5 4 형제 (scan/frame/synth/reference) 의 calc 결과를 블록으로 변환하여 보고서에 배치. 자체 해석·계산 0 — 모든 숫자는 하위 엔진 ref. story 가 단독으로 다중 결합 책임을 짊어져 L2 끼리 직접 import 가 만드는 순환참조를 차단.
- **AI 가 쓸 때** — AI 가 주체. 엔진 결과를 의심하고, 원본 (`c.show`) 으로 검증하고, override 로 재계산.
- 엔진은 양쪽 모두에게 최고의 재료를 제공한다. 숫자와 근거를 투명하게 반환하여 story 는 배치하고 AI 는 검증할 수 있게.
- calc 함수는 **독립 모듈** — 다른 calc 호출 가능하지만 순환 없음.

## 7단 계층 SSOT (L0 → L4): P-CORE B 정리 결과 반영

| Layer | 구성 | 역할 |
|---|---|---|
| L0 | `core` | L0 primitive 만: logger·env·types·memory·polarsUtil·formatting·constants·protocols·naming·utils·cache·di·credentials·dualAccess·palette·**accounts**·**ratios** + DIP Protocol (disclosureFetcher·gatherProvider·financeDocAccessor·listingResolver). 상위 import 금지. **`accounts`** = 계정 정규화 단일 SSOT (DART 12단계 + EDGAR tag + 라벨 cascade + snakeId alias). **`ratios`** = DART/EDGAR가 같은 정규화 시계열에 적용하는 순수 재무비율 공식 SSOT. 두 provider가 공유해야 하는 데이터 기반 primitive만 L0에 둔다. |
| **L1 (ETL 스테이지 분할)** | `gather` · `providers` | **gather = Extract** (모든 외부 네트워크 fetch → raw: DART OpenAPI·EDGAR/SEC client·키풀·submissions/facts/docs/bulk/universe/FTS). **providers = Transform(raw→parquet build) + Load(parquet→DataFrame read)** — HTTP 클라이언트 import 0 ([tests/architecture/test_providers_no_network.py](https://github.com/eddmpython/dartlab/blob/master/tests/architecture/test_providers_no_network.py) 강제). core 만 import, **gather ↛ providers 상호 import 금지**. EDINET 은 별도 제3 규제기관(API 통신 불가). |
| **L1.5 (가공 4 형제)** | `scan` · `frame` · `synth` · `reference` | raw 생산 0, 책임 분리 가공기. core·L1 만 import. **4 형제끼리 cross import 금지** ([tests/architecture/test_l15_no_cross_import.py](https://github.com/eddmpython/dartlab/blob/master/tests/architecture/test_l15_no_cross_import.py) 강제). 책임: scan=횡단면 (한 metric × 다수 회사), frame=raw 결합 (panel/시계열 view — `disclosureDiff` 등 동일 회사 N-1 vs N 보고서 sentence-level diff 포함), synth=분석 후처리·매칭·시나리오, reference=정적 JSON 룩업+매핑 엔진 |
| **L2 분석엔진 (5)** | `analysis` · `credit` · `macro` · `quant` · `industry` | 단일 도메인 분석. core와 L1.5를 사용한다. L1.5가 제공하지 않는 기존 원자료는 providers에서 조회한다. 수집 구현은 직접 호출하지 않는다. **다른 L2 직접 import 금지** (도메인 격리 + 순환참조 방지) |
| **L2.5 데이터 플랫폼** | `dataHub` | L1, L1.5, L2 owner의 metadata와 공개 callable을 자동 발견해 catalog, bounded query, typed projection, PIT gate, lineage를 제공. source와 계산을 복제하지 않는다. `simulate`, `story`, `ai` 역참조 금지 |
| **L3 조합기와 시뮬레이터** | `story` · `simulate` | story는 하위 결과를 보고서로 조합한다. simulate는 `dataHub` snapshot을 소비해 조건부 경로를 계산한다. 둘 다 dataHub보다 위에 있고 dataHub가 이들을 import하지 않는다 |
| L4 소비자 | `ai` · `mcp` | dartlab 라이브러리 직접 호출 — AI 자율 추론 + tool 사용 (ai) · 외부 LLM 진입 (mcp). 엔진 결과를 의심·검증·재계산 |
| 표현/전송 헬퍼 (sink) | `viz` · `cli` · `server` · `channel` · `pipeline` | 비즈니스 로직 0 — 모든 계층 결과를 다른 매체로 표현/조합. viz=차트·excel·html 렌더, cli=CLI wrapper, server=HTTP host, channel=외부 공유, **pipeline=수집 오케스트레이션**(gather fetch + providers build + HF upload 합법 조합 — 흩어진 sync 스크립트의 in-library SSOT, `dartlab sync`·`python -m dartlab.pipeline`). import 룰은 L4 와 동일(모든 하위 OK)이지만 책임 분리. sink 자격은 Guard Index `LAYER_OF`의 L4 선언과 `PRIMARY_PACKAGES` 등록(`test_pipeline_sink`)으로 강제 |

import 정책 (P-CORE B 정리 결과):

1. **상하 단방향 절대 강제**: `L0 ← L1 ← L1.5 ← L2 ← L2.5 dataHub ← L3 ← L4` (CI lint와 DataHub purity audit로 강제).
2. **L1 cross import 금지 (ETL 단방향)**: gather ↛ providers AND providers ↛ gather ([tests/architecture/test_l1_no_cross_import.py](https://github.com/eddmpython/dartlab/blob/master/tests/architecture/test_l1_no_cross_import.py)). 두 L1 의 통신 채널은 셋뿐 — **(a) 디스크 raw artifact, (b) core DIP Protocol seam** (`core.dartClient`/`dartBuild`/`edgarClient`/`edgarBuild` — gather/providers 가 import 시점에 register, 소비자는 core 경유로 위임 호출), **(c) sink-layer orchestration** (`pipeline`·`cli`·`.github/scripts/sync/*` — gather fetch + providers build + HF upload 조합). 정본은 in-library **`dartlab.pipeline`**(L4 sink, `runStage`/`runPipeline`) — 로컬 `dartlab sync` 와 CI `python -m dartlab.pipeline` 가 동일 SSOT 호출. 옛 `.github/scripts/sync/*` 는 점진적으로 그 stage 로 흡수 — **edgar/allFilings/dartZip/edgarPanel·macro 는 in-library 흡수 완료(스크립트 = thin shim·로직 중복 0), 잔여 dart/news 는 전환기 stage 가 동형 호출(`runScript`)**. providers build 가 gather fetch 를 트리거해야 하면 core seam 으로 위임(예: `convertQuarterlyToParquets` zip 부재 시 `core.edgarClient.downloadQuarterlyDataset`). 정공이지 우회 아님.
3. **L1.5 4 형제 cross import 금지**: scan ↛ frame ↛ synth ↛ reference ([tests/architecture/test_l15_no_cross_import.py](https://github.com/eddmpython/dartlab/blob/master/tests/architecture/test_l15_no_cross_import.py)). core 잡동사니화 재발 방지.
4. **L1.5 진입 룰**: 새 모듈 추가 시 ≥ 2 분석엔진이 같은 형태로 사용해야 함 ([tests/architecture/test_l15_entry_rule.py](https://github.com/eddmpython/dartlab/blob/master/tests/architecture/test_l15_entry_rule.py)). 1 개만 쓰면 그 분석엔진 owner.
5. **core L0 only**: core/ 가 상위 계층 import 금지 ([tests/architecture/test_core_l0_only.py](https://github.com/eddmpython/dartlab/blob/master/tests/architecture/test_core_l0_only.py)). 지연 호출도 동일하게 검사한다. 구체 구현은 `composition.configureBuiltins`에서 등록한다.
6. **양방향 cycle 절대금지**: `tests/audit/cycleScan.py` CI 강제 (양방향 2-cycle + 3+ 모듈 cycle 검출).
7. story가 여러 L2 엔진의 결과를 조합한다. L2 엔진 간에는 단방향 참조도 금지한다.
8. **별도빌드 금지**: 모든 외부 데이터 수집과 빌드는 owner SSOT를 경유한다. 수집은 `gather`, provider transform/load는 `providers`, 횡단 prebuild는 `scan`, orchestration은 `pipeline`이 소유한다. `dataHub`는 이 로직을 재구현하지 않고 catalog와 query로 연합한다. `.github/scripts/{sync,meta}/*`도 owner 공개 함수에 위임한다.

### 실행 시 구현 연결

[구현 연결도](https://github.com/eddmpython/dartlab/blob/master/infra/architecture/components.c4)의 `implementationBindings`에서 계약과 실행 방향을 확인한다. `composition.configureBuiltins`는 내장 구현의 초기화 함수를 등록한다. `core.pluginDiscovery.bootstrap`은 해당 기능을 처음 사용할 때 실행하고, 실패하면 다음 요청에서 재시도한다.

| 요청 | 계약 | 구현 책임 |
|---|---|---|
| 회사 생성과 종목 검색 | `core.companyAccess` | 공개 팩토리와 상장 목록에서 시장을 판별한다. |
| 회사의 분석 메서드 | `core.companyServices` | DART와 EDGAR는 공개 메서드를 유지한다. `composition`에서 분석 서비스를 조합한다. |
| 횡단면과 서술 자료 | `core.scanAccess`, `core.narrativeAccess` | 조회와 계산은 각 자료 공급자가 수행한다. |
| 차트와 보고서 | `story.charts` | 보고서는 지표와 순서를 결정하고 차트 생성과 출력은 `viz`가 담당한다. |
| 공개 기능과 등록 자료 | `reference.capability.sources`, `dataHub.engineAccess` | 공개 기능의 목록과 자료 공급자의 선언을 조회하고, 실행과 재개에 같은 엔진을 사용한다. |
| 레시피 평가 | `skills.recipeAccess` | 승인된 평가 함수만 주입한다. AI와 Company 구현은 서로 직접 참조하지 않는다. |

공급자의 이전 공개 이름은 `registerExports`에서 구현을 연결한다. 외부 플러그인은 등록된 진입점을 확인하고 `validateExternalModule`로 내부 경로와 상대 경로를 거부한다. 내부 동적 호출은 `validateOwnedModule`의 허용 범위를 import 인자에서 확인한다. 전체 `dartlab` 범위는 공개 진입 계층에서만 사용할 수 있다. 호출부가 패키지를 선언해도 계층과 격리 규칙은 그대로 적용된다.

### DartLab DataHub 경계

- 각 L1, L1.5, L2 owner는 자기 package의 `dataProduct.py`에 plain metadata mapping만 선언한다. lower owner가 `dartlab.dataHub`를 import하면 계층 역전이다.
- `dataHub`는 중앙 엔진 이름 목록을 소유하지 않는다. owner provider를 발견해 registry와 callable asset을 derived catalog로 만든다.
- `catalog.targets.assetModule`은 설치된 소유자의 모듈·속성 쌍과 버전 근거(`sourceModules`)를 구분한다. 독립 실행 모듈은 전체 모듈 이름과 등록 소유자가 일치하는 외부 모듈에 한한다.
- public axis는 `catalog`, `query` 둘뿐이다. factor, records, graph, narrative, resource는 query projection이다.
- `dataHub`는 source owner나 계산 owner가 아니다. 직접 parquet reader, Company loop, simulate, story, AI import를 금지한다.
- `simulate`는 `dataHub`를 소비할 수 있고 data snapshot, contract hash, lineage, receipt를 결과에 보존한다. 반대 방향은 금지한다.
- private, nested, bulk resource 정책과 전체 query row, byte, time, asset, subject 예산은 dataHub 실행 경계에서 fail-closed로 적용한다.

### L0~L1.5 완료 게이트 (2026-05-13)

L0~L1.5 는 "정리했다" 가 아니라 다음 gate 가 모두 통과해야 완료다.

- `tests/architecture/*` 는 repo root 의 실제 `src/dartlab` 를 검사한다. 빈 경로 통과 금지.
- `tests/architecture/test_core_l0_only.py` — core 의 상위 계층 import 0.
- `tests/architecture/test_l1_no_cross_import.py` — gather/providers module-level cross import 0.
- `tests/architecture/test_l15_no_cross_import.py` — scan/frame/synth/reference sibling import 0.
- `tests/architecture/test_import_direction.py::test_l0_l15_import_direction_strict` — L0~L1.5 가 상위 계층을 직접 import 하지 않는다.
- `tests/audit/cycleScan.py --strict-toplevel` — top-level package cycle 0.
- provider strict scope 는 `dart,edgar` 이다. `edinet` 은 API 통신 불가 상태라 복구 전까지 deferred provider 로 제외한다.

### Guard Index architecture 수집 항목

Guard Index 는 기존 architecture pytest, import-linter, audit scripts 를 같은 graph 로 묶는 공식 실행 표면이다. 현재 v1 은 stdlib AST index 와 기존 audit wrapper 로 구성하며, 최소한 다음 항목을 전수 수집한다.

- module path, layer, owner
- import graph
- L1 cross import
- L1.5 sibling import
- core upper import
- public re-export surface
- provider folder mirror
- tests mirror
- stable API manifest

`tests/architecture/*`, `pyproject [tool.importlinter]`, `tests/audit/*Gate.py` 는 같은 architecture graph 를 바라보는 방향으로 유지한다. L0~L1.5 완료 확인은 다음 명령을 기본 entry 로 쓴다.

```bash
python -X utf8 tests/audit/dartlabGuard.py strict --scope l0-l15 --providers dart,edgar
```

### 5 L2 분석엔진 도메인 격리

| Engine | 담당 질문 | 범위 |
|---|---|---|
| `analysis` | 이 회사는 무엇으로 돈을 벌고, 어떻게 남기고, 지금 가격이 어느 정도인가 | 단일 기업 재무제표 22 축 |
| `credit` | 이 회사가 부도 날 가능성·재무 건전성은 | 단일 기업 dCR 등급 + 7 축 |
| `macro` | 시장·경제 환경은 어느 국면이고 다음 시나리오는 | 시장 레벨 6 막 인과 |
| `quant` | 가격·팩터·전략의 정량 신호와 백테스트는 | 가격·수급·공시 텍스트·포트폴리오 |
| `industry` | 이 종목이 밸류체인 어느 공정·peer 그룹에 속하는가 | 산업 분류 + 공정 매핑 + lifecycle |

### L2 엔진 간 의존성 경계

5개 엔진은 다른 L2 엔진과 수집 구현인 `gather`를 정적·동적으로 불러오지 않는다. 시세와 종목 정보는 등록된 자료 접근 계약으로 요청한다. 여러 엔진의 결과가 필요한 경우 상위 호출자가 결과를 전달하거나 story가 조합한다. 두 엔진 이상이 사용하는 순수 계산은 L1.5 synth에서 정의한다.

| 공통 계산 | 구현 모듈 | 공개 경로를 유지하는 엔진 |
|---|---|---|
| 한국어 재무상태표 차입금 합산 | `synth.borrowings` | analysis, credit |
| 멀티플 백분위와 결과 타입 | `synth.multipleBand` | analysis, macro |
| 금융위기 판정, 신용 사이클, 초과 채권 프리미엄 | `synth.distress.detectors`, `creditCycleDetect`, `excessBondPremium` | credit, macro |

회사 생성과 상장 목록 조회는 `core.companyAccess` 계약으로 요청하고, 기준일 이전 종가는 `synth.marketDataAccess.fetchOhlcv`에서 조회한다. 하위 계층은 공개 진입 모듈을 직접 불러오지 않는다.

동적 호출은 모듈과 함수의 등록 쌍을 먼저 검사하고 `validateOwnedModule`로 소유 패키지를 확인한다. 등록표에 없는 대상을 import하지 않는다.

| 호출 위치 | 등록표 | 허용하는 패키지 |
|---|---|---|
| 재무 분석 축 | `analysis.financial._registry._AXIS_REGISTRY` | `dartlab.analysis` |
| 재무 종합평가 | `analysis.financial.representative._COMPONENTS` | `dartlab.analysis.financial` |
| 가치평가 호환 경로 | `analysis.valuation.analyst._LAZY_MAP` | `dartlab.analysis` |
| 거시 분석 축과 속성 호출 | `macro._AXIS_REGISTRY` | `dartlab.macro` |
| 정량 분석 축 | `quant._registry._AXIS_REGISTRY` | `dartlab.quant` |
| 산업별 비교용 횡단면 표 | `industry.calcs.sectorTables._SOURCES` | `dartlab.scan` |

`tests/architecture/test_l2_no_cross_import.py`는 L2 상호 참조와 예외 등록을 차단한다. `tests/architecture/test_l2_dispatch.py`는 등록된 대상의 소유권, 미등록 호출 차단, 기존 경로의 계산 결과를 확인한다.

### 명명 alias 금지 (operation.philosophy §5)

- "6 분석 엔진" 표현 금지 — 5 L2 분석엔진 + L3 조합기 (story) 분리 명시.
- "매퍼 엔진" 단독 표현 금지 (industry) — `L2 분석엔진 (산업 매퍼)` 형식.
- scan 을 "L2" 라고 부르지 않는다 — `L1.5` (전체 횡단).
- story 를 "분석 엔진" 또는 "L2" 와 평탄화하지 않는다 — `L3 조합기` 명시.

## Provider Protocol 동일 surface (3-provider mirror)

P-트랙 박음: dart/edgar/edinet 3 provider 는 동일 Protocol contract 만족. 새 regulator (SGX, FSA 등) = Protocol 구현체 drop-in.

### Protocol 4 + CompanyProtocol 확장

| Protocol | 책임 | 핵심 메서드 |
|---|---|---|
| `DocsProvider` | 공시 본문 + 섹션 메타 | `fetchFiling(stockCode, *, period)`, `listSections(...)`, `iterSections(...)` |
| `FinanceProvider` | XBRL / 재무제표 정규화 | `fetchStatements(stockCode, *, period, kind="annual", limit=100)`, `listAccounts(...)`, `iterAccounts(...)` |
| `FilingsProvider` | 공시 검색·메타 | `search(query, *, market=None, limit=20)`, `iterSearch(...)` |
| `MemorySafeProvider` | 메모리-safe surface (공통) | `cleanupCache() -> int`, `memorySnapshot() -> dict` |
| `CompanyProtocol` 확장 | lifecycle | `__enter__()`, `__exit__()` 추가 |

### 폴더 mirror 골격 (dart 기준, edgar/edinet 동일 정렬)

```
providers/{dart,edgar,edinet}/
├── __init__.py        # __all__ + Company facade re-export
├── company.py         # Company 진입점 (CompanyProtocol 구현)
├── accessor/          # docsAccessor · financeAccessor · profileAccessor · reportAccessor
├── builder/           # filingsCatalog · financeStatementBuilder · scanAggregator · dataDispatcher
├── parse/             # viewerPageExtractor · tableHorizontalizer · diffEvaluator
├── ops/               # calendar · insiderTrades
├── docs/              # 공시 본문 파싱 (DocsProvider 구현)
├── finance/           # XBRL 정규화 (FinanceProvider 구현)
├── openapi/           # raw HTTP client
├── report/            # 정형 report (옵션)
├── filings/           # 공시 검색·메타 (FilingsProvider 구현)
└── search/            # 도메인 검색 (옵션)
```

누락 폴더는 placeholder `__init__.py` 만 (Protocol satisfaction 위해). edinet 처럼 일부 폴더 미보유 가능 — 단, 노출 surface 는 Protocol contract 만족 (stub + NotImplementedError 명시).

### 메모리-safe surface

cross-company query 는 raw parquet lazy scan 금지. 모든 provider 가 `data/{provider}/scan/docsIndex.parquet` 슬림 인덱스 빌드 + `Scan.docsSections(market=..., limit=...)` 단일 API 노출. Company facade 는 context manager — `with Company(c) as c:` 종료 시 BoundedCache evict 자동.

상세는 `operation.code` "11 룰" 섹션 참조.

### providers 레이어 god 격차 분해 트랙 (debt-honesty P3-1 — 위임·점진)

- **측정**: providers 76.7K줄(raw)/61.9K(유효) = frame 대비 **~82배** (dart 하위만 49.9K). 목표 = 레이어간 ≤10배.
- **근인**: providers 가 panel/finance/search 데이터 owner 라 로직이 집중. 14 sub-namespace 로 자연 분기.
- **분해 순서**(재구현 아닌 *위치 이동* — HF 경로·consume seam 불변 전제): ① search(~7K) → frame/synth 또는 빌드레이어 ② panel pivot → frame ③ finance pivot → synth. Company facade frozen surface(`checkProviderCompanyFrozenSurface`)·CompanyProtocol 보존이 불변 가드.
- **추적**: `tests/audit/moduleSizeAudit.py --max-ratio N` 으로 격차 측정 (현재 미배선 advisory — strict 배선은 legit provider 증가까지 차단해 노이즈라 점진 도입). 실행은 frontend-refactor-loop·company-analysis-report 백로그 위임. 본 PRD 는 *순서·측정* 박제만.

Skill 은 운영자·사용자·사용자가 명시적으로 위임한 AI 가 관리하고 개발한다. 산출물 6 종은 spec 변경 의도에 맞춰 같은 변경 단위에서 명시적으로 갱신한다.

| 산출물 | 대상 | 결 |
|---|---|---|
| `src/dartlab/skills/catalog.json` | 전체 검색 카탈로그 (landing·wheel 정본) | frontmatter + body preview 1500 자 |
| `src/dartlab/skills/agent.json` | `catalog.json` byte-동일 legacy alias (실 리더 0) | dedup 운영자 결정 대기 |
| `src/dartlab/skills/mcp.json` | 외부 LLM (MCP first hop) | < 300 토큰 + nextSkills max 5 |
| `src/dartlab/skills/web.json` | 사람 (랜딩) | humanIntro + visualRefs + bodyHuman directive 분리 |
| `src/dartlab/skills/pyodide.json` | 브라우저 Pyodide | 경량 lookup |
| `src/dartlab/skills/graph.json` | 그래프 시각화 (`/skills/graph`) | nodes 257 + edges 1337 + cycles + orphans + unreachable |

`graph.json` 은 `dartlab.skills.graph.buildSkillGraph(specs)` 직렬화 형태와 정합해야 한다. 진단 결과 (cycle/orphan/unreachable) 는 `dartlab.skills.graphLint` 가 `listSkills` 1 회 warn-only 로 노출 (env `DARTLAB_SKILL_GRAPH_LINT=0` 으로 silence). phase 1 (warn) → phase 2 (신규/수정 차단, env `DARTLAB_SKILL_GRAPH_LINT_STRICT=1`) → phase 3 (전수 차단).

본문 directive 마커 (3 주체 분기):

```markdown
:::for-llm
외부 LLM 용 짧은 도입. < 200 토큰.
:::end

:::for-agent
내부 AI 엔진 용 절차·예시.
:::end

:::for-human
사람 용 상세 설명·맥락·시각자료.
:::end
```

마커 없는 본문은 3 주체 모두에게 동일하게 노출한다. 상세 필드와 동기화 절차는 `operation.code`와 `src/dartlab/skills/SCHEMA.md`를 따른다.

## 공시에서 평가 결과까지의 재현성

- 국내 비금융사 DCF는 보고서, 등록 도구와 MCP에서 `analysis.financial.valuation.calcDcf`와 `calcSensitivity`를 사용한다.
  공시 재무의 `asOf`는 접수일 상한이다. 과거 시세와 주식 수까지 고정되지 않은 과거 가치평가는 보류한다.
- 분기 누적액의 차감에는 두 피연산자의 접수번호, 기간, 계정, 통화, 연결 구분과 원금액을 보존한다.
  `basis.flowEvidence`에서 영업현금흐름과 유형자산 취득액을 분기별로 확인한다. 같은 분기 범위를 확인할 수 없으면 이전 결산으로 혼합 보완하지 않는다.
- 분기 피벗의 금액과 근거는 같은 원문 행에서 선택한다. 동일 누적 계정에서 금액이 충돌하면 행 순서로 판정하지 않는다.
  손익 누적·연간 집계는 해당 기간의 공시 누적액을 우선한다. 분기 합계는 연속된 기간과 연결 구분·통화가 일치할 때만 허용한다.
  내부 시계열의 `quarterSources`와 `aggregateEvidence`에서 선택한 금액, 접수번호, 산출 방식과 보류 사유를 확인한다.
- 추정재무제표의 기업 잉여현금흐름은 연도별로 영업이익에서 출발한다. 금액 0은 보존한다. 연도 누락·중복은 계산을 보류한다.
  영업현금흐름에서 설비투자를 차감한 대용값은 추정재무제표의 FCFF와 구분한다.
  지배주주 몫이나 유통 보통주 수가 불명확하면 확인 가능한 총액과 주당 가치의 상태를 분리한다.
- 같은 공시에서 유동·비유동 차입금과 현금을 구별할 수 있으면 할인율의 총차입금과 순차입금 조정에 같은 계정 집합을 사용한다.
  `basis.waccEvidence`의 시가총액, 베타 출처, 자본 가중치와 시세 시점을 함께 확인한다.
  시가총액이 없는 장부자본 기준 계산은 시가총액 기준 계산과 같은 가정으로 비교하지 않는다.
- 개별 DCF 주당 가치와 dFV 종합 판정은 구분한다. 민감도 표는 할인율과 영구성장률을 퍼센트 단위로 전달한다.
  행과 열의 좌표를 보존하며 제외한 셀은 사유를 제공한다. 화면은 계산 결과를 표시할 때만 반올림한다.
- 산업지도 회사 카드와 비교표는 공급사 수, 관측 금액의 집중도, 산업별 건수를 분리한다. 거래금액 자료 부족은 순위에서 제외한다.
  지표와 전년 대비 증감의 판정 방향은 `metricComparison.ts`에서 관리한다. 평균이 0에 가까우면 변동계수 분류를 보류한다.
  비교 주소는 `companyScreens.ts`에서 회사 목록과 공시 기간을 함께 구성한다.

## 설계와 코드의 대조

`infra/architecture/*.c4`에서 구성 단위의 담당은 Guard 최상위 패키지 이름(`packages`) 또는 저장소 기준 디렉터리(`roots`)로 선언한다.
모든 검사 대상 소스는 한 구성 단위에 속한다. Python 계층은 Guard Index, 화면 패키지 간 의존은 각 패키지의 선언을 따른다.
구성 단위 내부의 계산·조회 함수는 `code`로 파일 담당을 한 번 지정한다. 이 필드의 폴더는 탐색 시작점이다.
같은 파일의 다른 함수는 `implementedBy`로 직접 연결한다. `targetOwner`는 호출 대상이고 실제 호출의 증거는 실행 시험이다.
기준 모델의 현재 전달(`data`)은 출발·도착 구성 단위와 방향별로 대조한다. 명칭과 자동 식별자는 비교에서 제외한다. 모델의 전달 방향과 코드의 참조 허용 방향은 구분한다.
국내 현금흐름은 재무제표·연결 범위·연도·보고 기간별로 시트 판본 전체를 선택한다. 최종 접수일 동률이나 복수 판본의 순서 미확정 시 보류한다. 정정본에서 삭제한 계정은 이전 판본으로 보완하지 않는다.
분기 금액은 같은 연도·계정·범위·통화에서 직전 누적액을 차감한다. 실제 0은 유지하고, 비교 근거가 없으면 해당 차분만 보류한다. 원화 표에는 명시된 외화 금액을 표시하지 않는다.
웹의 상세표와 차트는 `statements.ts`에서 이 규칙을 공유한다. 원문에 기재된 연간 금액과 비교 가능한 분기의 합계는 산출 근거를 구분한다.
동적 조회는 호출 범위의 재할당과 매개변수를 고려해 대상을 검증한다.
실행 중 모듈 로드를 중계하는 함수는 등록·정책 호출을 확인하고 보고서의 `runtimeHooks`에서 담당과 적용 시점을 검토한다. 검사 방법은 [테스트 운영](/skills/operation.testing)을 따른다.

## 계약 소유자

수량과 열거값은 코드 또는 생성 계약이 정본이다. 이 표는 소유 위치만 설명하며 수기 복제본을 만들지 않는다.

| 계약 | 코드 정본 | 설명 정본 | 실행 가드 |
|---|---|---|---|
| 공개 Python 엔진 | `src/dartlab/__init__.py` | `operation.apiContract` | `tests/audit/notebookContract.py` |
| 데이터 작업대 | `src/dartlab/dataHub/`, `ui/packages/runtime/src/data/` | `operation.architecture`, `operation.ui` | architecture·UI data wiring audit |
| 다운로드 카탈로그 | `src/dartlab/core/dataConfig.py` | `operation.dataDownloadCenter` | `tests/core/test_download_catalog.py` |
| 시뮬레이션 | `src/dartlab/simulate/`, `src/dartlab/macro/simulate/` | `engines.simulate` | simulate focused tests·architecture audit |
| 리포트 | `src/dartlab/story/` | `engines.story` | story·report model tests |
| 검색 | `src/dartlab/providers/dart/search/` (진입 `dartlab.search`) | `engines.search` | search contract tests |
| 알림 파이프라인 | `.github/`, `src/dartlab/scan/`, push hub | `operation.notifyPipeline` | workflow·watcher tests |
| Agent Runtime | `src/dartlab/ai/runtime/` | `operation.aiEngine` | AI runtime·gateway·schema drift tests |
| 제품 outcome | `src/dartlab/productOutcome.py`, `ai/runtime/evidenceStore.py` | `operation.productDirection` | outcome API·evidence verification tests |

- 서버용 비동기 API 는 import 시 무거운 엔진을 적재하지 않는다.
