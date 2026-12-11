# 분석 해석 개선 기획 (2026-12-10)

2026-12-10 회사 5개(삼성전자, SK하이닉스, 카카오게임즈, 파마리서치, KB금융)로 `Company` 분석과 보고서를 실제로 실행해
숫자와 문장을 검증했다. 계산은 실행되지만 같은 회사에 적정가가 3개 나오고, 연간 숫자만 쓰고, 판정 문장이 지표와
어긋나는 문제 7가지를 찾았다. 이 문서는 그 7가지의 원인 코드, 수정 방법, 시험, 끝난 기준을 적는다.
v1.0 점검(01 원장)의 남은 부채와 같은 차례로 처리하고, 1.0.0 출시(DEPRECATION.md 목표 2027-02-28) 전에 끝낸다.

## 측정한 값

수정 전은 2026-12-10, 수정 후는 2026-12-11에 같은 회사 5개로 측정했다(현재가는 측정한 날의 값).

| 항목 | 회사 | 수정 전 | 수정 후 |
|---|---|---|---|
| 확률가중 목표가(`calcPriceTarget`) | SK하이닉스 | 21,289,788원 (현재가 1,277,000원) | 거시 시나리오 가중값 3,965,971원 (현재가 1,179,000원의 3.36배). 보고서는 적정가로 싣지 않고 분포로만 싣는다 |
| dFV 신뢰도 | 회사 5개 모두 | low, 삼각검증 불일치 62~92% | low, 5개 모두 판정은 판단 보류이고 적정가 범위만 보인다 (모델 차이 71%, 230%, 432%, 281%, KB금융은 자기자본비용 차이) |
| dFV 적정가 | 카카오게임즈 | 4,433원 | 범위 3,855~23,283원, RIM 기준 4,167원 |
| dFV 할인율 | 카카오게임즈 | 기본 4.3% + 품질 조정 1.0%p = 5.3% | 9.4% + 품질 조정 1.0%p = 10.4% (회귀 베타 0.229 대신 업종 베타 1.3) |
| 할인율 경로별 값 | 삼성전자 | 8.8%, 10.4%, 12.1% (경로마다 다름) | DCF, 민감도, 역내재성장률 모두 WACC 8.68%, DDM은 자기자본비용 8.77% (회귀 베타 1.032, R2 0.872) |
| 생애주기 | 파마리서치 | 매출 CAGR 33.1%인데 matureStable(신뢰도 0.4), 문장 '저성장+고배당' | highGrowth(신뢰도 0.75), 2026Q3 TTM 매출 증가율 +29.0% |
| 생애주기 | SK하이닉스 | 2023년 적자 1번으로 turnaround | highGrowth(신뢰도 0.75), 2026Q3 TTM 매출 증가율 +220.3% |
| 마진 방향 | 삼성전자 | 2017~2019 대 2023~2025 비교로 '마진 축소' | 2026Q3 TTM 46.1% 대 앞 3개 기간 평균 8.8% 비교로 '확대' |
| 은행 적정가(`calcBankDFV`) | KB금융 | None, 일반 기업 dFV(RELATIVE, WACC 5.0%)로 대체 | 초과수익 모델 231,455원, 범위 199,441~275,458원 (자기자본비용 8.34% ±1%p), 판단 보류 (주가가 함의하는 자기자본비용 12.1%) |
| KRX 상장 목록 | 전체 | http 주소 접속 실패 | https 주소로 2,876개 종목 수신 |

## 1. 적정가가 3개 나온다

- 원인
  - `analysis/valuation/dFV.py` `calcDFV`(대표 적정가), `analysis/financial/_valuationDeepFuncs.py` `calcValuationSynthesis`,
    `calcPriceTarget`이 각자 다른 적정가를 낸다. 보고서 `story/builders/valuation.py`는 셋을 모두 싣는다
    (priceTargetBlock 193~234줄, dFVBlock 266~313줄, valuationSynthesisBlock 448~517줄).
  - `calcValuationSynthesis`의 판정(verdict)과 범위(fairValueRange)는 `analysis/valuation/dcf.py` `fullValuation`
    (527~637줄, docstring에 "구 API, calcDFV 우선")의 DCF, DDM, 상대가치 단순 평균에서 나온다. 같은 함수가 계산한
    weightedFairValue와 관계가 없다.
  - `calcPriceTarget`은 `pricetarget.py` `_deriveRevenuePathFromMacro`(162~192줄)가 최근 3년 매출 성장률을 5년 내내
    유지하고 평균 회귀도 그 3년 성장률 쪽으로 가서 고성장 회사의 목표가가 과대하다.
  - dFV 신뢰도가 low여도 숫자 하나를 낸다.
- 수정
  - 보고서와 AI, MCP가 보이는 적정가는 dFV 하나로 한다. synthesis의 판정과 범위는 dFV 결과에서 계산하고, 모델별
    값(DCF, DDM, RIM, 상대가치)은 dFV의 삼각검증 근거로만 싣는다. `fullValuation`은 보고서 경로에서 뺀다.
  - `calcPriceTarget`은 거시 시나리오별 분포만 남기고, 매출 성장률은 3년 성장률에서 시작해 5년차에 장기 성장률
    (명목 GDP 수준)로 수렴하게 한다. 대표 적정가로 쓰지 않는다.
  - dFV 신뢰도가 low이면 숫자 하나 대신 범위(삼각검증 최소~최대)와 '판단 보류' 이유를 낸다.
- 시험: `tests/analysis/test_dfvDriverScenarios.py`, `test_pricetarget.py`에 성장률 수렴(5년차 성장률 상한)과
  보고서 적정가 출처가 dFV 하나인지를 더한다.
- 끝난 기준: 회사 5개 보고서에 적정가 숫자가 한 곳에서만 나오고, SK하이닉스 확률가중 목표가가 현재가의 몇 배 수준으로
  내려온다. 신뢰도 low 회사는 범위와 보류 이유가 나온다.

## 2. 연간 숫자만 쓴다

- 원인: `analysis/financial/_valuationInputs.py` `_getSeriesAndShares`(146~170줄)가 `_buildFinanceSeries(freq="Y")`만
  읽는다. 생애주기, ROIC, 가치평가 입력이 모두 마지막 결산 연도 값이라 2026년 3분기까지의 실적이 빠진다.
  최근 4분기 합계(TTM) 도우미는 5곳에 흩어져 있다(`proforma.py:272 _annualTtmValues`, `core/ratios/common.py:232`,
  `credit/scoring/_metricsArithmetic.py:54`, `story/narrative.py:742 _ttmWindow`, `viz/display/finance/_ttm.py`).
- 수정
  - TTM 계산을 한 함수로 합치고(손익과 현금흐름은 4분기 합, 재무상태표는 최근 분기 말 값) 나머지 4곳이 그 함수를 부른다.
  - `_getSeriesAndShares`가 연간 시계열 끝에 TTM 열을 추가하고, 가치평가와 ROIC, 생애주기의 최신 값은 TTM 열을 쓴다.
    분기 공시가 4개 미만이면 연간 값을 그대로 쓰고 그 사실을 결과에 적는다.
- 시험: TTM 함수 단위 시험(4분기 합, 누적 공시 차감, 분기 결측), `tests/quant/test_dFVPeriodContract.py`에 최신 기간이
  TTM인지 확인하는 줄을 더한다.
- 끝난 기준: 회사 5개의 가치평가 입력 기준 기간이 최근 분기(2026Q3 TTM)로 나온다.

## 3. 생애주기 판정 문장이 지표와 맞지 않는다

- 원인: `analysis/financial/lifeCycle.py`
  - 규칙 6개(273~366줄)에 구멍이 있다. 성장률이 highGrowth 상한(30%)을 넘는 흑자 회사는 earlyGrowth(적자 조건)에도
    걸리지 않아 대체값 matureStable(신뢰도 0.4)이 된다. 파마리서치가 이 경우다.
  - turnaround는 이력 안의 적자 1번으로 판정해 2024~2025 흑자인 SK하이닉스도 turnaround가 된다.
  - `_marginDirection`(222줄)이 9년 이력의 처음 3년과 마지막 3년을 비교해 최근 흐름과 다른 방향이 나온다.
  - 설명 문장은 `story/templates.py` 768줄과 782줄의 단계별 고정 문장이라 지표와 무관하게 '저성장+고배당'이 나온다.
- 수정
  - 성장률 30% 이상 흑자 회사를 highGrowth로 받도록 상한을 없애고, 어느 규칙에도 걸리지 않으면 matureStable 대신
    '판정 보류'를 낸다.
  - turnaround는 최근 1년(TTM) 흑자이면서 직전 2년 안에 적자가 있을 때만 적용한다.
  - 마진 방향은 TTM과 최근 3년 창으로 판정한다.
  - 설명 문장은 판정에 쓴 실제 지표(매출 성장률, 영업이익률 방향, 배당성향)로 만든다(`story/narrate.py:1063 narrateLifeCycle`).
- 시험: 생애주기 규칙별 경계 시험(성장률 33% 흑자, 적자 1번 다음 2년 흑자, 판정 보류)을 더한다.
- 끝난 기준: 파마리서치는 고성장, SK하이닉스는 turnaround가 아닌 단계로 나오고, 문장에 실제 지표 숫자가 들어간다.

## 4. 금융사를 일반 기업처럼 평가한다

- 원인
  - `analysis/valuation/bankDFV.py` `calcBankDFV`(90~293줄)가 주식수를 `calcDcf`의 equityValue와 perShareValue로 역산한다
    (218~251줄). 은행은 DCF 값이 None이라 주식수를 못 구해 None을 반환하고, `_dFVDispatch.py:76 _dfvEarlyDispatch`가
    일반 기업 경로로 넘긴다. 공시 주식수(KB금융 354,687,734주)는 `_getSharesOutstanding`으로 바로 구할 수 있다.
  - 순이익을 최근 1개 분기 값으로 써서(177~185줄) ROE가 연환산되지 않는다(KB금융 2026Q3 1.76조).
  - 보고서(`story/registry.py` 550~575줄)에 금융사 분기가 없어 ROIC, 부채비율, 영업이익률을 그대로 싣는다.
    `analysis/financial/sectorKpi/`에 은행 모듈이 없다.
- 수정
  - `calcBankDFV`의 주식수를 `_getSharesOutstanding`으로 구하고, 순이익은 TTM(2번의 함수)으로 한다.
  - `_dfvEarlyDispatch`는 금융사에서 은행 모델이 실패하면 일반 기업 경로로 넘기지 않고 실패 이유를 낸다.
  - 보고서에서 금융사는 ROIC, 부채비율, 영업이익률 블록 대신 ROE, PBR, NIM, 대손비용률 블록을 쓴다.
  - `sectorKpi/`에 은행 모듈(NIM, 대손비용률, CET1 비율 중 공시에서 읽히는 것)을 더한다.
- 시험: `tests/analysis/test_bankDfvPriceIndependence.py`에 DCF 값이 None일 때 공시 주식수로 계산하는 시험,
  금융사가 일반 기업 경로로 넘어가지 않는 시험을 더한다.
- 끝난 기준: KB금융이 Excess Return 모델 적정가와 ROE, PBR 블록으로 나온다.

## 5. 할인율 계산 경로가 여러 개다

- 원인: 모델마다 할인율을 따로 계산한다.
  - `_investmentAnalysisRoic.py:17 _estimateWacc`(연간 시계열과 회귀 베타, ROIC와 dFV 기준)
  - `_proformaCore.py:139 computeCompanyWacc`(하한 4%)
  - `_valuationDcf.py` 96~104줄(베타 미지정), `_valuationOther.py` 87줄(RIM, 별도 베타)
  - `_dFVTsd.py:35 _tsdResolveWacc`와 `qualityWACC.py`, `pricetarget.py` 567줄(업종 탄력성 경로)
  - 카카오게임즈 기본 할인율이 4.3%로 낮은 원인은 아직 측정하지 않았다.
- 수정
  - 먼저 카카오게임즈 4.3%를 분해해(무위험 이자율, 베타와 그 회귀 결정계수, 위험 프리미엄, 부채 비용, 가중치) 원인을 적는다.
  - 회사마다 할인율을 한 번 계산하는 함수 하나를 두고 모든 모델이 그 값을 받는다. 적자 회사이거나 베타 회귀의
    결정계수가 낮으면 업종 베타를 쓰고, 자기자본비용에 하한을 둔다. 결과에 쓴 베타 출처를 적는다.
- 시험: `tests/analysis/test_waccHonesty.py`에 모델 간 할인율이 같은지, 베타 신뢰도가 낮을 때 업종 베타로 가는지를 더한다.
- 끝난 기준: 삼성전자 할인율이 모든 모델에서 한 값으로 나오고, 카카오게임즈 할인율이 하한 이상으로 나온다.

## 6. 매수·매도 신호를 낸다

- 원인
  - `analysis/valuation/types.py:110 opinionFromUpside`가 '강력매수' 같은 라벨을 만들고 dFV(`_dFVCalcs.py:167`),
    bankDFV(`bankDFV.py:302`), sotp(`sotp.py:326`)가 쓴다.
  - `pricetarget.py` `_classifySignal`(445~465줄)이 strong_buy~sell을, `_valuationDeepFuncs.py` 114줄의 대체 경로가
    buy, sell을 만든다. 보고서 priceTargetBlock이 '투자 신호'를 표시한다(dFVBlock은 이미 의견을 뺐다).
  - Skill OS `engines/analysis/SKILL.md` 321줄과 `operation/terminal.md` 51줄이 이 신호를 계약으로 적는다.
- 수정
  - 보고서, AI 응답, MCP 출력에서 opinion과 signal을 뺀다. 상승 여력 숫자와 범위만 싣는다.
  - 반환 키(opinion, signal)는 DEPRECATION.md 절차대로 0.12에서 `warnDeprecated`로 표시하고 0.15에서 제거한다.
    1.0.0 다음에는 유예가 6 minor로 늘어나므로 1.0.0 전에 표시를 시작한다.
  - Skill OS 두 곳을 같은 작업에서 수정한다.
- 시험: 보고서와 MCP 출력에 '매수', '매도', strong_buy 문자열이 없는지 확인하는 시험을 더한다.
- 끝난 기준: 회사 5개 보고서에 매수·매도 라벨이 없다.

## 7. KRX 상장 목록 주소가 http다

- 원인: `gather/krx/listing/krxList.py` 21줄, 30줄(Referer), 31줄과 `core/providers/dataCredentials.py:119`가 http 주소다.
- 수정: 4곳을 https로 변경한다.
- 시험: `tests/gather/krx/listing/test_krxList.py`에 주소가 https인지 확인하는 줄을 더한다.
- 끝난 기준: 상장 목록이 실제로 받아진다.

## 차례

1. 7번(KRX)과 6번(신호 제거)을 먼저 한다. 다른 수정과 겹치지 않고 공개 표면이라 1.0.0 전에 표시를 시작해야 한다.
2. 5번(할인율)과 2번(TTM)을 한다. 1, 3, 4번이 이 두 값을 입력으로 쓴다.
3. 4번(금융사)과 3번(생애주기)을 한다.
4. 1번(적정가 하나로)을 마지막에 한다. 할인율과 TTM을 반영한 값으로 dFV 신뢰도를 다시 본다.
5. 단계마다 `bash tests/test-lock.sh tests/<path> -v`로 좁게 확인하고, 끝에 `uv run python -X utf8 tests/run.py preflight`와
   회사 5개 재측정을 실행해 위 측정표와 나란히 적는다.
