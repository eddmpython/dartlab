<script lang="ts">
	import { margin, number, yearOf, periodLabel, type Report, type Study } from './study';
	import { profileFor } from './companies';

	let { study, reports }: { study: Study; reports: Report[] } = $props();
	const year = $derived(yearOf(reports[0]));
	const restated = $derived(year === 2026 && reports.some((r) => r.code === '284740'));
	const keys = { sales: '매출액', op: '영업이익', margin: '영업이익률', net: '분기순이익', cash: '영업활동 현금흐름' } as const;
	const metrics = Object.keys(keys) as (keyof typeof keys)[];
</script>

{#snippet origin(key: string, label: string)}
	<a href={study.sources[key][2]} target="_blank" rel="noopener noreferrer" title={study.sources[key][1]}>{label}</a>
{/snippet}

<section id="financial65">
	<h2>매출·재무제표</h2>
	<p>연결 기준 · 단위 억 원 · 영업이익률은 영업이익을 매출액으로 나눈 비율입니다.</p>
	{#each [0, 1] as index}
		<table>
			<thead><tr><th>{year - index}년 1~9월</th>
				{#each reports as r}<th>{profileFor(r.code)?.name}</th>{/each}
			</tr></thead>
			<tbody>
				{#each metrics as key}
					<tr class={{ highlight: key === 'margin' }}><th>{keys[key]}</th>
						{#each reports as r}
							<td>{@render origin(r.id + (key === 'cash' ? '/cf' : '/isheet'), key === 'margin' ? number(margin(r, index), 2) + '%' : number(r.stats[key][index] / 1e8))}</td>
						{/each}
					</tr>
				{/each}
			</tbody>
		</table>
	{/each}
	<p>두 기간 모두 {year}년 분기보고서의 반올림 전 금액으로 계산합니다. 숫자를 선택하면 공시 원문으로 이동합니다.</p>
	{#if restated}
		<p>쿠쿠홈시스의 2025년 1~9월 영업이익은
			{@render origin(study.reports['284740']['2025Q3'].id + '/isheet', '최초 공시액 1,251억 원')}에서
			{@render origin(study.reports['284740']['2026Q3'].id + '/isheet', '재작성 금액 1,288억 원')}으로 변경됐습니다. 전년 비교에는 재작성 금액을 적용했습니다.</p>
	{/if}
	<div class={{ pair: reports.length > 1 }}>
		{#each reports as report}
			<div>
				<h3>{profileFor(report.code)?.name} · {periodLabel(report.period)}</h3>
				<table>
					<caption>주요 제품 및 서비스 · 매출 구성</caption>
					<thead><tr><th>구분</th><th>매출액</th><th>비중</th></tr></thead>
					<tbody>
						{#each report.mix as [label, value, share]}
							<tr><th>{label}</th><td>{@render origin(report.id + '/mix', number(value / 100))}</td>
								<td>{@render origin(report.id + '/mix', number(share, report.code === '284740' ? 2 : 1) + '%')}</td></tr>
						{/each}
						<tr class="highlight"><th>합계</th><td>{@render origin(report.id + '/isheet', number(report.total / 100))}</td><td>100%</td></tr>
					</tbody>
				</table>
				<p>{profileFor(report.code)?.note} 반올림에 따라 항목의 합계에 차이가 발생할 수 있습니다.</p>
				<table>
					<caption>영업활동 현금흐름의 조정 내역</caption>
					<tbody>
						{#each report.operating as [label, amount, source]}
							<tr><th>{label}</th><td>{@render origin(source, number(amount / 1e8, 2))}</td></tr>
						{/each}
					</tbody>
				</table>
				{#if report.code === '021240'}<p>금융리스채권 변동액은 영업활동으로 인한 자산부채의 변동에 포함되므로 합산하지 않습니다.</p>{/if}
				<table>
					<caption>투자활동 및 재무활동 현금흐름 · 1~9월</caption>
					<thead><tr><th>항목</th><th>{year - 1}년</th><th>{year}년</th></tr></thead>
					<tbody>
						{#each report.cfRows as [label, current, previous]}
							<tr><th>{label}</th><td>{@render origin(report.id + '/cf', number(previous / 1e8, 2))}</td><td>{@render origin(report.id + '/cf', number(current / 1e8, 2))}</td></tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/each}
	</div>
	<a href="#study65">질문 검색으로 이동</a>
	<a href="#companyContent">기업 콘텐츠·실적</a>
</section>

<style>
	section { background: var(--dl-mkt-card); padding: 28px; border: 1px solid var(--dl-line); border-radius: 16px; margin: 32px 0; scroll-margin-top: 72px; }
	h2, h3 { font-weight: 720; letter-spacing: -.035em; }
	h2 { font-size: 1.42rem; }
	h3 { font-size: 1.125rem; margin-top: 28px; }
	p { font-size: .9rem; color: var(--dl-ink-mute); margin-top: 8px; }
	a { color: var(--dl-accent); text-underline-offset: 4px; }
	a:hover { text-decoration: underline; }
	section > a { display: inline-flex; align-items: center; min-height: 44px; margin: 16px 16px 0 0; font-size: .875rem; }
	.pair { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 26px; }
	table { width: 100%; margin-top: 22px; text-align: right; font-size: .95rem; }
	caption { text-align: left; font-weight: 650; padding-bottom: 8px; }
	th, td { padding: 0 12px; border-bottom: 1px solid var(--dl-line); height: 44px; }
	th:first-child { text-align: left; }
	th { font-weight: 600; }
	td a { display: inline-flex; align-items: center; justify-content: end; min-height: 44px; min-width: 44px; color: inherit; text-decoration: underline; text-decoration-color: var(--dl-line-strong); }
	thead { background: var(--dl-mkt-bg); }
	.highlight { color: var(--dl-accent); background: var(--dl-accent-soft); font-weight: 650; }
	@media (max-width: 900px) { .pair { grid-template-columns: 1fr; } }
	@media (max-width: 650px) { section { padding: 14px; } th, td { padding: 0 3px; } table { font-size: .835rem; } }
</style>
