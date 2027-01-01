import { error } from '@sveltejs/kit';
import { profileFor } from '$lib/companyStudy/companies';
import { quarterCodes, quarterStudy } from '$lib/companyStudy/quarters.server';
import type { EntryGenerator, PageServerLoad } from './$types';

export const prerender = true;
export const entries: EntryGenerator = () => quarterCodes.map((code) => ({ code }));

export const load: PageServerLoad = ({ params }) => {
	const study = quarterStudy(params.code);
	if (!study) error(404, '분기별 분석 자료를 대조하지 않은 회사입니다.');
	return { study, profile: profileFor(params.code)! };
};
