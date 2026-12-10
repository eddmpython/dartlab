// 기업 페이지가 있는 회사 코드 목록. 머리글 검색 창이 회사를 기업 페이지로 보낼지 터미널로 보낼지 정할 때 받는다.
import { json } from '@sveltejs/kit';
import { companyPageCodes } from '$lib/server/companyData';
import type { RequestHandler } from './$types';

export const prerender = true;

export const GET: RequestHandler = async () => json((await companyPageCodes()).sort());
