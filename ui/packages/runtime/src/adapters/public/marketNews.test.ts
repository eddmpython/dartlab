// 실제 DataCore의 목록 요청, 캐시, 시장 뉴스 소스를 함께 검증한다.
import { describe, it, expect, vi } from 'vitest';
import { createDataCore } from '../../data/fetch/request';
import { loadMarketNews } from './sources/marketNewsSource';

describe('loadMarketNews', () => {
	const now = new Date('2026-12-27T01:00:00+09:00');
	const file = (day: number) => `news/public/rss/KR/2026-12-${day}.parquet`;

	function setup(response: () => Response) {
		const queries: string[][] = [];
		const core = createDataCore({
			fetchFn: async (url, init) => {
				if (!String(url).endsWith('/paths-info/main')) return Response.json({ items: [] });
				if (init?.method === 'POST' && init.body instanceof URLSearchParams) {
					queries.push(init.body.getAll('paths'));
				}
				return response();
			}
		});
		const read = vi.spyOn(core, 'requestParquetWholeFile').mockResolvedValue([{ title: '보도', url: 'a' }]);
		return { core, queries, read };
	}

	it('최근 UTC 3일 중 실제 발행된 파일만 최신순으로 조회한다', async () => {
		const { core, queries, read } = setup(() =>
			Response.json([
				{ type: 'file', path: file(24) },
				{ type: 'file', path: file(26) },
				{ type: 'file', path: file(23) },
				{ type: 'directory', path: file(25) }
			])
		);
		const news = await loadMarketNews(core, 'KR', now);
		expect(queries).toEqual([[file(26), file(25), file(24)]]);
		expect(read.mock.calls.map(([spec]) => spec.path)).toEqual([file(26), file(24)]);
		expect(news.map((item) => item.title)).toEqual(['보도']);
	});

	it('발행 목록이 비면 파일을 추측하지 않고 시장과 UTC 날짜별로 목록을 캐시한다', async () => {
		const { core, queries, read } = setup(() => Response.json([]));
		await loadMarketNews(core, 'KR', now);
		await loadMarketNews(core, 'KR', now);
		await loadMarketNews(core, 'US', now);
		await loadMarketNews(core, 'KR', new Date('2026-12-27T00:01Z'));
		expect(queries.map(([first]) => first)).toEqual([file(26), file(26).replace('/KR/', '/US/'), file(27)]);
		expect(read).not.toHaveBeenCalled();
	});

	it('목록 서비스 장애는 경고하고 기존 파일 조회로 복구한다', async () => {
		const { core, read } = setup(() => new Response(null, { status: 400 }));
		const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
		try {
			const news = await loadMarketNews(core, 'KR', now);
			expect(warn).toHaveBeenCalledWith(expect.stringContaining('목록'), expect.any(Error));
			expect(read).toHaveBeenCalledTimes(3);
			expect(news[0]?.title).toBe('보도');
		} finally {
			warn.mockRestore();
		}
	});
});
