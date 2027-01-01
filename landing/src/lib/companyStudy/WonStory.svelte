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
	// 주소에 여러 회사가 있으면 자료가 있는 첫 회사를 표시하고 이동 링크에는 모든 회사를 유지합니다.
	const first = $derived(condition.vs.find((code) => study.reports[code]?.[condition.period]));
	const chosen = $derived(selection(study, { ...condition, vs: first ? [first] : condition.vs }));
	const report = $derived(chosen.report);
	const peer = $derived(chosen.peer);
	const story = $derived(report && wonStory(study, report, peer));
	const links = $derived(companyHrefs(base, profile.code, { period: chosen.period, vs: condition.vs }));
	const top = $derived(report && report.mix.every(([, amount]) => amount >= 0) ? [...report.mix].sort((a, b) => b[1] - a[1])[0] : null);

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
		<p>
			<b>{label}</b>
			{#each links as { url, text } (url)}
				<a href={url} target="_blank" rel="noopener noreferrer">{text}</a>
			{/each}
		</p>
	{/each}
{/snippet}

<div class="story" style:--width={story?.width ?? 1}>
	<section class="lead">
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
			<div class="art"><ProductArt appliance={profile.appliance} /></div>
		</div>
		<p class="business">{profile.business}</p>
		{#if top}<p class="share">매출 100원 중 {one(top[2])}원이 {top[0].replace(/ 매출$/, '')}에서 발생합니다. {profile.note}</p>{/if}
		{#if report && !peer}<p class="share">선택한 회사의 비교 자료가 없어 {profile.name}만 표시합니다. <a href={links.compare}>기업 비교에서 확인하십시오.</a></p>{/if}
		{#if story}
			<h2>{story.lead.title[0]}<br />{story.lead.title[1]}</h2>
			<p class="why">{story.lead.detail}</p>
			<ul class="key">
				<li>점 하나는 매출 100원 중 1원입니다</li>
				<li><i></i>영업이익</li>
				<li><i class="hollow"></i>아직 받지 않은 대금</li>
				<li><i class="solid"></i>현금</li>
			</ul>
			{#key report!.id + (peer?.id ?? '')}<WonRows groups={story.lead.groups} play />{/key}
			<div class="basis">
				<p><b>계산</b>{#each story.lead.sums as sum (sum)}<span>{sum}</span>{/each}</p>
				{#each story.lead.notes as note (note)}<p>{note}</p>{/each}
				{@render origins(story.lead.sources)}
			</div>
		{:else}
			<p class="why">선택한 기간({chosen.period})은 분석 자료가 없습니다. 다른 기간을 선택하거나 <a href={links.viewer}>공시뷰어에서 확인하십시오.</a></p>
		{/if}
	</section>

	{#each story?.scenes ?? [] as scene (scene.question)}
		<section>
			<p class="question">{scene.question}</p>
			<h2>{scene.answer}</h2>
			<p class="why">{scene.detail}</p>
			{#if scene.groups}<WonRows groups={scene.groups} />{/if}
			{#if scene.fields}<WonField fields={scene.fields} />{/if}
			<div class="basis">
				{#each scene.notes ?? [] as note (note)}<p>{note}</p>{/each}
				{@render origins(scene.sources)}
			</div>
		</section>
	{/each}

	<nav aria-label="같은 조건으로 이어서 분석">
		<h2>같은 회사와 기간으로 이어서 분석합니다</h2>
		<a href={links.viewer}>공시뷰어</a>
		<a href={links.terminal}>터미널</a>
		<a href={links.compare}>기업 비교</a>
		<a href={links.map}>산업지도</a>
	</nav>
</div>

<style>
	.story {
		--p: min(30px, (min(1152px, 100vw - 48px) - 356px) / var(--width));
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
	section + section { padding-top: 64px; }
	.company { position: relative; display: flex; align-items: center; gap: 10px; min-height: 36px; }
	h1 { font-size: 24px; font-weight: 800; letter-spacing: -0.03em; }
	small { font-size: 14px; color: var(--dl-ink-dim); }
	.picks { display: flex; gap: 8px; margin-left: auto; }
	.art { position: absolute; right: 24px; top: 64px; width: 232px; height: 208px; }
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
	.business { margin-top: 10px; font-size: 22px; line-height: 1.45; font-weight: 700; letter-spacing: -0.03em; }
	.share { margin-top: 2px; font-size: 16px; line-height: 1.6; color: var(--dl-ink-mute); }
	.lead h2 { margin-top: 24px; font-size: 46px; line-height: 1.2; font-weight: 800; letter-spacing: -0.04em; }
	.why { margin-top: 8px; font-size: 18px; line-height: 1.6; color: var(--dl-ink-mute); }
	.lead .why { margin-top: 12px; }
	p a { color: var(--dl-accent); }
	.key { display: flex; flex-wrap: wrap; gap: 4px 20px; margin: 20px 0 10px; padding: 0; list-style: none; font-size: 14px; color: var(--dl-ink-mute); }
	.key li { display: flex; align-items: center; gap: 7px; }
	.key i { width: 14px; height: 14px; border-radius: 50%; background: var(--dl-accent); }
	.key .hollow { background: none; border: 2px solid var(--dl-accent); }
	.key .solid { background: var(--dl-ink); }
	.question { font-size: 16px; font-weight: 700; color: var(--dl-accent); }
	section h2 { margin-top: 4px; font-size: 30px; line-height: 1.3; font-weight: 800; letter-spacing: -0.035em; }
	.basis { display: grid; gap: 2px; margin-top: 16px; }
	.basis p { display: flex; flex-wrap: wrap; gap: 0 14px; font-size: 13px; line-height: 1.75; color: var(--dl-ink-dim); }
	.basis b { font-weight: 600; color: var(--dl-ink-mute); }
	.basis a { color: inherit; text-decoration: underline; text-decoration-color: var(--dl-line-strong); text-underline-offset: 3px; }
	.basis a:hover { color: var(--dl-accent); }
	nav { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 64px; }
	nav h2 { width: 100%; margin-bottom: 6px; font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }
	nav a {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		height: 44px;
		padding: 0 18px;
		border: 1px solid var(--dl-line-strong);
		border-radius: 10px;
		background: var(--dl-bg-raised);
		color: var(--dl-ink);
		font-size: 16px;
		font-weight: 600;
		text-decoration: none;
	}
	nav a:hover { border-color: var(--dl-accent); color: var(--dl-accent); }

	@media (max-width: 960px) {
		.story { --p: calc((100vw - 32px) / (var(--width) + 0.5)); padding: 16px 16px 64px; }
		section + section { padding-top: 60px; }
		.company { flex-wrap: wrap; gap: 8px; padding-right: 92px; }
		.art { right: 0; top: -2px; width: 88px; height: 80px; }
		small { font-size: 13px; }
		.picks { gap: 6px; margin-left: 0; width: 100%; }
		select { padding: 0 26px 0 12px; font-size: 13px; }
		label :global(svg) { right: 9px; }
		.business { margin-top: 12px; font-size: 16px; }
		.share { font-size: 14px; }
		.lead h2 { margin-top: 16px; font-size: clamp(24px, 7.5vw, 46px); line-height: 1.25; }
		.why,
		.lead .why { margin-top: 8px; font-size: 16px; line-height: 1.55; }
		.key { gap: 2px 14px; margin: 14px 0 0; font-size: 13px; }
		.key li:first-child { width: 100%; }
		.key i { width: 11px; height: 11px; }
		.question { font-size: 16px; }
		section h2 { font-size: 24px; }
		.basis { gap: 4px; margin-top: 12px; }
		.basis p { gap: 0 12px; font-size: 12px; }
		nav { display: grid; grid-template-columns: 1fr 1fr; }
		nav h2 { grid-column: 1 / -1; }
	}
	/* 좁은 휴대폰에서는 선택 칸과 겹치는 제품 그림을 제외합니다. */
	@media (max-width: 371px) {
		.company { padding-right: 0; }
		.art { display: none; }
	}
</style>
