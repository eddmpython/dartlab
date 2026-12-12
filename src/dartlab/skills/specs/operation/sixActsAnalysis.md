---
id: operation.sixActsAnalysis
title: 6막 기업분석 절차
category: operation
purpose: 실제 기업분석 영상 20편(국내 15편, 해외 5편)이 공통으로 사용한 순서대로 c.story() 보고서를 읽는 기업분석 절차. 질문 하나와 회사의 위치(생애주기 단계, 사이클 위치)를 먼저 정하고, 6막(사업, 수익성, 현금, 안정성, 자본배분, 가치와 전망)에 차례로 답해 인과로 연결한 다음, 반대 논지와 다음에 확인할 지표로 결론을 작성한다. 숫자를 읽기 전에 비지배지분, 음수 분모, 기간 기준, 일회성 손익, 연결 범위, 사이클 정점, 우발부채의 함정을 확인한다.
whenToUse:
  - 6막 분석
  - 종합 보고서
  - 기업분석 노트
  - 회사 분석 체계
  - 기업분석 영상 대본
  - 기업분석 콘텐츠 구성
  - "왜 마진이 이 수준인가"
  - "왜 이 회사 신용도가 이 등급인가"
  - "이 회사 지금 어디쯤인가"
  - 인과 추적
  - causal analysis
  - "스토리 보고서"
procedure:
  - 0단계 질문과 위치. 분석할 질문 하나를 정한다(사건, 실적과 주가의 괴리, 생활 속 단서). lifeCycleStage로 생애주기 단계를, companyCyclePosition과 valuationBand로 사이클 위치를 확인하고 그 단계에 맞는 지표를 선택한다. 두 블록이 비면 업종과 전분기 대비 이익 방향, relativeValuation으로 위치를 판단한다. c.story()로 요약 보고서를 만들고 lensGaps로 결손을 확인한다. 막을 깊게 볼 때는 c.story("섹션")으로 그 섹션의 블록을 전부 만든다
  - 1막 사업. 누가 왜 돈을 내고 얼마나 빨리 크는가. 부문별 매출과 이익, 매출 집중도, 업종 KPI, 가치사슬 위치와 경쟁사, 성장률과 성장의 질
  - 2막 수익성. 번 돈이 얼마나 남고 왜 그만큼 남는가. 마진 추세, ROE 분해, 원가 구조와 영업레버리지
  - 3막 현금. 이익이 현금으로 들어오는가, 이익이 진짜인가. 영업CF와 순이익, 발생액, 영업외손익
  - 4막 안정성. 이 현금흐름으로 부채를 감당하는가. 차입 구조, 이자보상, 신용등급 추이, 차환 부담, 채무보증과 담보, 유동성, 부실 점수
  - 5막 자본배분. 번 돈을 어디에 사용했고 그 결정이 가치를 만들었는가. 과거의 큰 결정(인수, 증설, 매각)과 그 결과, 설비투자, ROIC, 배당과 자사주, 주식 수 추이
  - 6막 가치와 전망. 가격에 무엇이 반영되어 있고 무엇이 위험인가. 과거 배수 밴드, 동종 배수, 가격에 반영된 성장, 하방 기준, 적정가 가정, 지배구조, 공시 변화, 매출 전망, 매크로
  - 결론. 0단계 질문의 답을 6막의 인과 한 문장으로 작성하고 가장 강한 반대 논지, 위험 3개, 기회 3개, 다음 공시에서 확인할 지표 2~3개와 논지가 틀렸다고 판단할 조건을 작성한다
examples:
  - "CJ제일제당 6막 분석 노트 만들어줘"
  - "이 회사 왜 영업이익률이 떨어지는지 인과로 보여줘"
  - "종합 평가 c.story()"
  - "적자 난 해의 현금흐름을 어떻게 읽어야 해"
  - "기업분석 영상 순서대로 이 회사 정리해줘"
expectedOutputs:
  - 질문 한 줄과 회사의 위치 (생애주기 단계, 사이클 위치, 그 단계에 맞춰 선택한 지표)
  - 분석 노트 한 장 (막마다 답 한 줄, 근거 블록 키, 수치, 기준 기간)
  - 막 사이 인과 문장 6개 (0→1, 1→2, 2→3, 3→4, 4→5, 5→6)
  - 함정 점검 결과 (비지배지분, 음수 분모, 기간 기준, 일회성 손익, 연결 범위, 사이클 정점, 우발부채)
  - 결손 목록 (lensGaps와 비어 있는 섹션, 0으로 채우지 않음)
  - 결론 한 문장, 가장 강한 반대 논지, 위험 3개, 기회 3개, 다음에 확인할 지표와 논지 훼손 조건
requiredEvidence:
  - target (분석 대상 종목)
  - question (0단계 질문 한 줄)
  - lifeStage (생애주기 단계와 사이클 위치, 근거 블록)
  - periodBasis (값마다 결산 연도인지 최근 4분기인지)
  - blockRef (막마다 근거로 사용한 블록 키)
  - parentBasis (지배주주 순이익과 연결 순이익)
  - counterThesis (가장 강한 반대 논지와 그 근거)
  - lensGaps (결손과 빌드 실패)
  - sourceRef
failureModes:
  - 질문 없이 블록 숫자를 차례로 나열해 무엇을 확인하려는 분석인지 보이지 않는다
  - 생애주기 단계를 확인하지 않고 성장 초기 회사를 배당과 PER로, 성숙 회사를 매출 성장률로 평가한다
  - 사이클 정점에서 이익이 가장 큰 해의 낮은 PER을 저평가로 해석한다
  - 연결 순이익으로 PER과 ROE를 계산해 비지배지분 몫까지 주주 몫으로 계산한다
  - 순손실 연도에 영업CF/순이익이나 이익 증가율을 퍼센트로 적어 부호가 뒤집힌 비율을 해석한다
  - 머리 등급(최근 4분기)과 막 본문 표(결산 연도)의 같은 지표가 다른 값인데 기준 기간을 적지 않는다
  - 자산 처분이익이나 손상차손이 만든 순이익 변화를 본업 수익성 변화로 해석한다
  - 사업 성격이 다른 자회사를 연결한 회사의 합산 마진을 한 사업의 마진처럼 해석한다
  - 차입과 이자만 보고 채무보증, 담보 제공, 차환 부담을 확인하지 않는다
  - 기본 c.story() 요약 범위에 없는 섹션을 '해당 없음'으로 판단한다 (섹션 이름으로 다시 호출해야 블록이 생성된다)
  - 가치평가 블록을 먼저 읽고 그 결론에 맞는 근거만 다른 막에서 찾는다
  - 과거 배수 밴드와 동종 배수 없이 적정가 하나만 제시한다
  - 반대 논지 없이 한쪽 근거만 모아 결론을 낸다
  - 막 사이 인과 없이 블록 결과를 나열만 한다
forbidden:
  - 단순 수치 질의 ("매출 얼마")에 6막 보고서 출력
  - 비기업 분석 (산업 자체, 거시 자체)에 6막 적용
  - 결손 데이터를 0으로 채워 막을 완성된 것처럼 보이게 하기
  - 적정가를 매수·매도 권유로 표현하기 (적정가는 가정의 결과이고 가정과 함께 적는다)
knowledgeRefs:
  - engines.story
  - engines.analysis
  - engines.credit
  - engines.macro
  - engines.quant
  - engines.industry
  - operation.content
linkedSkills:
  - engines.panel
sourceRefs:
  - dartlab://skills/operation.sixActsAnalysis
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
status: observed
lastUpdated: '2026-12-12'
testUniverse:
  market: KR
  stockCodes:
    - "005930"
    - "097950"
---

# 6막 기업분석 절차

## 무엇을 하나

종목 하나를 질문 하나로 시작해 6막 질문에 차례로 답하며 분석한다. 막의 차례는 `dartlab.story.catalog`의 `SECTIONS`와 `ACT_HEADERS`가 정본이고, 이 문서는 그 차례를 사람이 분석할 때의 질문, 근거 블록, 함정으로 옮긴 것이다.

숫자를 나열하면 대시보드가 되고, 숫자의 인과를 연결하면 분석이 된다. 그래서 막마다 답을 한 줄로 작성하고, 앞 막의 답이 다음 막의 원인이 되는지 확인한다.

이 순서는 2026-12-12에 실제 기업분석 영상 20편(조회수 2.5만~508만회)을 보고 공통으로 확인한 순서다(아래 '실제 기업분석 영상에서 가져온 순서'). 영상과 글로 만들 때도 같은 순서를 사용하고, 공개 콘텐츠의 형식은 `operation.content`를 따른다.

이 절차는 기업 분석에만 적용한다. 단순 수치, 산업, 거시 질문에는 6막을 강제하지 않으며 UI와 AI prompt의 적용 범위는 `operation.content`를 따른다.

## 실제 기업분석 영상에서 가져온 순서

조사한 영상은 국내 15편(소비더머니 4편, 슈카월드 3편, 머니인사이드 2편, 김작가 TV 2편, 주식하는강이사, 이데일리TV, 존리의 부자학교, 머니그라피 각 1편)과 해외 5편(The Plain Bagel, Drew Cohen, Joseph Carlson, Brian Feroldi, Investors Grow 각 1편)이다. 영상마다 깊이는 다르지만 아래 7가지가 반복된다.

| 순서 | 영상에서 확인한 방법 | 이 절차의 위치와 근거 |
|---|---|---|
| 1. 질문 하나로 시작 | 첫 1~2분에 질문 하나를 던진다. 사건(슈카월드 홈플러스 기업회생), 실적과 주가의 괴리(머니인사이드 염승환 "역대급 실적에도 주가가 흔들리는"), 생활 속 단서(소비더머니 농심 편은 재벌 회장도 즐겨 먹는 라면 이야기로 시작한다) | 0단계 질문. `fundamentalDivergence` |
| 2. 위치를 먼저 확인 | 숫자를 보기 전에 생애주기 단계와 사이클 위치를 정하고 그 단계에 맞는 지표를 선택한다. Brian Feroldi는 Adobe를 자본환원 단계로 보고 3년 매출 성장 10% 이상, FCF/순이익 90% 이상, 이자보상, ROIC 20% 이상, 자사주를 확인한다. 이주완(이데일리TV)은 전분기 대비 이익 감소를 반도체 사이클 정점의 신호로 본다 | 0단계 위치. `lifeCycleStage`, `companyCyclePosition`, `macroCycle`, `valuationBand`, `storyPrecedents`(같은 단계 회사의 선례) |
| 3. 누가 왜 돈을 내는가 | 사업을 고객이 돈을 내는 이유로 설명한다. 반복 구매, 가격 결정력, 업종 KPI(Investors Grow의 Uber 총거래액과 이용 건수), 경쟁자의 정의(Joseph Carlson), 해자(Drew Cohen, The Plain Bagel) | 1막. `segmentComposition`, `concentration`, `sectorKpi`, `chainPosition`, `peerPosition` |
| 4. 과거의 큰 결정과 결과 | 회사가 내린 큰 결정과 그 결과를 이야기로 연결한다. 슈카월드 MS(노키아 인수 실패, 클라우드 전환), 머니인사이드 롯데(화학 투자와 자산 매각), 소비더머니 두산에너빌리티(두산건설 지원) | 5막. `capitalTimeline`, `debtTimeline`, `c.panel("연혁")`, `c.panel("타법인출자")` |
| 5. 위기는 부채에서 보증까지 | 부채 → 이자 → 신용등급 하락 → 차환 → 담보와 지급보증 연쇄 → 자산 매각 순서로 확인한다(슈카월드 홈플러스, 머니인사이드 롯데). 염승환은 자회사 중복상장도 확인한다 | 4막. `debtTimeline`, `interestBurden`, `creditHistory`, `c.panel("우발부채")` |
| 6. 가치는 마지막에 | The Plain Bagel은 가치평가를 먼저 보면 결론에 맞는 근거만 찾게 된다고 설명한다. 가치는 과거 배수(Brian Feroldi P/E, P/FCF), 경쟁사 배수(이효석 쿠팡과 아마존 PSR, 슈카월드 시가총액 비교), 가격에 반영된 성장(Drew Cohen 역DCF), 하방(PBR 1배), 주주수익률과 주식 수 추이(Investors Grow, Brian Feroldi)로 확인한다 | 6막. `valuationBand`, `relativeValuation`, `peerRanking`, `reverseImplied`, `totalShareholderReturn`, `treasuryStockStatus` |
| 7. 반대 논지와 추적 항목 | 반대 의견을 함께 놓고 결론을 내고 다음에 확인할 항목을 남긴다(The Plain Bagel, Drew Cohen, 이정윤). 머니그라피는 증권사 리포트에 매도 의견이 드물다고 지적한다 | 결론. `c.story(type="thesis", hypothesis=...)`, `c.story(type="investment")` |

## 공개 호출 방식

```python
import dartlab

c = dartlab.Company("097950")

story = c.story()                  # 요약 보고서. 섹션마다 핵심 블록만 만든다
print(story.toMarkdown())
print(story.lensGaps)              # 빌드 실패와 결손. 비어 있지 않으면 노트에 적는다

deep = c.story("이익품질")          # 섹션 이름으로 부르면 그 섹션 블록을 전부 만든다
print(deep.toMarkdown())

brief = c.story(type="investment")  # 투자 의사결정 브리프. 논지, 반대논지, 실적 변곡, 반영된 성장, 무효화 조건
check = c.story(type="thesis", hypothesis="중국 공급과잉이 끝나면 마진이 회복된다")  # 가설의 찬반 근거

c.panel("우발부채")                 # 사업보고서 우발부채 원문 표. 채무보증, 담보, 소송
c.panel("연혁")                     # 회사의 연혁. 과거의 큰 결정
c.panel("타법인출자")               # 타법인출자 현황. 인수와 출자의 결과
```

기본 `c.story()`는 메모리와 시간을 아끼려고 섹션마다 핵심 블록만 만든다(`story.registry._STANDARD_KEYS`). 그래서 요약 보고서에 지배구조, 비교분석 같은 섹션이 보이지 않을 수 있다. 섹션이 보이지 않는다고 '해당 없음'으로 판단하지 않고 `c.story("지배구조")`처럼 섹션 이름으로 다시 호출한다.

모든 블록을 한 번에 만들지 않는다(`preset="full"`). 2026-12-12 CJ제일제당 실측에서 전체 블록은 18분을 넘었다. 섹션 하나씩 측정하면 시장분석 477초(최대 커밋 메모리 4.6GB), 매크로 132초(8.0GB), 종합평가 97초(4.6GB), 비교분석 80초(2.8GB), 신용평가 49초, 가치평가 36초이고 나머지 섹션은 12초 안에 끝났다. 막에 필요한 섹션만 이름으로 하나씩 부르고, 시장분석과 매크로는 0단계 질문이 실적과 주가의 괴리나 거시 환경일 때만 부른다.

## 막별 질문과 근거 블록

| 막 | 답할 질문 | 섹션 | 먼저 볼 블록 |
|---|---|---|---|
| 0 질문과 위치 | 무엇을 확인하려는가, 이 회사는 생애주기와 사이클의 어디에 있는가 | 가치평가, 매크로, 시장분석, 수익구조 | `lifeCycleStage`, `companyCyclePosition`, `macroCycle`, `valuationBand`, `fundamentalDivergence`, `storyPrecedents` |
| 1 사업 | 누가 왜 돈을 내고 얼마나 빨리 크는가 | 수익구조, 성장성, 사업보고서, 종합평가, 비교분석 | `profile`, `segmentComposition`, `segmentTrend`, `concentration`, `revenueQuality`, `growthTrend`, `growthQuality`, `filingSegmentStory`, `sectorKpi`, `chainPosition`, `peerPosition` |
| 2 수익성 | 번 돈이 얼마나 남고 왜 그만큼 남는가 | 수익성, 비용구조 | `marginTrend`, `returnTrend`, `dupont`, `roicTree`, `costBreakdown`, `operatingLeverage` |
| 3 현금 | 이익이 현금으로 들어오는가, 이익이 진짜인가 | 현금흐름, 이익품질 | `cashFlowOverview`, `cashQuality`, `ocfDecomposition`, `accrualAnalysis`, `nonOperatingBreakdown`, `earningsPersistence` |
| 4 안정성 | 이 현금흐름으로 부채를 감당하는가, 보증과 담보까지 포함하면 어떤가 | 자금조달, 안정성, 신용평가 | `capitalOverview`, `debtTimeline`, `interestBurden`, `liquidity`, `leverageTrend`, `coverageTrend`, `distressScore`, `creditHistory`, `c.panel("우발부채")` |
| 5 자본배분 | 번 돈을 어디에 사용했고 그 결정이 가치를 만들었는가 | 자산구조, 효율성, 투자효율, 자본배분, 자금조달, 재무정합성, 종합평가, 신용평가 | `capexPattern`, `workingCapital`, `roicTimeline`, `evaTimeline`, `capitalTimeline`, `dividendPolicy`, `shareholderReturn`, `treasuryStockStatus`, `totalShareholderReturn`, `fcfUsage`, `articulationCheck`, `creditScore`, `c.panel("연혁")` |
| 6 가치와 전망 | 가격에 무엇이 반영되어 있고 무엇이 위험인가 | 가치평가, 매크로, 비교분석, 지배구조, 공시변화, 매출전망, 시장분석 | `valuationBand`, `relativeValuation`, `peerRanking`, `reverseImplied`, `dFV`, `valuationSynthesis`, `sensitivity`, `ownershipTrend`, `auditOpinionTrend`, `keyTopicChanges`, `revenueForecast`, `macroCycle` |

섹션별 전체 블록 목록은 `dartlab.story.templates.TEMPLATES[섹션]["keys"]`에 있다.

0단계에서 확인한 생애주기 단계가 막마다 먼저 볼 지표를 정한다. 성장 단계 회사는 1막의 매출 성장과 업종 KPI, 3막의 현금 소진 속도를 먼저 보고, 성숙 단계 회사는 3막의 FCF와 5막의 주주환원과 주식 수 추이를 먼저 본다. 경기민감 업종(화학, 반도체, 철강, 해운)은 사이클 위치를 먼저 확인하고 2막의 마진과 6막의 배수를 그 위치에서 읽는다.

## 막 사이 인과

보고서는 막 사이 전환 문장을 `story.actTransitions`에 싣는다. 분석 노트도 같은 연결을 문장으로 작성한다.

- 0→1. 위치가 볼 지표를 정한다. 같은 매출 감소도 사이클 하강기면 업황이고 성숙 단계 후반이면 사업의 쇠퇴다.
- 1→2. 사업 구성이 마진 수준을 정한다. 마진이 다른 부문의 비중이 변하면 합산 마진이 변한다.
- 2→3. 남은 이익이 현금으로 들어오는지 본다. 순손실이면 영업CF/순이익을 계산하지 않고 "손실이 현금이 나간 손실인가"를 묻는다.
- 3→4. 현금 창출력이 부채를 감당하는 힘이다. 이자보상배율과 순차입금을 현금흐름과 함께 읽고, 현금이 모자라면 신용등급과 차환 부담, 보증과 담보로 확인을 넓힌다.
- 4→5. 안정성의 여유가 배분의 선택지를 정한다. 차입이 무거우면 배당과 자사주보다 상환이 먼저이고, 과거의 큰 투자가 지금의 차입을 만들었는지 확인한다.
- 5→6. 배분의 수익률(ROIC와 자본비용의 차이)이 가치를 정한다. 가격에 반영된 성장(`reverseImplied`)이 1막의 성장률과 맞는지 비교한다.

## 숫자를 읽기 전에 확인할 함정

1. **비지배지분.** 연결 순이익에는 자회사 소수주주의 몫이 섞인다. PER, PBR, RIM은 지배주주 순이익과 지배주주 자본으로 계산하고, DCF는 기업가치에서 순부채와 비지배지분을 뺀다(`analysis.valuation._parentBasis`). 노트에는 지배주주 순이익과 연결 순이익을 나란히 적는다.
2. **음수 분모.** 순이익이 음수면 영업CF/순이익, PER, 이익 증가율은 뜻을 잃는다. 보고서는 비율을 계산하지 않았다고 적고(n.m.), 이익 증가율은 적자전환, 흑자전환, 적자지속으로 적는다(`analysis.financial._seriesMath.profitTurn`). 노트도 퍼센트를 만들지 않는다.
3. **기간 기준.** 머리 등급(안정성 등급)은 최근 4분기 실적과 최신 재무상태표로 계산하고, 막 본문 표는 결산 연도로 계산한다. 같은 지표가 두 값으로 보이면 값마다 기준 기간을 적는다. 예: CJ제일제당 Altman Z''-Score는 최근 4분기 1.00(위험), 2025 결산 1.10(회색)이다.
4. **일회성 손익.** 자산 처분이익, 손상차손, 영업외손익이 순이익을 움직인다. `nonOperatingBreakdown`과 `earningsPersistence`로 반복되는 이익을 분리한 다음 수익성 결론을 낸다.
5. **연결 범위.** 사업 성격이 다른 자회사를 연결한 회사는 합산 비율이 어느 사업도 대표하지 않는다. 예: CJ제일제당은 식품, 바이오, 물류(CJ대한통운)를 연결한다. 마진과 자산회전율은 부문별 표로 다시 읽는다.
6. **사이클 정점.** 경기민감 업종은 이익이 가장 큰 해에 PER이 낮게 보인다. 낮은 PER을 저평가로 해석하기 전에 `companyCyclePosition`과 전분기 대비 이익 방향을 확인하고, 배수는 `valuationBand`의 과거 분포에서 읽는다. `valuationBand`의 PER도 최근 4개 분기 이익으로 계산하므로 이익 정점에서는 낮게, 이익 바닥에서는 높게 나온다. 예: 삼성전자 2023Q4 기준 PER은 35.9배로 과거 분기의 98% 위치(고평가)이고 같은 시점 PBR은 1.47배로 중앙값(1.45배)과 같다. 2026Q3 기준은 반대로 PER 5.8배가 과거 40개 분기 가운데 가장 낮고(저평가) PBR 2.0배는 88% 위치(고평가)라서 종합이 'PER·PBR 엇갈림'이다. 경기민감 업종은 PBR 위치를 함께 읽는다. 판정은 과거 분기 가운데 현재보다 낮았던 비율(백분위)로 하고 16% 미만이 저평가, 84% 초과가 고평가다. PER 평균은 이익이 0에 가까운 분기의 큰 값에 끌려가므로 중앙값을 읽는다. 최근 4개 분기 순이익 합계가 적자인 회사는 PER 범위가 없고 PBR만 나온다. `valuationBand`가 비어 있으면 `relativeValuation`으로 같은 업종 회사의 배수와 비교한다.
7. **우발부채.** 재무상태표의 차입금에는 계열사 채무보증, 담보 제공, 소송이 들어 있지 않다. 그룹 계열사나 차입이 큰 회사는 `c.panel("우발부채")`의 원문 표를 읽고 보증 금액을 자기자본과 비교한다. 보증 표는 표 위 단위 칸(천원, 천USD 등)이 통화마다 다르므로 단위와 통화를 확인한 다음 합산한다.

## 분석 노트 모양

| 막 | 답 한 줄 | 근거 (블록 키, 수치, 기준 기간) | 함정 점검 |
|---|---|---|---|
| 0 질문과 위치 | | | 사이클 정점 |
| 1 사업 | | | 연결 범위 |
| 2 수익성 | | | 일회성 손익, 연결 범위 |
| 3 현금 | | | 음수 분모 |
| 4 안정성 | | | 기간 기준, 우발부채 |
| 5 자본배분 | | | 비지배지분 |
| 6 가치와 전망 | | | 비지배지분, 기간 기준, 사이클 정점 |

표 아래에 결론 한 문장, 가장 강한 반대 논지와 그 근거, 위험 3개, 기회 3개, 다음 공시에서 확인할 지표 2~3개와 논지가 틀렸다고 판단할 조건을 작성한다. 결론은 막 요약을 다시 적는 것이 아니라 0단계 질문에 답하는 원인과 결과의 문장이다. 반대 논지는 `c.story(type="thesis", hypothesis="결론 문장")`의 반대 근거(`evidenceAgainst`)나 `c.story(type="investment")`의 반대논지 질문으로 확인한다.

## 결손 처리

- `story.lensGaps`의 `BLOCK_BUILD_FAILED`는 빌더가 실패한 블록이다. 노트에 "자료 없음"과 이유를 적고 0으로 채우지 않는다.
- 요약 보고서에 없는 섹션은 섹션 이름으로 다시 호출한 다음에도 비어 있을 때만 결손으로 적는다.
- 1막의 부문 블록(`segmentComposition`, `segmentTrend`, `concentration`)은 부문 주석이 부문 축으로 태깅된 회사에서만 나온다. CJ제일제당처럼 주석 셀이 전부 연결 축이면 비어 있다. `product`, `region` 블록은 원본 표를 읽는 경로가 아직 없어 모든 회사에서 비어 있다. 이때 부문과 제품 매출은 원문으로 읽는다. `c.panel("매출")`은 사업의 내용 "4. 매출 및 수주상황", `c.panel("주요 제품")`은 "2. 주요 제품 및 서비스", `c.panel("부문")`은 연결재무제표 주석 "부문별보고"를 돌려준다. 원문에서 옮긴 숫자는 노트에 기준 기간과 함께 적는다.
- 우발부채, 연혁, 타법인출자는 보고서 블록이 없어 원문 패널로 읽는다. 원문에서 옮긴 금액은 단위와 기준 기간을 함께 적는다.
- 0단계 위치 블록은 비어 있을 수 있다. 2026-12-12 기준 국내 거시 종합은 핵심 근거가 모자라 '판정불가'이고 경기 사이클 관측 입력은 8개 가운데 1개뿐이다. 그래서 `macroCycle`이 비며 `macroEnvironment`는 판정불가와 그 이유만 보인다. `companyCyclePosition`은 거시 위기 지표에 과거 유사 시기(`historicalContext`)가 없어 비어 있다. 이때 사이클 위치는 업종과 전분기 대비 이익 방향으로 판단하고, 노트에는 위치 블록이 비어 있었다고 적는다. `valuationBand`는 분기 말 KRX 시가총액(보통주와 우선주의 합)을 최근 4개 분기 지배주주 순이익과 분기 말 지배주주 자본으로 나눈 과거 분포라서 국내 상장사에서 나온다. 비교 기간은 그 회사의 분기 재무 값이 있는 첫 분기부터다(삼성전자는 2016Q1, KB금융은 2023Q3. KRX 시가총액은 2010년부터 있다). 노트에는 블록이 보이는 비교 기간(예: 삼성전자 PER 2016Q4~2026Q3, 분기 40개)과 현재 값의 기준일을 함께 적는다.

## 다음 단계

- 막별 깊이 분석: [engines.analysis](/skills/engines.analysis), [engines.credit](/skills/engines.credit), [engines.macro](/skills/engines.macro), [engines.quant](/skills/engines.quant), [engines.industry](/skills/engines.industry).
- 보고서 조립과 블록: [engines.story](/skills/engines.story).
- 여러 종목 비교: [engines.panel](/skills/engines.panel)의 `dartlab.compare`.
- 영상과 글로 만들기: [operation.content](/skills/operation.content).

## 무엇을 하지 않는가

- 단순 수치 질의에 6막 강제 (대시보드 형식으로 답).
- 비기업 분석에 6막 적용.
- 블록 결과를 나열만 하고 인과 연결 없이 결론 도출.
- 결손 채움으로 막을 완성된 것처럼 표시 (값이 없으면 없음으로 둔다).
- 반대 논지 없이 결론 확정.
