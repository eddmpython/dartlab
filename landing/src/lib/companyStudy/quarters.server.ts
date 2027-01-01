import type { QuarterStudyData } from './quarters';
import sources from './sources.json';

const files = import.meta.glob<QuarterStudyData>('./quarters/*.json', { eager: true, import: 'default' });
export const quarterCodes = Object.keys(files).map((path) => path.match(/(\w+)\.json$/)![1]);

/** 분기별 자료와, 보고서마다 확인된 원문 위치(접수번호/항목 이름)를 함께 전달합니다. */
export function quarterStudy(code: string) {
	const study = files[`./quarters/${code}.json`];
	if (!study) return null;
	const receipts = new Set(study.quarters.map(({ receipt }) => receipt));
	const links = Object.fromEntries((Object.values(sources) as string[][]).filter(([receipt]) => receipts.has(receipt)).map(([receipt, title, url]) => [`${receipt}/${title}`, url]));
	return { study, links };
}
