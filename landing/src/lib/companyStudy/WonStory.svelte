<script lang="ts">
	// 기업 한눈에 첫 화면입니다. 모든 그래프가 같은 0원 선과 같은 점을 사용하며 추가 선택 없이 스크롤로 이어집니다.
	import { base } from '$site';
	import { ChevronDown } from 'lucide-svelte';
	import { replaceParams } from '$lib/companyCondition.svelte';
	import { companyHrefs, type CompanyCondition } from '$lib/companyScreens';
	import { profiles, profileFor } from './companies';
	import { periodLabel, selection, type Study } from './study';
	import { one, wonStory } from './wonStory';
	import ProductArt from './ProductArt.svelte';
	import WonRows from './WonRows.svelte';
	import WonField from './WonField.svelte';

	let { study, condition }: { study: Study; condition: CompanyCondition } = $props();
	const profile = $derived(study.profile);
	const chosen = $derived(selection(study, condition));
	const report = $derived(chosen.report);
	const peer = $derived(chosen.peer);
	const story = $derived(report && wonStory(study, report, peer));
	const links = $derived(companyHrefs(base, profile.code, chosen));
	const top = $derived(report && report.mix.every(([, amount]) => amount >= 0) ? [...report.mix].sort((a, b) => b[1] - a[1])[0] : null);
	// 그래프 전체 너비를 점 간격으로 나눕니다. 왼쪽은 항목 이름, 오른쪽은 금액을 표시할 칸을 확보합니다.
	const left = $derived(Math.max(6, story?.left ?? 0));
	const columns = $derived(left + (story?.right ?? 0) + 5);
	const narrow = $derived((story?.width ?? 0) + 0.5);

	/** 회사마다 근거를 한 줄로 묶습니다. 보고서가 둘 이상이면 원문 이름에 연도를 표시합니다. */
	function receipts(keys: string[]) {
		const all = keys.map((key) => study.sources[key]);
		return [...new Set(all.map(([, , , code]) => code))].map((code) => {
			const sources = all.filter((source) => source[3] === code);
			const years = new Set(sources.map(([receipt]) => receipt.slice(0, 4)));
			const single = years.size === 1;
			return {
				label: `${profileFor(code)!.name}${single ? ` ${[...years][0]}년` : ''} 공시`,
				links: sources.map(([receipt, title, url]) => ({ url, text: single ? title : `${receipt.slice(0, 4)}년 ${title}` }))
			};
		});
	}
</script>

{#snippet origins(keys: string[])}
	{#each receipts(keys) as { label, links } (label)}
		<p class="origins">
			<b>{label}</b>
			{#each links as { url, text } (url)}
				<a href={url} target="_blank" rel="noopener noreferrer">{text}</a>
			{/each}
		</p>
	{/each}
{/snippet}

<div class="story" style:--left={left} style:--columns={columns} style:--narrow={narrow}>
	<section class="lead">
		<div class="split">
			<div class="art"><ProductArt appliance={profile.appliance} /></div>
			<div>
				<div class="company">
					<h1>{profile.name}</h1>
					<small>{profile.code}</small>
					<div class="picks">
						<label>
							<select aria-label="조회 기간" value={chosen.period} onchange={(e) => replaceParams({ period: e.currentTarget.value })}>
								{#each study.periods as period (period)}<option value={period}>{periodLabel(period)}</option>{/each}
							</select><ChevronDown size={14} />
						</label>
						<label>
							<select aria-label="비교할 회사" value={peer?.code ?? ''} onchange={(e) => replaceParams({ vs: e.currentTarget.value, codes: '' })}>
								{#if !peer}<option value="">비교할 회사</option>{/if}
								{#each profiles.filter((item) => item.code !== profile.code && study.reports[item.code]?.[chosen.period]) as item (item.code)}
									<option value={item.code}>{item.name} 비교</option>
								{/each}
							</select><ChevronDown size={14} />
						</label>
					</div>
				</div>
				<p class="business"><span>{profile.business}</span> {#if top}<span>매출 100원 중 {one(top[2])}원이 {top[0].replace(/ 매출$/, '')}에서 발생합니다.</span>{/if}</p>
				{#if report && !peer}<p class="business">선택한 회사의 비교 자료가 없어 {profile.name}만 표시합니다. <a href={links.compare}>기업 비교에서 확인하십시오.</a></p>{/if}
				{#if story}
					<h2>{story.lead.title[0]}<br />{story.lead.title[1]}</h2>
					<p class="why">{story.lead.detail}</p>
					<ul class="key">
						<li><i></i>매출 100원 중 1원</li>
						<li><i class="hollow"></i>아직 받지 않은 대금 1원</li>
					</ul>
				{:else}
					<p class="why">선택한 기간({chosen.period})은 분석 자료가 없습니다. 다른 기간을 선택하거나 <a href={links.viewer}>공시뷰어에서 확인하십시오.</a></p>
				{/if}
			</div>
		</div>
		{#if story}
			{#key report!.id + (peer?.id ?? '')}<WonRows groups={story.lead.groups} play />{/key}
			<p class="origins"><b>계산</b>{#each story.lead.sums as sum (sum)}<span>{sum}</span>{/each}</p>
			{@render origins(story.lead.sources)}
		{/if}
	</section>

	{#each story?.scenes ?? [] as scene (scene.question)}
		<section>
			<div class="text">
				<p class="question">{scene.question}</p>
				<h2>{scene.answer}</h2>
				<p class="why">{scene.detail}</p>
			</div>
			{#if scene.groups}<WonRows groups={scene.groups} />{/if}
			{#if scene.fields}<WonField fields={scene.fields} />{/if}
			{@render origins(scene.sources)}
		</section>
	{/each}

	<nav class="next" aria-label="같은 조건으로 이어서 분석">
		<h2>같은 회사와 기간으로 이어서 분석합니다</h2>
		<a href={links.viewer}>공시뷰어</a>
		<a href={links.terminal}>터미널</a>
		<a href={links.compare}>기업 비교</a>
		<a href={links.map}>산업지도</a>
	</nav>
</div>

<style>
	.story {
		--w: min(1152px, 100vw - 48px);
		--p: min(36px, var(--w) / var(--columns));
		max-width: 1200px;
		margin: 0 auto;
		padding: 36px 24px 88px;
		color: var(--dl-ink);
		word-break: keep-all;
	}
	h1,
	h2,
	p,
	ul { margin: 0; }
	h2 { text-wrap: balance; }
	p { text-wrap: pretty; }
	section + section { padding-top: 76px; }
	.split { display: grid; grid-template-columns: calc(var(--p) * var(--left)) minmax(0, 1fr); }
	.art { width: 176px; height: 158px; margin: 4px 0 0 -4px; }
	.company { display: flex; align-items: center; gap: 10px; min-height: 36px; }
	h1 { font-size: 24px; font-weight: 800; letter-spacing: -0.03em; }
	small { font-size: 14px; color: var(--dl-ink-dim); }
	.picks { display: flex; gap: 8px; margin-left: auto; }
	label {
		position: relative;
		display: inline-flex;
		align-items: center;
		height: 36px;
		border: 1px solid var(--dl-line-strong);
		border-radius: 999px;
		background: var(--dl-bg-raised);
	}
	label:focus-within { border-color: var(--dl-accent); }
	select {
		appearance: none;
		height: 100%;
		padding: 0 34px 0 15px;
		border: 0;
		border-radius: inherit;
		background: none;
		color: inherit;
		font: 600 14px/1 var(--dl-font-ui);
		letter-spacing: -0.01em;
		cursor: pointer;
	}
	label :global(svg) { position: absolute; right: 13px; pointer-events: none; }
	.business { margin-top: 2px; font-size: 16px; line-height: 1.6; color: var(--dl-ink-mute); }
	.lead h2 { margin-top: 20px; font-size: 46px; line-height: 1.2; font-weight: 800; letter-spacing: -0.04em; }
	.business span { display: inline-block; }
	.why { margin-top: 12px; font-size: 18px; line-height: 1.6; color: var(--dl-ink-mute); }
	.why a,
	.business a { color: var(--dl-accent); }
	.key { display: flex; flex-wrap: wrap; gap: 4px 22px; margin: 24px 0 6px; padding: 0; list-style: none; font-size: 14px; color: var(--dl-ink-mute); }
	.key li { display: flex; align-items: center; gap: 8px; }
	.key i { width: 14px; height: 14px; border-radius: 50%; background: var(--dl-accent); }
	.key .hollow { background: none; border: 2px solid var(--dl-accent); }
	.text { margin: 0 0 18px calc(var(--p) * var(--left)); }
	.question { font-size: 16px; font-weight: 700; color: var(--dl-accent); }
	.text h2 { margin-top: 4px; font-size: 30px; line-height: 1.3; font-weight: 800; letter-spacing: -0.035em; }
	.text .why { margin-top: 6px; }
	.origins {
		display: flex;
		flex-wrap: wrap;
		gap: 2px 14px;
		margin: 14px 0 0 calc(var(--p) * var(--left));
		font-size: 13px;
		line-height: 1.7;
		color: var(--dl-ink-dim);
	}
	.origins b { font-weight: 600; color: var(--dl-ink-mute); }
	.origins a { color: inherit; text-decoration: underline; text-decoration-color: var(--dl-line-strong); text-underline-offset: 3px; }
	.origins a:hover { color: var(--dl-accent); }
	.origins + :global(.origins) { margin-top: 2px; }
	.next { display: flex; flex-wrap: wrap; gap: 8px; margin: 72px 0 0 calc(var(--p) * var(--left)); }
	.next h2 { width: 100%; margin-bottom: 6px; font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }
	.next a {
		display: inline-flex;
		align-items: center;
		height: 44px;
		padding: 0 18px;
		border: 1px solid var(--dl-line-strong);
		border-radius: 10px;
		background: var(--dl-bg-raised);
		color: var(--dl-ink);
		font-size: 15px;
		font-weight: 600;
		text-decoration: none;
	}
	.next a:hover { border-color: var(--dl-accent); color: var(--dl-accent); }

	@media (max-width: 960px) {
		.story { --w: calc(100vw - 32px); --p: calc(var(--w) / var(--narrow)); padding: 14px 16px 64px; }
		section + section { padding-top: 56px; }
		.split { display: block; }
		.art { display: none; }
		.company { flex-wrap: wrap; gap: 8px; }
		h1 { font-size: 22px; }
		small { font-size: 13px; }
		label { height: 34px; }
		select { padding: 0 27px 0 12px; font-size: 13px; }
		label :global(svg) { right: 9px; }
		.picks { gap: 6px; margin-left: 0; width: 100%; }
		.business { font-size: 14px; margin-top: 6px; }
		.lead h2 { margin-top: 14px; font-size: clamp(26px, 7.7vw, 46px); line-height: 1.25; }
		.why { margin-top: 8px; font-size: 16px; line-height: 1.55; }
		.key { gap: 2px 14px; margin: 14px 0 14px; font-size: 13px; }
		.key i { width: 11px; height: 11px; }
		.text { margin: 0 0 18px; }
		.question { font-size: 15px; }
		.text h2 { font-size: 24px; }
		.origins { margin: 12px 0 0; gap: 0 12px; font-size: 12px; }
		.origins + :global(.origins) { margin-top: 4px; }
		.next { display: grid; grid-template-columns: 1fr 1fr; margin: 48px 0 0; }
		.next h2 { grid-column: 1 / -1; }
		.next a { justify-content: center; }
	}
</style>
