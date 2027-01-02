<script lang="ts">
	// 기업 분석의 첫 화면입니다. 회사와 분기, 비교 대상을 선택하는 줄 다음에 결론 한 문장과 이유를 표시하고, 수치는 그 아래에 이어서 표시합니다.
	import type { Snippet } from 'svelte';
	import { ArrowLeftRight } from 'lucide-svelte';
	import { page } from '$app/state';
	import { base } from '$site';
	import { replaceParams } from '$lib/companyCondition.svelte';
	import { termsOf, type Opening } from './opening';
	import { keep } from './quarters';

	interface Choice { label: string; on: boolean; change: Record<string, string> }
	// older와 newer는 이동할 분기입니다. 없으면 단추를 사용할 수 없습니다.
	let { code, name, label, older, newer, choices, said, children }: {
		code: string; name: string; label: string; older?: string; newer?: string; choices: Choice[]; said: Opening; children: Snippet;
	} = $props();
	/** 다른 회사를 선택해도 보고 있는 분기와 비교 조건을 유지합니다. */
	const search = () => {
		const kept = ['period', 'from'].map((key) => [key, page.url.searchParams.get(key)]).filter(([, value]) => value).map(([key, value]) => `&${key}=${value}`).join('');
		window.dispatchEvent(new CustomEvent('open-command-palette', { detail: { switchTo: `${base}/lab/company?sym={code}${kept}` } }));
	};
</script>

{#snippet arrow(label: string, period: string | undefined, d: string)}
	<button type="button" aria-label={label} disabled={!period} onclick={() => replaceParams({ period: period! })}><svg viewBox="0 0 24 24" aria-hidden="true"><path {d} /></svg></button>
{/snippet}

<div class="hero">
	<div class="top">
		<h1>{name} <small>{code}</small></h1>
		<button type="button" class="switch" aria-label="다른 회사" title="다른 회사" onclick={search}><ArrowLeftRight size={18} /></button>
		<div class="turn" role="group" aria-label="분기 이동">
			{@render arrow('이전 분기', older, 'm14 7-5 5 5 5')}
			<b aria-live="polite">{label}</b>
			{@render arrow('다음 분기', newer, 'm10 7 5 5-5 5')}
		</div>
		<div class="with" role="group" aria-label="비교 선택">
			<span>비교</span>
			{#each choices as { label, on, change } (label)}<button type="button" aria-pressed={on} onclick={() => replaceParams(change)}>{label}</button>{/each}
		</div>
	</div>
	<h2>{keep(said.title)}</h2>
	{#each said.reasons as reason (reason)}<p class="lead">{keep(reason)}</p>{/each}
	{#each termsOf(said) as { name, text } (name)}<p class="term"><b>{name}</b> {text}</p>{/each}
	<div class="rest">{@render children()}</div>
</div>

<style>
	h1, h2, p { margin: 0; }
	.top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 20px; padding-top: 24px; }
	h1 { font-size: 22px; line-height: 36px; font-weight: 800; letter-spacing: -0.035em; }
	h1 small { margin-left: 2px; font-size: 14px; font-weight: 400; letter-spacing: 0; color: var(--dl-ink-dim); }
	.turn, .with { display: flex; align-items: center; }
	.turn b { font-size: 16px; font-weight: 700; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }
	.turn button, .switch { display: grid; place-items: center; width: 36px; height: 36px; padding: 0; border: 0; border-radius: 999px; background: none; color: var(--dl-ink); cursor: pointer; }
	.switch { margin-left: -16px; color: var(--dl-ink-dim); }
	:is(.turn button, .switch):hover { background: var(--dl-accent-soft); color: var(--dl-accent); }
	.turn button:disabled { background: none; color: var(--dl-ink-faint); cursor: default; }
	.turn svg { width: 22px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
	.with { gap: 4px; margin-left: auto; }
	.with span { margin-right: 6px; font-size: 14px; color: var(--dl-ink-dim); }
	.with button { height: 36px; padding: 0 14px; border: 0; border-radius: 999px; background: none; color: var(--dl-ink-mute); font: 600 16px/1 var(--dl-font-ui); letter-spacing: -0.03em; white-space: nowrap; cursor: pointer; }
	.with button:hover { color: var(--dl-accent); }
	.with [aria-pressed='true'] { background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; }

	h2 { margin-top: 44px; font-size: 38px; line-height: 1.38; font-weight: 800; letter-spacing: -0.045em; text-wrap: balance; }
	.lead { font-size: 18px; line-height: 1.75; letter-spacing: -0.02em; color: var(--dl-ink-mute); text-wrap: pretty; }
	h2 + .lead { margin-top: 16px; }
	.term { font-size: 14px; line-height: 1.7; letter-spacing: -0.02em; color: var(--dl-ink-dim); text-wrap: pretty; }
	.term b { margin-right: 4px; font-weight: 600; color: var(--dl-ink-mute); }
	.lead + .term { margin-top: 14px; }
	.rest { margin-top: 36px; }

	@media (max-width: 720px) {
		.top { padding-top: 12px; gap: 4px; }
		/* 회사 이름이 길어 분기 이동이 다음 줄로 넘어가면 왼쪽부터 표시합니다. */
		.switch { margin: 0 auto 0 0; }
		.turn { margin: 0 -8px; }
		.with { flex-basis: 100%; margin: 0; }
		.with button { padding: 0 9px; }
		h2 { margin-top: 24px; font-size: 27px; }
		.lead { font-size: 17px; line-height: 1.65; }
		h2 + .lead { margin-top: 12px; }
		.lead + .lead { margin-top: 6px; }
		.rest { margin-top: 24px; }
	}
</style>
