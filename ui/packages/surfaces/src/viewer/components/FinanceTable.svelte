<script lang="ts">
	// 정량재무제표 순수 표 · 계정 행 × 기간 열. sticky 첫 열(계정)+sticky 헤더(기간), 숫자 우측정렬·천단위 콤마·음수 빨강.
	import type { FinanceStatement } from '../lib/finance/types';

	let { statement, divisor = 1 }: { statement: FinanceStatement; divisor?: number } = $props();

	const nf = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 0 });
	const fmt = (v: number | null | undefined): string => (v == null ? '-' : nf.format(Math.round(v / divisor)));
	const reasons = {
		ambiguous_filing: '공시 판본 또는 금액 미확정',
		missing_amount: '공시 금액 누락',
		missing_currency: '공시 통화 미확인',
		missing_comparable_prior: '같은 기준의 직전 누적액 미확인',
		foreign_currency: '원화 환산 근거 미확인'
	};
	function source(period: string, id: string, value: number | null | undefined) {
		const item = (statement.cashEvidence ?? statement.incomeEvidence)?.get(`${period} ${id}`);
		if (!item || (value == null) !== (item.reason != null)) return undefined;
		const parts = item.reason ? [`계산 보류 · ${reasons[item.reason]}`] : [];
		if (item.receipts.length) parts.push(`접수번호 ${item.receipts.join(' / ')}`);
		return parts.join(' · ') || undefined;
	}
</script>

<div class="ftable-scroll">
	<table class="ftable">
		<thead>
			<tr>
				<th class="corner">계정</th>
				{#each statement.periods as p (p)}<th class="period-h">{p}</th>{/each}
			</tr>
		</thead>
		<tbody>
			{#each statement.rows as row (row.accountId)}
				<tr class={{ total: row.isTotal, sub: !row.isTotal && row.depth <= 1 }}>
					<th class="acct-c" style="padding-left: {10 + row.depth * 16}px" title={row.label}>{row.label}</th>
					{#each statement.periods as p (p)}
						{const v = $derived(row.values[p])}
						<td title={source(p, row.accountId, v)} class={['val', { neg: v != null && v < 0, nil: v == null }]}>{fmt(v)}</td>
					{/each}
				</tr>
			{/each}
		</tbody>
	</table>
</div>

<style>
	/* --fin-* 토큰: 미정의 시 fallback = 기존 viewer 값. 터미널은 .dlTermFinSkin 오버라이드. */
	.ftable-scroll {
		height: 100%;
		overflow: auto;
		background: var(--fin-bg, var(--dl-tool-bg));
	}
	.ftable {
		border-collapse: separate;
		border-spacing: 0;
		font-size: 12px;
		min-width: 100%;
	}
	.ftable th,
	.ftable td {
		border-right: 1px solid var(--fin-bd-soft, var(--dl-tool-line-soft));
		border-bottom: 1px solid var(--fin-bd-soft, var(--dl-tool-line-soft));
		padding: 4px 10px;
		white-space: nowrap;
	}
	/* sticky 헤더(기간) */
	thead th {
		position: sticky;
		top: 0;
		z-index: 20;
		background: var(--fin-bg-raised, var(--dl-tool-bg-raised));
		color: var(--fin-txt-soft, var(--dl-tool-ink));
		font-weight: 600;
		text-align: right;
	}
	.period-h {
		min-width: 104px;
		font-variant-numeric: tabular-nums;
		font-family: var(--fin-mono, inherit);
	}
	/* sticky 첫 열(계정) */
	.acct-c {
		position: sticky;
		left: 0;
		z-index: 10;
		background: var(--fin-bg-acct, var(--dl-tool-bg-sunk));
		color: var(--fin-txt-soft, var(--dl-tool-ink));
		font-weight: 400;
		text-align: left;
		max-width: 280px;
		min-width: 200px;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	/* 좌상 교차(헤더+첫열 동시) */
	.corner {
		position: sticky;
		left: 0;
		top: 0;
		z-index: 30;
		text-align: left;
		min-width: 200px;
		max-width: 280px;
		background: var(--fin-bg-raised, var(--dl-tool-bg-raised));
	}
	/* 작은 화면에서도 첫 기간의 금액을 계정명과 함께 표시한다. */
	@media (max-width: 470px) {
		.corner,
		.acct-c {
			min-width: 130px;
			max-width: calc(100vw - 190px);
		}
	}
	.val {
		text-align: right;
		font-variant-numeric: tabular-nums;
		font-family: var(--fin-mono, inherit);
		color: var(--fin-val, var(--dl-tool-ink));
	}
	.val.neg {
		color: var(--dl-tool-bad);
	}
	.val.nil {
		color: var(--dl-tool-ink-dim);
	}
	/* 구조 · 총계(isTotal) 굵게+상단 보더, 소계(비총계 depth≤1) 굵게. 들여쓰기는 depth(inline padding-left). */
	tr.total .acct-c,
	tr.total .val {
		font-weight: 700;
		color: var(--dl-tool-ink-strong);
		border-top: 1px solid var(--dl-tool-line-strong);
	}
	tr.sub .acct-c,
	tr.sub .val {
		font-weight: 600;
		color: var(--dl-tool-ink-print);
	}
	tbody tr:hover .acct-c {
		background: var(--dl-tool-bg-raised);
	}
	tbody tr:hover td {
		background: rgba(var(--amber-rgb), 0.05);
	}
</style>
