import { error } from '@sveltejs/kit';
import { profileFor } from '$lib/companyStudy/companies';
import { quarterCodes, quarterStudy } from '$lib/companyStudy/quarters.server';
import { companyLedger } from '$lib/server/companyData';
import type { EntryGenerator, PageServerLoad } from './$types';

export const prerender = true;
export const entries: EntryGenerator = () => quarterCodes.map((code) => ({ code }));

const company = async (code: string) => ({ code, name: profileFor(code)!.name, study: quarterStudy(code)!, ledger: await companyLedger(code) });

export const load: PageServerLoad = async ({ params }) => {
	if (!quarterCodes.includes(params.code)) error(404, '분기별 분석 자료를 대조하지 않은 회사입니다.');
	return { company: await company(params.code), peers: await Promise.all(quarterCodes.filter((code) => code !== params.code).map(company)) };
};
