---
id: operation.sixActsAnalysis
title: 6막 기업분석 절차
category: operation
purpose: c.story() 보고서의 6막(사업, 수익성, 현금, 안정성, 자본배분, 가치와 전망)을 차례로 읽고 막마다 답을 한 줄로 적어 인과로 묶는 기업분석 절차. 숫자를 읽기 전에 비지배지분, 적자 연도 비율, 기간 기준, 일회성 손익, 연결 범위의 함정을 먼저 확인한다.
whenToUse:
  - 6막 분석
  - 종합 보고서
  - 기업분석 노트
  - 회사 분석 체계
  - "왜 마진이 이 수준인가"
  - "왜 이 회사 신용도가 이 등급인가"
  - 인과 추적
  - causal analysis
  - "스토리 보고서"
procedure:
  - 0단계 준비. c.story()로 요약 보고서를 만들고 lensGaps로 결손을 확인한다. 막을 깊게 볼 때는 c.story("섹션")으로 그 섹션의 블록을 전부 만든다
  - 1막 사업. 무엇으로 돈을 벌고 얼마나 빨리 크는가. 부문별 매출과 이익, 성장률과 성장의 질
  - 2막 수익성. 번 돈이 얼마나 남고 왜 그만큼 남는가. 마진 추세, ROE 분해, 원가 구조와 영업레버리지
  - 3막 현금. 이익이 현금으로 들어오는가, 이익이 진짜인가. 영업CF와 순이익, 발생액, 영업외손익
  - 4막 안정성. 이 현금흐름으로 부채를 감당하는가. 차입 구조, 이자보상, 유동성, 부실 점수
  - 5막 자본배분. 번 돈을 어디에 쓰고 그 배분이 가치를 만드는가. 설비투자, ROIC, 배당과 자사주, 신용평가
  - 6막 가치와 전망. 적정 가치는 얼마이고 무엇이 위험인가. 적정가 가정, 지배구조, 공시 변화, 동종 비교, 매출 전망, 매크로
  - 결론. 6막의 답을 인과 한 문장으로 묶고 위험 3개, 기회 3개, 다음에 확인할 지표 2~3개를 적는다
examples:
  - "CJ제일제당 6막 분석 노트 만들어줘"
  - "이 회사 왜 영업이익률이 떨어지는지 인과로 보여줘"
  - "종합 평가 c.story()"
  - "적자 난 해의 현금흐름을 어떻게 읽어야 해"
expectedOutputs:
  - 분석 노트 한 장 (막마다 답 한 줄, 근거 블록 키, 수치, 기준 기간)
  - 막 사이 인과 문장 5개 (1→2, 2→3, 3→4, 4→5, 5→6)
  - 함정 점검 결과 (비지배지분, 음수 분모, 기간 기준, 일회성 손익, 연결 범위)
  - 결손 목록 (lensGaps와 비어 있는 섹션, 0으로 채우지 않음)
  - 결론 한 문장과 위험 3개, 기회 3개, 다음에 확인할 지표
requiredEvidence:
  - target (분석 대상 종목)
  - periodBasis (값마다 결산 연도인지 최근 4분기인지)
  - blockRef (막마다 근거로 사용한 블록 키)
  - parentBasis (지배주주 순이익과 연결 순이익)
  - lensGaps (결손과 빌드 실패)
  - sourceRef
failureModes:
  - 연결 순이익으로 PER과 ROE를 계산해 비지배지분 몫까지 주주 몫으로 계산한다
  - 순손실 연도에 영업CF/순이익이나 이익 증가율을 퍼센트로 적어 부호가 뒤집힌 비율을 해석한다
  - 머리 등급(최근 4분기)과 막 본문 표(결산 연도)의 같은 지표가 다른 값인데 기준 기간을 적지 않는다
  - 자산 처분이익이나 손상차손이 만든 순이익 변화를 본업 수익성 변화로 해석한다
  - 사업 성격이 다른 자회사를 연결한 회사의 합산 마진을 한 사업의 마진처럼 해석한다
  - 기본 c.story() 요약 범위에 없는 섹션을 '해당 없음'으로 판단한다 (섹션 이름으로 다시 호출해야 블록이 생성된다)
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

종목 하나를 6막 질문에 차례로 답하며 분석한다. 막의 차례는 `dartlab.story.catalog`의 `SECTIONS`와 `ACT_HEADERS`가 정본이고, 이 문서는 그 차례를 사람이 분석할 때의 질문, 근거 블록, 함정으로 옮긴 것이다.

숫자를 나열하면 대시보드가 되고, 숫자의 인과를 연결하면 분석이 된다. 그래서 막마다 답을 한 줄로 적고, 앞 막의 답이 다음 막의 원인이 되는지 확인한다.

이 절차는 기업 분석에만 적용한다. 단순 수치, 산업, 거시 질문에는 6막을 강제하지 않으며 UI와 AI prompt의 적용 범위는 `operation.content`를 따른다.

## 공개 호출 방식

```python
import dartlab

c = dartlab.Company("097950")

story = c.story()                  # 요약 보고서. 섹션마다 핵심 블록만 만든다
print(story.toMarkdown())
print(story.lensGaps)              # 빌드 실패와 결손. 비어 있지 않으면 노트에 적는다

deep = c.story("이익품질")          # 섹션 이름으로 부르면 그 섹션 블록을 전부 만든다
print(deep.toMarkdown())
```

기본 `c.story()`는 메모리와 시간을 아끼려고 섹션마다 핵심 블록만 만든다(`story.registry._STANDARD_KEYS`). 그래서 요약 보고서에 지배구조, 비교분석 같은 섹션이 보이지 않을 수 있다. 섹션이 보이지 않는다고 '해당 없음'으로 판단하지 않고 `c.story("지배구조")`처럼 섹션 이름으로 다시 호출한다.

모든 블록을 한 번에 만들지 않는다(`preset="full"`). 2026-12-12 CJ제일제당 실측에서 전체 블록은 18분을 넘었다. 무거운 섹션은 종합평가(97초, 최대 커밋 메모리 4.6GB), 신용평가(49초), 가치평가(단독 36초)이고 나머지 섹션은 12초 안에 끝났다(비교분석, 시장분석, 매크로는 이 측정에서 뺐다). 막에 필요한 섹션만 이름으로 하나씩 부른다.

## 막별 질문과 근거 블록

| 막 | 답할 질문 | 섹션 | 먼저 볼 블록 |
|---|---|---|---|
| 1 사업 | 무엇으로 돈을 벌고 얼마나 빨리 크는가 | 수익구조, 성장성, 사업보고서 | `profile`, `segmentComposition`, `segmentTrend`, `concentration`, `revenueQuality`, `growthTrend`, `growthQuality`, `filingSegmentStory` |
| 2 수익성 | 번 돈이 얼마나 남고 왜 그만큼 남는가 | 수익성, 비용구조 | `marginTrend`, `returnTrend`, `dupont`, `roicTree`, `costBreakdown`, `operatingLeverage` |
| 3 현금 | 이익이 현금으로 들어오는가, 이익이 진짜인가 | 현금흐름, 이익품질 | `cashFlowOverview`, `cashQuality`, `ocfDecomposition`, `accrualAnalysis`, `nonOperatingBreakdown`, `earningsPersistence` |
| 4 안정성 | 이 현금흐름으로 부채를 감당하는가 | 자금조달, 안정성 | `capitalOverview`, `debtTimeline`, `interestBurden`, `liquidity`, `leverageTrend`, `coverageTrend`, `distressScore` |
| 5 자본배분 | 번 돈을 어디에 쓰고 그 배분이 가치를 만드는가 | 자산구조, 효율성, 투자효율, 자본배분, 재무정합성, 종합평가, 신용평가 | `capexPattern`, `workingCapital`, `roicTimeline`, `evaTimeline`, `dividendPolicy`, `shareholderReturn`, `fcfUsage`, `articulationCheck`, `creditScore` |
| 6 가치와 전망 | 적정 가치는 얼마이고 무엇이 위험인가 | 가치평가, 지배구조, 공시변화, 비교분석, 매출전망, 시장분석, 매크로 | `dFV`, `valuationSynthesis`, `reverseImplied`, `sensitivity`, `ownershipTrend`, `auditOpinionTrend`, `keyTopicChanges`, `peerRanking`, `revenueForecast`, `macroCycle` |

섹션별 전체 블록 목록은 `dartlab.story.templates.TEMPLATES[섹션]["keys"]`에 있다.

## 막 사이 인과

보고서는 막 사이 전환 문장을 `story.actTransitions`에 싣는다. 분석 노트도 같은 연결을 문장으로 적는다.

- 1→2. 사업 구성이 마진 수준을 정한다. 마진이 다른 부문의 비중이 변하면 합산 마진이 변한다.
- 2→3. 남은 이익이 현금으로 들어오는지 본다. 순손실이면 영업CF/순이익을 계산하지 않고 "손실이 현금이 나간 손실인가"를 묻는다.
- 3→4. 현금 창출력이 부채를 감당하는 힘이다. 이자보상배율과 순차입금을 현금흐름과 함께 읽는다.
- 4→5. 안정성의 여유가 배분의 선택지를 정한다. 차입이 무거우면 배당과 자사주보다 상환이 먼저다.
- 5→6. 배분의 수익률(ROIC와 자본비용의 차이)이 가치를 정한다.

## 숫자를 읽기 전에 확인할 함정

1. **비지배지분.** 연결 순이익에는 자회사 소수주주의 몫이 섞인다. PER, PBR, RIM은 지배주주 순이익과 지배주주 자본으로 계산하고, DCF는 기업가치에서 순부채와 비지배지분을 뺀다(`analysis.valuation._parentBasis`). 노트에는 지배주주 순이익과 연결 순이익을 나란히 적는다.
2. **음수 분모.** 순이익이 음수면 영업CF/순이익, PER, 이익 증가율은 뜻을 잃는다. 보고서는 비율을 계산하지 않았다고 적고(n.m.), 이익 증가율은 적자전환, 흑자전환, 적자지속으로 적는다(`analysis.financial._seriesMath.profitTurn`). 노트도 퍼센트를 만들지 않는다.
3. **기간 기준.** 머리 등급(안정성 등급)은 최근 4분기 실적과 최신 재무상태표로 계산하고, 막 본문 표는 결산 연도로 계산한다. 같은 지표가 두 값으로 보이면 값마다 기준 기간을 적는다. 예: CJ제일제당 Altman Z''-Score는 최근 4분기 1.00(위험), 2025 결산 1.10(회색)이다.
4. **일회성 손익.** 자산 처분이익, 손상차손, 영업외손익이 순이익을 움직인다. `nonOperatingBreakdown`과 `earningsPersistence`로 반복되는 이익을 분리한 다음 수익성 결론을 낸다.
5. **연결 범위.** 사업 성격이 다른 자회사를 연결한 회사는 합산 비율이 어느 사업도 대표하지 않는다. 예: CJ제일제당은 식품, 바이오, 물류(CJ대한통운)를 연결한다. 마진과 자산회전율은 부문별 표로 다시 읽는다.

## 분석 노트 모양

| 막 | 답 한 줄 | 근거 (블록 키, 수치, 기준 기간) | 함정 점검 |
|---|---|---|---|
| 1 사업 | | | 연결 범위 |
| 2 수익성 | | | 일회성 손익, 연결 범위 |
| 3 현금 | | | 음수 분모 |
| 4 안정성 | | | 기간 기준 |
| 5 자본배분 | | | 비지배지분 |
| 6 가치와 전망 | | | 비지배지분, 기간 기준 |

표 아래에 결론 한 문장(6막의 인과를 묶은 문장), 위험 3개, 기회 3개, 다음 공시에서 확인할 지표 2~3개를 적는다. 결론은 막 요약을 다시 적는 것이 아니라 원인과 결과를 잇는 문장이다.

## 결손 처리

- `story.lensGaps`의 `BLOCK_BUILD_FAILED`는 빌더가 실패한 블록이다. 노트에 "자료 없음"과 이유를 적고 0으로 채우지 않는다.
- 요약 보고서에 없는 섹션은 섹션 이름으로 다시 호출한 다음에도 비어 있을 때만 결손으로 적는다.
- 1막의 부문 블록(`segmentComposition`, `segmentTrend`, `concentration`)은 부문 주석이 부문 축으로 태깅된 회사에서만 나온다. CJ제일제당처럼 주석 셀이 전부 연결 축이면 비어 있다. `product`, `region` 블록은 원본 표를 읽는 경로가 아직 없어 모든 회사에서 비어 있다. 이때 부문과 제품 매출은 원문으로 읽는다. `c.panel("매출")`은 사업의 내용 "4. 매출 및 수주상황", `c.panel("주요 제품")`은 "2. 주요 제품 및 서비스", `c.panel("부문")`은 연결재무제표 주석 "부문별보고"를 돌려준다. 원문에서 옮긴 숫자는 노트에 기준 기간과 함께 적는다.

## 다음 단계

- 막별 깊이 분석: [engines.analysis](/skills/engines.analysis), [engines.credit](/skills/engines.credit), [engines.macro](/skills/engines.macro), [engines.quant](/skills/engines.quant), [engines.industry](/skills/engines.industry).
- 보고서 조립과 블록: [engines.story](/skills/engines.story).
- 여러 종목 비교: [engines.panel](/skills/engines.panel)의 `dartlab.compare`.

## 무엇을 하지 않는가

- 단순 수치 질의에 6막 강제 (대시보드 형식으로 답).
- 비기업 분석에 6막 적용.
- 블록 결과를 나열만 하고 인과 연결 없이 결론 도출.
- 결손 채움으로 막을 완성된 것처럼 표시 (값이 없으면 없음으로 둔다).
