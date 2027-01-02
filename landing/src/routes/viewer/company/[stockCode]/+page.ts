import type { PageLoad } from './$types';
import { commonStockCode } from '@dartlab/ui-contracts';
import { loadCompanies, normalizeCompareTargets } from '@dartlab/ui-surfaces/viewer';
import { requestedCompany, splitCodes } from '$lib/companyScreens';

// 공시뷰어 · 브라우저가 HF panel 하나를 직접 읽어 온더플라이 렌더 (서버 0). 동적 종목.
export const prerender = 'auto';
export const ssr = false;

// ?vs=000660,035720 · 비교할 추가 회사(쉼표). 없으면 단일 뷰어.
export const load: PageLoad = async ({ params, url }) => {
	const requested = [params.stockCode, ...splitCodes(url.searchParams.get('vs'))];
	const companies = requested.some(commonStockCode) ? await loadCompanies() : [];
	const [{ code, notice }, ...others] = requested.map((other) => requestedCompany(other, companies));
	const targets = normalizeCompareTargets(code, others.map((other) => other.code));
	return {
		code,
		notice,
		vs: targets.vs,
		vsRejected: targets.rejected
	};
};
