import { error } from '@sveltejs/kit';
import { profiles } from '$lib/companyStudy/companies';
import { companyStudy } from '$lib/companyStudy/study.server';
import type { EntryGenerator, PageServerLoad } from './$types';

export const prerender = true;
export const entries: EntryGenerator = () => profiles.map(({ code }) => ({ code }));

export const load: PageServerLoad = ({ params }) => {
	const study = companyStudy(params.code);
	if (!study) error(404, '공시 해설을 대조하지 않은 회사입니다.');
	return { study };
};
