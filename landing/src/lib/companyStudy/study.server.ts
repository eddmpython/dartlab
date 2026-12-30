import { profileFor } from './companies';
import type { Report, Source, Study } from './study';
import questions from './questions.json';
import citations from './sources.json';

// 검토한 공시 해설만 빌드 시 결합합니다. 그 외 회사의 페이지에는 이 자료를 전송하지 않습니다.
const reports: Study['reports'] = {};
const sources: Record<string, Source> = {};
for (const [key, [receipt, title, url, code]] of Object.entries(citations)) {
	const location = new URL(url);
	if (location.origin !== 'https://dart.fss.or.kr' || location.searchParams.get('rcpNo') !== receipt) {
		throw new Error('공시 접수번호 확인 필요 ' + key);
	}
	sources[key] = [receipt, title, url, code];
}
const files = import.meta.glob<Omit<Report, 'code' | 'period'>>('./reports/*.json', { eager: true, import: 'default' });
for (const [file, data] of Object.entries(files)) {
	const match = file.match(/\/(\d{6})-(\d{4}Q3)\.json$/);
	if (!match || !profileFor(match[1])) throw new Error('공시 해설 대상 확인 필요 ' + file);
	const [, code, period] = match;
	reports[code] ??= {};
	reports[code][period] = { ...data, code, period };
}

export function companyStudy(code: string): Study | null {
	const profile = profileFor(code);
	if (!profile) return null;
	const periods = Object.keys(reports[code]).sort().reverse();
	return { profile, periods, questions, reports, sources };
}
