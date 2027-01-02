import { quarterCodes } from '$lib/companyStudy/quarters.server';
import type { PageServerLoad } from './$types';

export const prerender = true;

/** 분석 질문의 답까지 정리한 회사는 그 회사의 시안으로 이동합니다. */
export const load: PageServerLoad = () => ({ studies: quarterCodes });
