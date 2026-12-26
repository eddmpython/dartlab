# 코드 변경의 판정 근거

[설계 유지와 재현성 검증](04-architecture-model.md)의 1단계 상세 설계 · 기준 커밋 `d76dcf657` · [구조도](../../infra/architecture/views.c4) 07, 08

**코드 변경으로 어떤 분석 결과를 신뢰할 수 없게 되었는가?** 검토자는 처음 달라진 처리 단계, 영향을 받는 조회 경로, 재현 입력을 한 번에 확인해야 한다.
아래는 검토 절차를 시험한 설계안이다. 현재 CI의 차단 조건과 제품의 반환 형식은 유지한다.
[시범 설계](06-architecture-pilot.md)는 이 절차를 적용할 때 필요한 금융 검산과 기존 오류 악화, 예외 확산, 기준 변경의 판정 방법을 정의한다.

## 1. 반영 판단과 분석 결과 검증을 분리한다

| 확인한 증거 | 변경에 대한 판단 | 분석 결과에 대한 판단 |
|---|---|---|
| 금지된 의존, 모델 참조 오류 또는 필수 표본 실패가 새로 발생하거나 기존 오류가 악화 | 수정 필요. 규칙, 호출자, 대상 또는 최초 계산 차이를 제시 | 구조 오류와 계산 실패를 구분해 기록 |
| 검사 중단, 필수 근거 누락, 기존 검사 범위 축소의 사유 미확인 | 보류. 확인이 필요한 경로를 명시 | 미확인 |
| 같은 조건에서 기존 문제만 재현되며 검사 범위 유지 | 신규 위반 검사 통과. 기존 문제와 보호 항목을 구분해 보고 | 실패한 표본은 계속 실패 |
| 필수 범위 전체에서 구조, 경로별 계산, 독립 검산과 근거 추적 통과 | 통과 | 실행한 범위에 한해 검증 완료 |

실패와 미확인이 동시에 발생하면 확인된 실패를 먼저 제시하고 미확인도 보존한다.
새 표본에서 처음 발견한 실패는 기준 커밋에도 같은 입력을 적용한다. 양쪽에서 재현되면 단계별 원인과 오차까지 비교해 기존 문제와 악화를 구분한다.
기준판 재현이 불가능하면 후보의 실패 사실과 신규 발생 여부 미확인을 함께 기록한다.
결손 입력의 명시적 차단을 기대한 표본은 사유까지 대조한다. 정상 숫자를 기대한 두 경로가 모두 차단되면 일치로 판정하지 않는다.

## 2. 기준과 후보를 같은 방법으로 관측한다

1. **검사 범위 확정.** 기준 커밋의 모델, 검사 규칙, 예외 원장, 필수 사례를 확보한다. 후보가 추가한 대상도 포함한다.
   코드 변경의 영향이 명확하면 관련 경로만 검사한다. 모델·공통 계약·경로 이동·영향 불명은 해당 경계 전체를 확인한다.
   기준 커밋이 변경되면 다시 비교한다. 검사 도구 자체를 수정하면 기준판으로도 후보를 검사하고 판정 차이를 검토한다.
2. **양쪽 소스 대조.** 각 커밋에서 추출한 [모델](../../infra/architecture/dartlab.c4)과 같은 커밋의 소스를 대조한다.
   `code` 또는 `implementedBy`로 파일을 결정하고 `entry` 선언을 확인한다. `targetOwner`가 있으면 그 요소의 파일에서 `targetEntry` 또는 담당 요소의 `entry`를 확인한다.
   파일이나 명시한 심볼이 없으면 참조 오류다. 자료 전달 화살표 자체에는 import 의무가 없다.
3. **실제 사용 확인.** 호출자에서 담당 함수까지 모듈과 심볼을 함께 추적한다. 이름이 같은 함수, import만 있는 코드, 실행되지 않은 분기는 실행 증거가 될 수 없다.
   상대 경로·별칭은 해석 후 비교한다. 동적 선택은 고정 표본의 실제 호출 기록으로 보완한다. 해석할 수 없는 필수 경로는 미확인으로 유지한다.
4. **차이 판정.** 후보에서만 관측된 위반은 신규, 양쪽에서 관측된 위반은 잔여다. 기준에서만 관측된 위반은 동일 범위를 검사한 경우에만 해소로 판정한다.
   모델에서 요소를 삭제하거나 담당을 변경하면 이전 책임의 폐지 또는 이관 근거를 확인한다. 모델 수정으로 [Guard](../../tests/audit/guard/rules.py)의 금지 규칙이나 예외를 변경할 수 없다.
5. **반영 후 유지.** [예외 원장](../../tests/audit/_baselines/dartlabGuard.json)의 기존 예외와 공개 `Company` 호환 보호 항목은 각각 대조한다.
   자동으로 후보의 위반을 원장에 추가하지 않는다. 목표 연결은 호출과 해당 동작을 모두 확인한 후 현재 연결로 변경한다.
   기존 검사를 유지하고, 신규 판정은 실제 변경에서 오탐과 누락을 확인한 후 필수화한다.

### 담당 함수가 존재해도 실행 여부는 별도 확인한다

모델의 `card.code`, `quarterly.entry`, `comparison.targetOwner`, `sensitivityTool.targetEntry`를 메모리에서 한 항목씩 존재하지 않는 값으로 변경했다.
파일 누락, 호출자 함수 누락, 담당 요소 누락, 담당 함수 누락이 각각 해당 요소에서 검출됐다. 다음 표는 원본 소스의 호출 지점을 확인한 결과다.

| 목표 경로 | 기준 소스에서 관측한 내용 | 완료 판단에 필요한 증거 |
|---|---|---|
| AI DCF → `calcDcf` | [도구](../../src/dartlab/ai/tools/dcfValuationTool.py)가 `dcfValuation` 직접 호출 | 기본 가정과 사용자 변경 가정을 구분하고 보고서와 동일 조건에서 검산 |
| AI 민감도 → `calcSensitivity` | [도구](../../src/dartlab/ai/tools/sensitivityAnalysis.py)가 `_resolveBaseFcf` 결과를 직접 처리 | 정상 격자를 반환하고 지정한 기준 셀이 DCF와 일치 |
| 회사 카드 → `supplyConcentration` | [회사 카드](../../ui/packages/surfaces/src/map/components/CompanyCard.svelte)에 호출식 존재 | 결측 표시와 산업별 단위는 각각 확인 |
| 기업 비교표 → `supplyConcentration` | [비교표](../../landing/src/routes/compare/+page.svelte)가 HHI 원값을 직접 표시 | 미관측 회사가 순위 계산에서 제외되는지 확인 |

실제 변경 `42c74a9dd^..42c74a9dd`에서 회사 카드는 `hhiBucket`을 공유 함수 호출로 변경했고 비교표는 변경하지 않았다.
이 변경으로 카드의 호출을 확인할 수 있다. 두 화면 전체의 전환 완료는 입증되지 않는다.

## 3. 줄 번호에 따른 오판 방지

[Guard Index](../../tests/audit/guard/indexer.py)의 `ModuleRecord.imports`에서 각 참조를 구분한다.
의존 위반은 **규칙, 호출 파일, 대상 모듈, 종류, 실행 시점**으로 식별한다. 함수 위임을 검사할 때는 호출자와 대상의 심볼도 포함한다.
줄 번호는 원인 코드로 이동하는 용도로만 사용한다. 파일 이동은 이전 경로와 새 경로의 대응 및 책임 유지가 확인된 경우에만 동일 항목으로 비교한다.

가상 `gather/x.py`의 첫 줄에 `import dartlab.scan.x`가 있는 상태를 기준으로 [기존 비교 함수](../../tests/audit/guard/baseline.py)에 위반 하나를 등록해 시험했다.
아래 두 열의 순서는 **신규 / 잔여 / 해소**다. 기존 열은 `checkImportDirection`과 `compareBaseline`의 조합에만 해당한다.

| 변경 | 기존 판정 | 제안 판정 |
|---|---|---|
| 앞에 빈 줄 추가 | 1 / 0 / 1 | 0 / 1 / 0 |
| 같은 줄에서 `dartlab.scan.y`로 변경 | 0 / 1 / 0 | 1 / 0 / 1 |
| 같은 줄에 `dartlab.company.y` 추가 | 0 / 2 / 0 | 1 / 1 / 0 |
| 허용된 `dartlab.core.x`로 변경 | 0 / 0 / 1 | 0 / 0 / 1 |
| 대상을 결정할 수 없는 동적 import로 변경 | 0 / 0 / 1 | 미확인, 해소 보류 |

<details>
<summary>판정 예제 실행 방법</summary>

저장소 루트에서 각 Python 예제를 `uv run --no-sync python -X utf8 -`의 표준 입력으로 실행한다.
이 예제는 가상 파일의 모듈 이름이 명시된 최상위 import와 동적 대상 미확인만 다룬다. 실제 원장을 수정하지 않는다.
상대 참조, `from dartlab import scan`, 지연 호출의 예외 확산은 이 예제로 판정할 수 없다. 시범 설계의 별도 검사가 필요하다.

```python
import ast
import sys

sys.path.insert(0, "tests/audit")
from guard.indexer import DYNAMIC_UNKNOWN, LAYER_OF, ModuleRecord, extractImports
from guard.rules import checkImportDirection


def observations(source):
    keys = set()
    for ref in extractImports(ast.parse(source)):
        if ref.module == DYNAMIC_UNKNOWN:
            return None
        record = ModuleRecord("src/dartlab/gather/x.py", "dartlab.gather.x",
                              "gather", LAYER_OF["gather"], (ref,))
        for issue in checkImportDirection([record]):
            keys.add((issue.rule, record.path, ref.module, ref.kind, ref.phase))
    return keys


base = "import dartlab.scan.x"
before = observations(base)
assert len(before) == 1
for source, expected in [
    ("\n" + base, (0, 1, 0)),
    ("import dartlab.scan.y", (1, 0, 1)),
    (base + ", dartlab.company.y", (1, 1, 0)),
    ("import dartlab.core.x", (0, 0, 1)),
    ("import importlib\nimportlib.import_module(name)", None),
]:
    after = observations(source)
    actual = None if after is None else (
        len(after - before), len(after & before), len(before - after)
    )
    assert actual == expected, (source, actual)
```

</details>

## 4. 동일한 오답을 판별하는 독립 검산

[공통 결과](../../src/dartlab/synth/lensContract.py)에 `claims`가 있으면 `comparisonKey`, 기간, 기준, 단위, 원값과 근거 참조를 우선 활용한다.
개별 결과에 없는 출처는 실제 입력 기록에서 확인한다. 비교에 필요한 자료 판본과 가정이 확정되지 않으면 검증을 보류한다.
다른 기본값을 적용한 경우는 입력 불일치다. 사용자가 명시한 조건 변경은 별도 시나리오로 비교한다.
숫자와 결측 상태를 연도별로 먼저 대조하고 최종값을 비교한다. 시험 결과는 기존 제품 상태와 분리한다.

**가상 기업에 5년간의 추정 잉여현금흐름을 제공했다.** 단위는 원, 할인율 10%, 영구성장률 3%, 주식 수 10주, 순차입금과 비지배지분은 0원이다.
연간 현금흐름을 연도별로 할인하고, 5년 차 금액으로 계산한 잔존가치를 할인해 합산한 후 주식 수로 나눈다.

| 1~5년 차 입력 | DCF에 적용된 금액 | DCF 주당 가치 | 민감도 기준 셀 | 독립 검산 |
|---|---|---:|---:|---:|
| 100, 150, 200, 300, 400 | 입력과 동일 | 447.297706 | 447.297706 | 447.297706 |
| 100, 0, 200, 300, 400 | 100, 200, 300, 400, 412 | 477.482022 | 477.482022 | 434.901012 |

첫 차이는 2년 차다. [전망 기간 계산](../../src/dartlab/analysis/valuation/_dcfInputs.py)의 `_projectFcf`가 0원을 제외하면서 3년 차 금액을 2년 차에 적용한다.
[민감도 표](../../src/dartlab/analysis/valuation/_dcfRelative.py)도 같은 DCF 함수를 호출해 동일한 차이가 발생한다.
이는 두 계산 함수에 대한 측정이다. 보고서·AI·MCP의 전체 실행이나 실제 회사에 대한 가격 영향은 이 시험에서 확인할 수 없다.

**결측 대조군.** 3년 표본에서 [추정재무제표](../../src/dartlab/analysis/financial/_forecastCalcsScenarios.py)의 `years`를 고정했다.
2년 차가 결측이면 [입력 변환](../../src/dartlab/analysis/financial/_valuationDcf.py)의 `_proformaFcf`에서 이미 `[100, 200]`으로 단축된다.
2년 차가 0원이면 변환 단계에서 `[100, 0, 200]`을 유지한다. 다음 전망 기간 계산은 두 경우 모두 `[100, 200, 206]`을 반환했다.

제안 경로는 원본 `yearOffset`을 기준으로 금액과 상태를 유지한다. 0원은 해당 연도의 값으로 사용한다.
중간 연도가 결측이면 연도와 결손 사유를 표시한다. 별도 추정 근거가 없으면 평가를 보류한다.
마지막 연도 이후의 연장 가정은 중간 결측 처리와 구분한다.

<details>
<summary>5년 표본 재현 방법</summary>

아래 계산은 기준 커밋에서 첫 표본에 대해 독립 검산 `True`, 두 번째 표본에서 `False`를 출력한다.
수정 후에는 두 표본 모두 `True`이고 전망 금액도 입력과 일치해야 한다. 허용 오차는 이 가상 표본에 한정한다.

```python
from dartlab.analysis.valuation.dcf import dcfValuation
from dartlab.analysis.valuation._dcfRelative import sensitivityAnalysis
from dartlab.core.utils.extract import AnnualSeries

series = AnnualSeries({
    "IS": {"sales": [40000] * 4},
    "CF": {"operating_cashflow": [2000] * 4,
           "purchase_of_property_plant_and_equipment": [-1000] * 4},
    "BS": {"shortterm_borrowings": [0] * 4, "cash_and_cash_equivalents": [0] * 4},
})

for flows in ([100, 150, 200, 300, 400], [100, 0, 200, 300, 400]):
    args = dict(shares=10, discountRate=10, proformaFCF=flows)
    result = dcfValuation(series, terminalGrowth=3, **args)
    table = sensitivityAnalysis(series, **args)
    cell, = [cell for cell in table.grid if cell["wacc"] == 10 and cell["terminalGrowth"] == 3]
    pv = sum(f / 1.1**year for year, f in enumerate(flows, 1))
    reference = (pv + flows[-1] * 1.03 / 0.07 / 1.1**5) / 10
    observed = result.perShareValue
    print(flows, result.fcfProjections, observed, cell["perShareValue"], reference)
    assert abs(observed - cell["perShareValue"]) <= 1e-6
    print("독립 검산", abs(observed - reference) <= 1e-6)
```

</details>
