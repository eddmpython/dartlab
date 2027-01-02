<script lang="ts">
	// 결론 한 줄(lead)과 이유(text)를 먼저 표시하고, 공시 원문과 계산 기준(small)은 작은 글자로 이어서 표시합니다.
	// 금액은 공시한 기간마다 나란히 표시하고, 문장은 이전 표기를 흐리게, 이 보고서의 표기를 진하게 표시합니다.
	import { keep, pieces, show, type Amounts, type Cell } from './quarters';

	let { cell, lead, text, small, links }: { cell: Cell; lead?: string; text?: string; small: (string | undefined)[]; links: Record<string, string> } = $props();
	/** 기간이 같은 금액은 표 하나로 결합하고 문장은 그대로 표시합니다. */
	const parts = $derived.by(() => {
		const list: (string | { when: string[]; rows: Amounts[] })[] = [];
		for (const line of cell.origin) {
			const before = list.at(-1);
			const when = typeof line === 'string' ? [] : line.at.map(([period]) => period);
			if (typeof line === 'string') list.push(line);
			else if (typeof before === 'object' && `${before.when}` === `${when}`) before.rows.push(line);
			else list.push({ when, rows: [line] });
		}
		return list;
	});
	/** 연초부터 누적한 두 금액은 차이가 분기 금액이므로 차이를 함께 표시합니다. */
	const moved = (when: string[]) => when.length === 2 && when.every((period) => period.startsWith('1~'));
	const gap = (at: Amounts['at']) => { const [before, now] = at.map(([, value]) => Number(value.replaceAll(',', '').replace('−', '-'))); return show(now - before); };
	const unit = $derived([...new Set(cell.origin.flatMap((line) => (typeof line === 'string' ? [] : [line.unit ?? '백만 원'])))].join(', '));
	const extra = $derived(small.filter(Boolean).join(' '));
</script>

{#if lead}<p class="lead">{keep(lead)}</p>{/if}
{#if text}<p class="text">{keep(text)}</p>{/if}
<div class="origin">
	<p><b>공시 원문</b>{#if unit}&ensp;단위: {unit}{/if}</p>
	{#each parts as part, i (i)}
		{#if typeof part === 'string'}
			<p>{#each pieces(part) as { kind, text }, k (k)}{#if kind === '⟨'}<del>{text}</del>{' '}{:else if kind === '⟦'}<ins>{text}</ins>{:else}{text}{/if}{/each}</p>
		{:else}
			<table>
				<thead><tr><th></th>{#each part.when as when (when)}<th>{when}</th>{/each}{#if moved(part.when)}<th>차이</th>{/if}</tr></thead>
				<tbody>
					{#each part.rows as { name, at } (name)}
						<tr><th>{name}</th>{#each at as [when, value] (when)}<td>{value}</td>{/each}{#if moved(part.when)}<td class="gap">{gap(at)}</td>{/if}</tr>
					{/each}
				</tbody>
			</table>
		{/if}
	{/each}
	{#if extra}<p>{keep(extra)}</p>{/if}
	<p class="from">{#each cell.sources as title (title)}<a href={links[title]} target="_blank" rel="noopener noreferrer">{title}</a>{/each}</p>
</div>

<style>
	p { margin: 0; }
	.lead, .text { max-width: 720px; font-size: 18px; line-height: 1.75; letter-spacing: -0.02em; text-wrap: pretty; }
	.lead { font-weight: 700; }
	.origin { display: grid; gap: 10px; max-width: 720px; margin-top: 20px; font-size: 14px; line-height: 1.7; letter-spacing: -0.01em; overflow-wrap: anywhere; color: var(--dl-ink-dim); }
	b { font-weight: 600; }
	/* 금액은 항목의 이름과 가까운 위치에 기간 순서로 맞추고, 첫 표의 기간은 제목과 같은 줄에 표시합니다. */
	table { width: fit-content; max-width: 100%; border-collapse: collapse; line-height: 1.5; font-variant-numeric: tabular-nums; }
	th { padding: 2px 0; font-weight: 400; text-align: left; }
	thead th:not(:first-child), td { padding-left: 28px; text-align: right; white-space: nowrap; }
	td { color: var(--dl-ink-mute); }
	.gap { font-weight: 600; color: var(--dl-ink); }
	del { color: var(--dl-ink-faint); }
	ins { font-weight: 600; text-decoration: none; color: var(--dl-ink); }
	.from { display: flex; flex-wrap: wrap; gap: 0 14px; }
	a { color: inherit; text-decoration: underline; text-decoration-color: var(--dl-line-strong); text-underline-offset: 3px; }
	a:hover { color: var(--dl-accent); }

	@media (max-width: 720px) {
		.lead, .text { font-size: 17px; line-height: 1.7; }
		.origin { margin-top: 16px; }
		thead th:not(:first-child), td { padding-left: 14px; }
	}
</style>
