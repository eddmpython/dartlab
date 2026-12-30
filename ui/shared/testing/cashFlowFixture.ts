import cashFlow from '../../../tests/fixtures/cashFlow.json';

// Python과 공유하는 JSON 배열에서 분기와 금액, 선택적인 정정 정보를 검증한다.
function parseRow([quarter, amount, extra]: unknown[]): [number, number | null, Record<string, unknown>?] {
	if (typeof quarter !== 'number' || (amount !== null && typeof amount !== 'number')) {
		throw new Error('현금흐름 검산표의 분기 또는 금액 형식이 잘못되었습니다.');
	}
	if (extra === undefined) return [quarter, amount];
	if (!extra || typeof extra !== 'object' || Array.isArray(extra)) {
		throw new Error('현금흐름 검산표의 추가 항목 형식이 잘못되었습니다.');
	}
	return [quarter, amount, { ...extra }];
}

export default {
	...cashFlow,
	cases: cashFlow.cases.map((entry) => ({ ...entry, rows: entry.rows.map(parseRow) }))
};
