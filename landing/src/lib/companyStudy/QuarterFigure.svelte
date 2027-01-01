<script lang="ts">
	// 질문이 묻는 값을 표시하는 그래프 여섯 종류입니다. 한 질문의 네 분기는 같은 눈금을 사용합니다.
	// change·flow: 기준선 위아래 막대, share: 전체를 100으로 본 막대, cover: 필요한 금액을 채운 정도, promise: 약속 이행 여부, count: 점의 개수
	import type { Cell, Figure } from './quarters';

	let { figure, cell, row }: { figure: Figure; cell: Cell; row: Cell[] } = $props();
	const amounts = $derived(row.flatMap(({ items }) => items.map(([, amount]) => amount)));
	const top = $derived(Math.max(0, ...amounts));
	const bottom = $derived(-Math.min(0, ...amounts));
	const [first, second] = $derived(cell.items);
</script>

{#if figure === 'change' || figure === 'flow'}
	{#if cell.label}<p class="what">{cell.label[0]}</p><p class="level">{cell.label[1]}</p>{/if}
	<div class={['bars', { oneway: !top || !bottom }]} style:--top={top} style:--range={top + bottom}>
		{#each cell.items as [name, amount, text] (name)}
			<div class={[amount < 0 ? 'down' : 'up', { plan: name.endsWith('예정') }]} style:--size={Math.abs(amount)}>
				{#if amount}<i></i>{/if}<b>{text}</b><span>{name}</span>
			</div>
		{/each}
	</div>
{:else if figure === 'share'}
	<div class="share">
		<div class="pile">{#each cell.items as [name, amount] (name)}<i style:--size={amount}></i>{/each}</div>
		<div class="names">
			{#each cell.items.slice(1).reverse() as [name, , text] (name)}<p><b>{text}</b> {name}</p>{/each}
			<p class="level">{first[2]}<small>{first[0]}</small></p>
		</div>
	</div>
{:else if figure === 'cover'}
	<div class="cover" style:--need={first[1] / top} style:--have={second[1] / first[1]}>
		<div class="tub"><i></i><b>{cell.label?.[1]}</b></div>
		<p class="whole">{first[0]}<b>{first[2]}</b></p>
		<p class="filled">{second[0]}<b>{second[2]}</b></p>
	</div>
{:else if figure === 'promise'}
	{#each cell.items as [name, done, text] (name)}
		<div class={['promise', { done }]}>
			<svg viewBox="0 0 24 24" aria-hidden="true">{#if done}<path d="m6.500 12.500 3.700 3.700 7.300-8" />{/if}</svg>
			<p>{name}<b>{text}</b></p>
		</div>
	{/each}
{:else}
	<p class="what">{first[0]}</p>
	<p class="level">{first[2]}<small>{second[0]} {second[2]}</small></p>
	<svg class="dots" viewBox="0 0 64 {Math.ceil(top / 32) * 2}" aria-hidden="true">
		{#each Array(first[1]) as _, i (i)}<circle class={{ new: i >= first[1] - second[1] }} cx={(i % 32) * 2 + 1} cy={Math.floor(i / 32) * 2 + 1} r=".8" />{/each}
	</svg>
{/if}

<style>
	p { margin: 0; }
	.level { margin-bottom: 6px; font-size: 22px; line-height: 1.25; font-weight: 800; letter-spacing: -0.04em; color: var(--on-ink); }
	.what { font-size: 13px; line-height: 1.4; letter-spacing: -0.03em; color: var(--dl-ink-mute); }
	.level small { display: block; font-size: 14px; font-weight: 700; letter-spacing: -0.02em; }

	/* 기준선은 모든 분기에서 같은 높이에 있고 열 사이를 이어 지납니다. 이름은 막대의 반대쪽에 표시합니다. */
	.bars { --unit: calc((var(--h) - 64px) / var(--range)); --base: calc(var(--top) * var(--unit) + 22px); position: relative; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); height: var(--h); }
	.bars::before { content: ''; position: absolute; top: var(--base); left: 0; right: calc(-1 * var(--gap)); border-top: 1px solid var(--dl-ink-dim); }
	.bars div { position: relative; text-align: center; white-space: nowrap; }
	.bars :is(i, b, span) { position: absolute; left: 50%; translate: -50%; }
	.bars i { width: min(72%, 56px); height: max(2px, calc(var(--size) * var(--unit))); }
	.up i { bottom: calc(100% - var(--base)); border-radius: 5px 5px 0 0; background: var(--on); }
	.down i { top: calc(var(--base) + 1px); border-radius: 0 0 5px 5px; background: var(--off); }
	.oneway .down i { background: var(--on); }
	.bars .plan i { border: 2px dashed var(--off); border-top: 0; background: none; }
	.bars b { font-size: clamp(12px, 9cqi, 14px); font-weight: 800; letter-spacing: -0.04em; font-variant-numeric: tabular-nums; color: var(--on-ink); }
	.up b { bottom: calc(100% - var(--base) + var(--size) * var(--unit) + 2px); }
	.down b { top: calc(var(--base) + var(--size) * var(--unit) + 3px); }
	.bars span { font-size: 13px; letter-spacing: -0.03em; color: var(--dl-ink-mute); }
	.up span { top: calc(var(--base) + 4px); }
	.down span { bottom: calc(100% - var(--base) + 3px); }

	.share { display: flex; gap: 10px; height: var(--h); }
	.pile { flex: none; display: flex; flex-direction: column-reverse; gap: 2px; width: 52px; border-radius: 6px; overflow: hidden; }
	.pile i { flex: var(--size) 0 0; background: var(--on); }
	.pile i:nth-child(2) { background: var(--mid); }
	.pile i:nth-child(3) { background: var(--off); }
	.names { display: flex; flex-direction: column; font-size: 13px; line-height: 1.35; letter-spacing: -0.03em; white-space: nowrap; color: var(--dl-ink-mute); }
	.names b { font-weight: 700; color: var(--on-ink); }
	.names .level { margin: auto 0; }

	.cover { position: relative; display: flex; align-items: flex-end; height: var(--h); }
	.tub { position: relative; flex: none; width: 62px; height: calc(var(--need) * var(--h)); border: 2px solid var(--on); border-top-style: dashed; border-radius: 3px 3px 10px 10px; overflow: hidden; }
	.tub i { position: absolute; inset: auto 0 0; height: calc(var(--have) * 100%); background: var(--on); }
	.tub b { position: absolute; left: 0; right: 0; bottom: calc(var(--have) * 100% + 3px); text-align: center; font-size: 18px; font-weight: 800; letter-spacing: -0.04em; color: var(--on-ink); }
	.cover p { position: absolute; left: 72px; font-size: 13px; line-height: 1.35; letter-spacing: -0.03em; white-space: nowrap; color: var(--dl-ink-mute); }
	.cover p b { display: block; font-size: 14px; font-weight: 800; color: var(--on-ink); }
	.whole { top: calc((1 - var(--need)) * var(--h)); }
	.filled { bottom: 0; }

	.promise { display: flex; align-items: center; gap: 9px; min-height: 64px; }
	.promise svg { flex: none; width: 34px; height: 34px; border: 2px solid var(--on); border-radius: 50%; fill: none; stroke: var(--dl-mkt-card); stroke-width: 2.800; stroke-linecap: round; stroke-linejoin: round; }
	.promise.done svg { background: var(--on); }
	.promise:not(.done) svg { border-style: dashed; }
	.promise p { font-size: 13px; line-height: 1.4; letter-spacing: -0.03em; color: var(--dl-ink-mute); }
	.promise b { display: block; font-size: 15px; font-weight: 800; color: var(--on-ink); }

	.dots { display: block; width: min(100%, 176px); margin-top: 8px; }
	.dots circle { fill: var(--soft); }
	.dots .new { fill: var(--off); }
</style>
