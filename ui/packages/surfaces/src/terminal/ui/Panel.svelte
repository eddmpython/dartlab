<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { Bilingual, Lang, Prov } from '../lib/types';
	import { tx, PROV } from './helpers';

	interface Props {
		title: Bilingual | string;
		sub?: Bilingual | string;
		lang: Lang;
		className?: string;
		flush?: boolean;
		prov?: Prov;
		right?: Snippet;
		children: Snippet;
	}
	let { title, sub, lang, className = '', flush = false, prov, right, children }: Props = $props();
	const p = $derived(prov ? PROV[prov] : null);
</script>

<section class={'panel ' + className}>
	<header class="panelHead">
		<!-- 패널 머리는 굵은 제목 하나 · 자료 구분 배지(실데이터·파생 등) 설명은 제목에 마우스를 올리면 보인다. -->
		<span class="panelTitle" title={p ? (lang === 'en' ? p.en + ' · ' + p.t.en : p.kr + ' · ' + p.t.kr) : undefined}>{tx(title, lang)}</span>
		{#if sub}<span class="panelSub">{tx(sub, lang)}</span>{/if}
		<span class="panelRight">{#if right}{@render right()}{/if}</span>
	</header>
	<div class={'panelBody' + (flush ? ' flush' : '')}>
		{@render children()}
	</div>
</section>
