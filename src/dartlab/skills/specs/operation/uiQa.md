---
id: operation.uiQa
title: UI 검수 운영 (UI QA)
kind: curated
scope: builtin
status: observed
category: operation
purpose: 로컬 개발 GUI 를 의미 단위로 읽고 제한된 동작만 수행하는 검수 표면과 실행기 (uiAudit.mjs) 의 운영 계약이다. 운영 서버나 외부 노출 모드에서는 사용할 수 없다.
whenToUse:
  - 로컬 GUI 화면을 viewport 별로 검수할 때
  - UI QA API (/api/ui-qa/*) 를 변경할 때
  - 검수 실행기 uiAudit.mjs 를 실행하거나 수정할 때
  - 채팅 턴의 시간축 촬영 (live audit) 이 필요할 때
inputs:
  - 검수 대상 화면과 시나리오
  - viewport (desktop 1440x900, tablet 768x1024, mobile 390x844)
outputs:
  - viewport 별 audit receipt 와 스크린숏
  - error 심각도 finding (있으면 종료코드 1)
capabilityRefs: []
toolRefs: []
knowledgeRefs:
  - operation.ui
  - operation.dashboardDesign
  - operation.aiEngine
requiredEvidence:
  - audit receipt
  - 스크린숏
expectedOutputs:
  - 시나리오·viewport 별 시각 판정과 실제 사진
  - 제어면 왕복이 함께 증명된 조작 결과
runtimeCompatibility:
  server:
    status: supported
  localPython:
    status: supported
  mcp:
    status: unsupported
  webAi:
    status: unsupported
  pyodide:
    status: unsupported
    notes: 브라우저 자동화가 필요한 로컬 전용 운영 절차다.
procedure:
  - loopback 개발 모드로 서버를 연다 (uv run python -X utf8 -m dartlab ai --dev --no-browser).
  - /api/ui-qa/config 와 /api/ui-qa/audit-plan 으로 계약을 확인한다.
  - uiAudit.mjs 실행기로 시나리오·viewport 를 실행하고 receipt 와 스크린숏을 남긴다.
  - error 심각도 finding 이 있으면 종료코드 1 로 실패 처리한다.
  - 테스트 후 서버, Vite, 브라우저 자동화 프로세스를 모두 종료한다.
examples:
  - node ui/apps/local/qa/uiAudit.mjs --base http://127.0.0.1:5174 --out /tmp/dartlab-ui-audit
  - node ui/apps/local/qa/uiAudit.mjs --base http://127.0.0.1:5174 --out /tmp/dartlab-turn --live "삼성전자 005930 최근 3년 매출 추이" --liveMs 300000 --frameMs 20000
failureModes:
  - data-qa 존재 여부만으로 통과 판정 (스피너만 도는 빈 화면도 정상으로 보고됨)
  - data-qa 개수를 화면 충실도의 대리지표로 사용 (계기판 전체를 하나로 감싼 터미널을 비었다고 오판)
  - 경로만 보고 세션 선택 (TTL 로 남은 죽은 세션에 명령을 보내 영원히 대기)
  - 촬영 중 다른 작업의 소스 편집으로 dev 서버가 리로드되어 스트리밍이 끊긴 것을 제품 결함으로 오판
forbidden:
  - 운영 서버나 외부 노출 모드에서 UI QA 를 켜지 않는다.
  - 비밀번호 입력을 수집하지 않는다.
  - audit receipt 와 스크린숏 없이 시각 완료 판정을 내리지 않는다.
linkedSkills:
  - operation.ui
sourceRefs:
  - dartlab://skills/operation.uiQa
source:
  type: manual_skill
  format: markdown
lastUpdated: '2026-08-07'
testUniverse:
  market: KR
  stockCodes:
    - "005930"
---

## 무엇을 하나

UI QA 는 로컬 개발 GUI 를 의미 단위로 읽고 제한된 동작만 수행하는 검수 표면이다. 코드 SSOT 는 `src/dartlab/server/api/uiQa.py` (API) 와 `ui/apps/local/qa/uiAudit.mjs` (실행기) 다. `operation.dashboardDesign` 의 Playwright loop 는 `ui/web`(:5400) React 표면 대상이라 별개 표면이다.

## 시작

loopback 개발 모드에서는 UI QA 가 자동으로 켜진다.

```powershell
uv run python -X utf8 -m dartlab ai --dev --no-browser
```

API 는 `http://127.0.0.1:8400`, Svelte 개발 화면은 `http://127.0.0.1:5174` 에서 열린다. `--host` 가 loopback 이 아니면 `DARTLAB_UI_QA` 를 자동으로 제거하고 모든 조작 엔드포인트가 403 을 반환한다.

## 계약 확인

```powershell
Invoke-RestMethod http://127.0.0.1:8400/api/ui-qa/config
Invoke-RestMethod http://127.0.0.1:8400/api/ui-qa/audit-plan
```

`config.enabled=true` 와 `schemaVersion=dartlab.ui-qa.v1` 을 확인한다. audit plan 은 desktop 1440x900, tablet 768x1024, mobile 390x844 viewport 와 4 시나리오를 제공한다: `chat-core` (투자분석 환영 화면과 composer), `runtime-center` (런타임 준비 dialog), `runtime-settings` (설치 상태와 준비 action), `terminal-shell` (종목 터미널 로딩과 본문).

## 검수 실행기

브라우저가 붙어야만 도는 구조라 사람이 화면을 열어 두지 않으면 제어면을 쓸 수 없었다. 실행기가 그 자리를 대신한다.

```powershell
npm install --no-save playwright@1.62.1   # 최초 1 회
node ui/apps/local/qa/uiAudit.mjs --base http://127.0.0.1:5174 --out /tmp/dartlab-ui-audit
```

실행기는 서버가 발행한 검수 계획을 화면 크기별로 실행하고 실제 사진을 남긴다. 조작은 전부 제어면을 왕복하므로 같은 실행이 제어면 자체가 도는지도 함께 증명한다. 설치된 실물 Chrome 을 기본으로 쓰므로 별도 내려받기가 없고 사용자가 보는 렌더링과 같다. `--channel bundled` 로 번들 브라우저를 쓸 수 있고, `--scenario` 와 `--viewport` 로 범위를 좁힌다. error 심각도 finding 이 있으면 종료코드 1 이다.

한 턴이 흘러가는 모습은 정지 화면 한 장으로 판정할 수 없다. 사고와 도구 호출과 본문이 어떤 순서로 나타나고 완료 순간 무엇이 흔들리는지는 시간축을 봐야 안다.

```powershell
node ui/apps/local/qa/uiAudit.mjs --base http://127.0.0.1:5174 --out /tmp/dartlab-turn `
  --live "삼성전자 005930 최근 3년 매출 추이" --liveMs 300000 --frameMs 20000
```

질문을 넣고 전송한 뒤 지정한 간격으로 화면을 연속 촬영한다. 스트리밍이 끝나면 마지막 한 장을 더 찍고 멈춘다.

## 판정이 놓치기 쉬운 것

- `data-qa` 존재만으로 통과시키면 스피너 하나만 도는 빈 화면도 정상으로 보고된다. 반대로 `data-qa` 개수를 화면 충실도의 대리지표로 쓰면 계기판 전체를 하나로 감싼 터미널을 비었다고 오판한다. 실행기는 앱이 선언한 로딩 표시가 사라질 때까지 기다린 뒤, 브라우저에서 실제로 그려진 글자 수와 박스 수를 직접 재서 판정한다.
- 같은 경로를 다시 열면 이전 세션이 TTL 동안 남아 있다. 경로만 보고 세션을 고르면 이미 죽은 세션에 명령을 보내 영원히 기다린다. 이동 전 식별자 집합에 없던 새 세션만 받아들여야 한다.
- 다른 작업이 소스를 편집하면 개발 서버가 화면을 다시 불러 스트리밍이 끊긴다. 촬영 중 턴 실패를 제품 결함으로 읽기 전에 그 사이 편집이 있었는지 먼저 본다.

## 검수 클라이언트 흐름

1. UUID 로 `POST /api/ui-qa/sessions/register` 를 호출한다.
2. `[data-qa]` 요소의 역할, label, 안전한 텍스트, viewport 위치와 진단을 `POST /sessions/{sessionId}/snapshot` 으로 보낸다.
3. 검수자는 `POST /sessions/{sessionId}/commands` 로 명령을 넣는다.
4. 브라우저 브리지는 `/commands/next` 를 polling 하고 결과를 `/commands/{commandId}/result` 에 기록한다.
5. viewport 별 시각 판정과 스크린숏 촬영 여부를 `POST /sessions/{sessionId}/visual-audits` 에 기록한다.
6. 검수가 끝나면 `DELETE /sessions/{sessionId}` 로 세션을 닫는다.

허용 동작은 `click`, `fill`, `key`, `navigate`, `scroll`, `snapshot` 뿐이다. 조작 대상은 등록된 `data-qa` 식별자여야 하고, navigation 은 query 와 fragment 가 없는 same-origin 절대 경로만 허용한다. 비밀번호 입력은 수집하지 않으며 입력값은 브리지의 안전값 정책을 통과한 경우에만 snapshot 에 포함한다.

## 합격 기준

- 중복 `data-qa` 식별자가 없음
- 수평 overflow 와 주요 요소의 viewport 이탈이 없음
- console error 가 없음
- 주요 조작 대상이 현재 viewport 에 보임
- 실패한 visual audit 에는 하나 이상의 finding 이 있음
- 테스트 후 서버, Vite, 브라우저 자동화 프로세스를 모두 종료함

## 디자인 검수

위 합격 기준은 화면이 깨지지 않았는지만 본다. 화면 개편은 색 검사(`tests/audit/checkColorSsot.mjs`)나 고정색 개수 감소로 완료를 판정하지 않는다. 바뀐 화면마다 넓은 화면(1440)과 휴대폰(390)을 자료가 채워진 상태로 촬영해 아래를 눈으로 확인한다. 기준 값은 `ui/packages/design/src/styles/tokens.css` 머리의 디자인 기준이 정본이다.

- 색: 종이 화면에서 강조는 보라 하나, 증감은 빨강(오름)·파랑(내림), 주의는 주황, 위험은 빨강이다. 초록, 하늘색, 분홍, 무지개 분류 색, 어두운 화면용 번짐 배경이 남아 있지 않다. 범례 색과 그림 색이 같다.
- 글자: 숫자와 라벨은 본문 글꼴(숫자 폭 맞춤)이고 고정폭 글꼴은 코드·SQL 입력에만 쓴다. 제목·본문·보조 글의 크기 단계가 화면마다 같다.
- 배치: 칩·버튼 줄은 한 줄로 두고 넘치면 옆으로 넘긴다(칩 1개만 다음 줄로 넘어가지 않는다). 카드 제목과 설명이 잘리거나 한 글자씩 줄바꿈되지 않는다. 같은 글·카드가 한 화면에 두 번 나오지 않는다.
- 일관성: 같은 역할의 칩·버튼·카드는 화면이 달라도 모양(높이, 둥글기, 테두리, 선택 상태)이 같다. 선택 상태는 2단계(켬·끔)로 읽힌다.

코드 계약 검증은 다음 focused test 와 UI 검사로 수행한다.

```powershell
uv run python -X utf8 -m pytest tests/server/test_uiQaApi.py -q
npm --prefix ui/apps/local run check
npm --prefix ui/apps/local run build
```

공유 컴포넌트는 공개 앱과 로컬 앱의 해석 환경이 다르므로 저장소 루트에서 `npm --workspace landing run check`와 `npm --workspace @dartlab/ui-local run check`를 모두 실행한다. 두 검사 모두 오류와 경고가 없어야 통과한다. 실제 화면은 검수 결과와 스크린숏을 함께 확인한다.

## 다음 단계

- [UI 표현·데이터층 계약](/skills/operation.ui)
- [대시보드 시각 검수 loop](/skills/operation.dashboardDesign)
- [AI Engine 운영](/skills/operation.aiEngine)
