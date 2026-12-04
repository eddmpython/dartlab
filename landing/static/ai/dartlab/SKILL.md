---
name: dartlab
description: 한국 DART 전자공시와 미국 SEC EDGAR 공시로 상장회사의 재무제표(손익, 재무상태, 현금흐름), 재무비율, 사업보고서 본문, 인사이트 등급을 조회한다. 회사 이름이나 종목코드로 매출, 영업이익, 부채비율, 사업의 개요 같은 공시 내용을 물으면 쓴다. Use when the user asks about financial statements, ratios or annual report text of Korean (DART) or US (EDGAR) listed companies; works through the dartlab Python package or its public read-only HTTPS API.
---

# DartLab 공시 조회

DartLab은 DART와 EDGAR 공시를 회사별 표로 정리해 둔 오픈소스다. 공시 데이터는 미리 만들어
공개 저장소에 올려 두었으므로 API 키 없이 읽을 수 있다. 길은 둘이다.

- 코드를 실행할 수 있고 패키지를 설치할 수 있으면 **파이썬 길**을 쓴다.
- 코드 실행이 없거나 네트워크가 막혀 있으면 **HTTPS 길**을 쓴다. 주소를 GET으로 열기만 하면 된다.

## 1. 파이썬 길

```python
# 설치. mcp 2.x 는 아직 맞지 않아 1.x 로 묶는다.
# pip install -q dartlab "mcp[cli]<2"

import logging
logging.getLogger("dartlab").setLevel(logging.ERROR)  # 데이터를 받을 때 나오는 경고 수천 줄을 끈다

import dartlab

dartlab.searchName("하이닉스")        # 열: 회사명, 시장구분, 종목코드, 업종, 주요제품, 상장일
c = dartlab.Company("000660")          # 한국은 6자리 종목코드, 미국은 티커("AAPL")
c.corpName

c.panel("IS")                          # 손익계산서. 열은 분기 단독 값(2026Q3, 2026Q2, ...)
c.panel("IS", freq="year")             # 연간 값. 가장 최근 열은 그해 지금까지의 누적이다
c.panel("IS", freq="ytd")              # 분기마다 그해 누적
c.panel("BS"); c.panel("CF")           # 재무상태표, 현금흐름표
c.panel("ratios")                      # 재무비율(부채비율 등)
c.panel("사업의 개요")                  # 사업보고서 본문. 셀이 XML 글이라 태그를 지우고 읽는다
```

- 결과는 polars DataFrame이다. 재무표의 첫 두 열은 `snakeId`(영문 계정 id, 예: `sales`)와 `항목`(한글 계정 이름)이다.
- 회사 하나를 처음 열 때 그 회사 파일을 내려받느라 수십 초 걸린다. 같은 회사는 두 번째부터 빠르다.
- `searchName`이 빈 결과이면 아래 HTTPS 길의 `/api/search`로 종목코드를 찾고 `Company`에 넣는다.
- 코드 실행 환경에 네트워크 허용 목록이 있으면 아래 도메인을 허용해야 한다.
  - `huggingface.co`, `*.hf.co`: 공시 데이터 파일
  - `kind.krx.co.kr`: 회사 이름 검색
  - `data.sec.gov`, `www.sec.gov`: 미국 회사
  - `pypi.org`, `files.pythonhosted.org`: 설치

## 2. HTTPS 길

기본 주소: `https://eddmpython-dartlab.hf.space`

읽기 전용 GET 주소만 쓴다. 키도 로그인도 필요 없다.

| 하려는 것 | 주소 | 답에서 볼 곳 |
|---|---|---|
| 회사 찾기 | `/api/search?q=삼성전자` | `results[].stockCode`, `corpName`, `market` |
| 재무제표 | `/api/company/{code}/show/IS` (`BS`, `CF`, `ratios`) | `payload.columns`, `payload.rows` |
| 사업보고서 목차 | `/api/company/{code}/panel/toc` | `chapters[].sections[].sectionKey`, `periods` |
| 사업보고서 본문 한 절 | `/api/company/{code}/panel?section={sectionKey}&periods=2025Q4` | `rows[].cells["2025Q4"]`, `dartUrlByPeriod` |
| 인사이트 등급 | `/api/company/{code}/insights` | `grades`, `areas`, `anomalies`, `summary` |

예:

```
https://eddmpython-dartlab.hf.space/api/search?q=하이닉스
https://eddmpython-dartlab.hf.space/api/company/000660/show/IS
https://eddmpython-dartlab.hf.space/api/company/005930/panel/toc
https://eddmpython-dartlab.hf.space/api/company/005930/panel?section=II.%20%EC%82%AC%EC%97%85%EC%9D%98%20%EB%82%B4%EC%9A%A9%E2%90%9F1.%20%EC%82%AC%EC%97%85%EC%9D%98%20%EA%B0%9C%EC%9A%94&periods=2025Q4
https://eddmpython-dartlab.hf.space/api/company/AAPL/show/IS
```

- `show/IS`의 열은 `snakeId`, `항목`, 그리고 최신 분기부터 `2026Q3`, `2026Q2`, ... 이다. 값은 **분기 단독**이다.
  연간 손익과 현금흐름은 같은 해 `Q1`~`Q4` 네 열을 더한다. 재무상태표(`BS`)는 시점 값이라 더하지 않고 `Q4` 열을 쓴다.
- `panel`은 **반드시 `section`과 `periods`를 함께** 준다. 둘 다 빼면 삼성전자 하나에 150MB가 넘게 오고, `periods`만 줘도 6MB가 넘어 대화에 담지 못한다.
  `section` 값은 목차의 `sectionKey`를 그대로 쓰고 URL 인코딩한다(장과 절 사이의 `␟` 문자는 `%E2%90%9F`).
- `panel` 본문 셀은 사업보고서 XML이다. 태그를 지우고 글자만 읽는다.
- 서버가 쉬고 있으면 첫 요청이 깨우느라 1~2분 걸릴 수 있다. 실패하면 한 번 더 연다.

## 숫자를 읽고 말하는 규칙

- 금액 단위: 한국 회사는 원, 미국 회사는 달러다. 답에는 조 원, 억 원처럼 읽기 쉬운 단위로 바꿔 쓴다.
- 숫자를 말할 때 기간을 함께 쓴다. 예: "2025년 연간 매출 333.6조 원(분기 4개 합)", "2026년 3분기 단독 매출".
- 값이 비어 있으면(null) 0으로 채우지 않는다. 그 기간 공시에 그 항목이 없다는 뜻이다.
- 출처를 보여 줄 때는 본문 답의 `dartUrlByPeriod`(DART 원문 링크)를 쓴다.
- 인사이트 등급은 공시 숫자로 계산한 참고 값이다. 특정 종목을 사라거나 팔라고 권하지 않는다.
