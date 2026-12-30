<script lang="ts">
	import { onMount, tick, untrack } from 'svelte';
	import { page } from '$app/state';
	import { base } from '$site';
	import { Building2, Globe, Info, ChartColumn, Users, TrendingUp, BookOpen, Star, Search, Link, Calendar, Columns2, ChevronDown } from 'lucide-svelte';
	import { replaceParams } from '$lib/companyCondition.svelte';
	import { companyHrefs, type CompanyCondition } from '$lib/companyScreens';
	import { watchlist } from '$lib/stores/map/watchlist.svelte';
	import { profiles, profileFor } from './companies';
	import { areas, marginGap, matchQuestion, methodFor, number, periodLabel, selection, states, type Study } from './study';
	import Spotlight from './Spotlight.svelte';
	import Answer from './Answer.svelte';
	import SelfCheck from './SelfCheck.svelte';
	import FinancialEvidence from './FinancialEvidence.svelte';

	let { study, market, condition, scan }: {
		study: Study; market: string | null; condition: CompanyCondition; scan: string;
	} = $props();
	const profile = $derived(study.profile);
	const chosen = $derived(selection(study, condition));
	const period = $derived(chosen.period);
	const report = $derived(chosen.report);
	const peer = $derived(chosen.peer);
	const reports = $derived(report ? peer ? [report, peer] : [report] : []);
	const gap = $derived(report && peer && marginGap(report, peer));
	const links = $derived(companyHrefs(base, profile.code, chosen));
	const icons = [Building2, Globe, Info, ChartColumn, Users, TrendingUp, BookOpen, Star];
	const related: Record<string, [string, string]> = {
		K1: ['K6', '자기주식 소각'], K6: ['47', '취득 계획 이행'], '47': ['K6', '소각 내역'],
		'8': ['7', '판매경로'], '10': ['16', '가격 인상 후 유지'], '40': ['50', '약속 이행'],
		'56': ['22', '다음 분기 지표'], '21': ['31', '운전자본'], '31': ['28', '계약에서 발생한 매출'],
		'53': ['58', '인수 결정'], K4: ['K5', '지분 희석']
	};
	const first = ['4', '21', '22', '54', '5', '12', '18', '7', '8', '10', '19', '20', '28', '9', '11', '13',
		'16', '55', '30', '31', '32', '57', '25', '26', 'K1', 'K6', 'K2', 'K3', 'K4', 'K5', '40', '50', '46', '47', '33', '36', '37'];
	const rank = (id: string) => first.includes(id) ? first.indexOf(id) : first.length;
	const ordered = $derived([...study.questions].sort((a, b) => rank(a.id) - rank(b.id)));
	let search = $state('');
	let status = $state('');
	let active = $state(0);
	let pins = $state<string[]>([]);
	let notice = $state('');
	let target = $state('');
	let saved = $state(false);
	let timer: ReturnType<typeof setTimeout>;
	const pinKey = $derived('dartlab.study.pins.' + profile.code);
	const matched = $derived(reports.length ? ordered.filter((q) => matchQuestion(q, reports, search, status, pins)) : []);
	const groups = $derived(areas.map((name, index) => ({
		name, index, icon: icons[index], items: matched.filter((q) => q.area === name)
	})).filter((g) => g.items.length));

	function notify(message: string) {
		notice = message;
		clearTimeout(timer);
		timer = setTimeout(() => notice = '', 2700);
	}

	onMount(() => {
		try {
			const ids = JSON.parse(localStorage.getItem(pinKey) || '[]');
			if (Array.isArray(ids)) pins = ids.filter((id) => study.questions.some((q) => q.id === id));
		} catch { notify('이 기기에서 저장한 질문을 확인할 수 없습니다.'); }
		saved = watchlist.has(profile.code);
		return () => clearTimeout(timer);
	});

	function toggleWatch() {
		if (!saved && watchlist.isFull) return notify('관심 기업 등록 한도에 도달했습니다.');
		saved = watchlist.toggle(profile.code);
		notify(saved ? '산업지도 관심 기업에 등록했습니다.' : '관심 기업 등록을 해제했습니다.');
	}

	function togglePin(id: string) {
		const next = pins.includes(id) ? pins.filter((v) => v !== id) : [...pins, id];
		try {
			localStorage.setItem(pinKey, JSON.stringify(next));
			pins = next;
			notify(next.includes(id) ? '저장한 질문에서 다시 확인할 수 있습니다.' : '질문 저장을 해제했습니다.');
		} catch { notify('브라우저가 이 기기의 저장을 제한합니다.'); }
	}

	async function copy(id = '') {
		const url = new URL(links.overview, location.origin);
		if (id) url.searchParams.set('question', id);
		try {
			await navigator.clipboard.writeText(url.href);
			notify('링크를 복사했습니다.');
		} catch { window.prompt('주소를 복사하십시오.', url.href); }
	}

	function reset() {
		search = '';
		status = '';
	}

	async function scrollToQuestion(id: string) {
		if (!matched.some((q) => q.id === id)) reset();
		await tick();
		document.getElementById('q-' + id)?.scrollIntoView({ block: 'start' });
	}

	function jump(id: string) {
		if (target === id) void scrollToQuestion(id);
		else replaceParams({ question: id });
	}

	$effect(() => {
		const id = page.url.searchParams.get('question') || '';
		target = study.questions.some((q) => q.id === id) ? id : '';
		if (target) untrack(() => void scrollToQuestion(target));
	});

	function compare(code: string, focus = false) {
		const current = document.querySelector('.filters')?.getBoundingClientRect();
		const reading = current && current.top <= 57 && window.innerWidth > 830
			? [...document.querySelectorAll<HTMLElement>('[data-question]')].find((el) => el.getBoundingClientRect().bottom > current.bottom)?.dataset.question
			: '';
		replaceParams({ period, vs: code, codes: '', question: focus ? '15' : reading ?? '' });
	}

	function orient() {
		const visible = groups.find(({ index }) => {
			const el = document.getElementById('area-' + index);
			return el && el.getBoundingClientRect().bottom > 210;
		});
		active = visible?.index ?? 0;
	}
</script>

<svelte:window onscroll={orient} />

<div class="study" id="overview">
	<div class="headline">
		<h1>{profile.name}</h1>
		<button type="button" class="icon" aria-label="관심 기업 등록" aria-pressed={saved} onclick={toggleWatch}><Star size={21} /></button>
		<small>{profile.code} {market ? '· ' + market : ''}</small>
		<div class="tools">
			<button type="button" class="icon share" aria-label="기업 링크 복사" onclick={() => copy()}><Link size={18} /></button>
			<label class="select">
				<Calendar size={16} />
				<select aria-label="조회 기간" value={period} onchange={(e) => replaceParams({ period: e.currentTarget.value, question: '' })}>
					{#if !report}<option disabled value={period}>{period}</option>{/if}
					{#each study.periods as p}<option value={p}>{periodLabel(p)}</option>{/each}
				</select>
				<ChevronDown size={14} />
			</label>
			{#if !chosen.vs.length && report}
				<button class="primary" onclick={() => compare(profile.peer, true)} aria-label={profileFor(profile.peer)?.name + ' 영업이익률 비교'}>
					<Columns2 size={15} /><span>기업 </span>비교
				</button>
			{:else}
				<a class="primary" href={links.compare}><Columns2 size={15} /><span>기업 </span>비교</a>
			{/if}
		</div>
	</div>
	{#if !report}
		<p class="unavailable">선택한 기간({period})은 분석 자료가 없습니다. 다른 기간을 선택하거나 <a href={links.viewer}>공시뷰어에서 확인하십시오.</a></p>
	{:else}
		{#if chosen.vs.length && !peer}
			<p class="unavailable">선택한 기업 조합의 질문별 비교 자료가 없어 {profile.name}만 표시합니다. <a href={links.compare}>기업 비교에서 기존 조건 확인</a></p>
		{/if}
		<Spotlight {study} {report} {jump} />
		<div id="study65" class="workspace">
			<div class="filters">
				<div class="count">
					<h2>분석 질문 <em>{study.questions.length}</em></h2>
					<small>{profile.name} · {periodLabel(period)}</small>
					<span aria-live="polite">{matched.length === study.questions.length ? '' : matched.length + '개'}</span>
				</div>
				<label class="find">
					<Search size={18} /><input type="search" bind:value={search} aria-label="질문과 답변 검색" placeholder="질문 검색 · 자기주식, 고객, K1" />
				</label>
				<label class="select">
					<select aria-label="근거 확인 상태" bind:value={status}>
						<option value="">{peer ? profile.name + ' 기준' : '모든 상태'}</option>
						{#each Object.entries(states) as [key, label]}
							<option value={key}>{label} {study.questions.filter((q) => report!.answers[q.id][0] === key).length}</option>
						{/each}
						<option value="pinned">저장한 질문 {pins.length}</option>
					</select>
					<ChevronDown size={14} />
				</label>
				<label class="select">
					<select aria-label="같은 질문으로 비교할 회사" value={peer?.code ?? ''} onchange={(e) => compare(e.currentTarget.value)}>
						<option value="">한 회사만</option>
						{#each profiles.filter((item) => item.code !== profile.code && study.reports[item.code]?.[period]) as item}
							<option value={item.code}>{item.name} 비교</option>
						{/each}
					</select>
					<ChevronDown size={14} />
				</label>
			</div>
			<div class="columns">
				<aside>
					<div class="compact"><a href="#overview">{profile.name} · {periodLabel(period)}</a><a href="#financial65">재무제표</a><a href="#study65"><Search size={14} />검색·비교</a></div>
					<nav aria-label="분석 주제">
						{#each groups as group (group.index)}
							<a href={'#area-' + group.index} aria-current={active === group.index ? 'location' : undefined}>
								<group.icon size={16} />{group.name}<b>{group.items.length}</b>
							</a>
						{/each}
					</nav>
					<div class="shortcuts">
						<a href="#financial65"><ChartColumn size={16} />매출·재무제표</a>
						<a href="#companyContent">기업 콘텐츠·실적</a>
						<a href="#overview">{profile.name} 첫 화면</a>
					</div>
				</aside>
				<div class="feed">
					{#each groups as group (group.index)}
						<section id={'area-' + group.index}>
							<h2>{group.name} <small>{group.items.length}</small></h2>
							{#if group.name === '자기 점검'}<p>입력한 내용은 이 기기의 브라우저에만 저장합니다. 공유 링크에 포함하지 않습니다.</p>{/if}
							{#each group.items as q (q.id)}
								{const pair = $derived(!!peer && report!.answers[q.id][0] !== 'self')}
								{const method = $derived(methodFor(q, report!))}
								{const otherMethod = $derived(peer && methodFor(q, peer))}
								<article id={'q-' + q.id} data-question={q.id} class={{ targeted: q.id === target }}>
									<div class="heading">
										<span>{q.id}</span><h3>{q.title}</h3>
										<button class="icon" aria-label={q.id + '번 질문 저장'} aria-pressed={pins.includes(q.id)} onclick={() => togglePin(q.id)}><Star size={18} /></button>
										<button class="icon" aria-label={q.id + '번 질문 링크 복사'} onclick={() => copy(q.id)}><Link size={17} /></button>
									</div>
									{#if q.id === '15' && peer && gap}
										<div class="gap">
										<b>영업이익률 격차는 {number(gap.previous, 2)}%p에서 {number(gap.current, 2)}%p로 {gap.current < gap.previous ? '축소' : '확대'}됐습니다.</b>
										<p>{profile.peer === peer.code ? '경쟁 우위가 지속됐는지 확인하려면 제품별 가격과 시장점유율이 필요합니다.' : '두 회사의 업종이 달라 이 차이만으로 경쟁 우위를 판단할 수 없습니다.'} 반올림 전 수치로 계산했습니다.</p>
										</div>
									{/if}
									<div class={['answers', { pair }]}>
										{#each pair ? reports : [report] as item (item.id)}
											<Answer {study} report={item} question={q} comparing={pair} />
										{/each}
									</div>
									{#if report.answers[q.id][0] === 'self'}
										{#key report.id}<SelfCheck {study} {report} id={q.id} {jump} />{/key}
									{/if}
									<div class="method"><b>판단 기준 · {q.mode}</b>
										{#if pair && otherMethod !== method}
											{profile.name}　{method}<br />{profileFor(peer!.code)?.name}　{otherMethod}
										{:else}{method}{/if}
									</div>
									<div class="actions">
										{#if q.id === '15'}
											<a href="#financial65">{peer ? '두 회사의 계산 근거' : '매출과 영업이익'}</a>
											<a href={scan}>스캔 · 영업이익률</a>
										{:else if ['4', '21', '31', '32', '39', 'K6'].includes(q.id)}
											<a href="#financial65">{['4', '21'].includes(q.id) ? '매출 계산 근거' : '현금흐름표'}</a>
										{:else if q.id === '19'}<a href={links.map}>산업지도</a>
										{:else if q.id === '17'}<a href={links.compare}>기업 비교</a>
										{:else if ['30', '55', '57'].includes(q.id)}<a href={links.terminal}>터미널</a>
										{:else if ['8', '10', '12', '22', '28', '46'].includes(q.id)}<a href={links.viewer}>공시뷰어</a>
										{/if}
										{#if related[q.id]}<button onclick={() => jump(related[q.id][0])}>{related[q.id][1]}</button>{/if}
									</div>
								</article>
							{/each}
						</section>
					{:else}
						<p class="unavailable">해당 조건의 질문이 없습니다. <button onclick={reset}>전체 질문 확인</button></p>
					{/each}
				</div>
			</div>
		</div>
		<FinancialEvidence {study} {reports} />
	{/if}
	<div role="status" class="notice">{notice}</div>
</div>

<style>
	.study { color: var(--dl-ink); font-variant-numeric: tabular-nums; word-break: keep-all; overflow-wrap: anywhere; line-height: 1.55; letter-spacing: -.022em; scroll-margin-top: 62px; }
	.headline, .tools, .icon, .primary, .select, .find, .count, .heading, .actions, aside a, .compact { display: flex; align-items: center; }
	.headline { min-height: 96px; }
	h1, h2, h3 { color: var(--dl-ink); font-weight: 740; letter-spacing: -.04em; }
	h1 { font-size: 1.875rem; }
	h2 { font-size: 1.375rem; }
	small, .count span { color: var(--dl-ink-mute); font-size: .9rem; font-weight: 530; }
	button, select { cursor: pointer; }
	.icon { justify-content: center; flex: none; color: var(--dl-ink-mute); width: 44px; height: 44px; border-radius: 10px; }
	.icon:hover { background: var(--dl-mkt-bg); }
	.icon[aria-pressed=true] { color: var(--dl-accent); }
	.icon[aria-pressed=true] :global(svg) { fill: currentColor; }
	.tools { gap: 10px; margin-left: auto; }
	.primary { min-height: 44px; padding: 0 16px; border-radius: 10px; background: var(--dl-red-deep); color: var(--dl-mkt-card); font-size: .938rem; font-weight: 670; }
	.primary :global(svg) { margin-right: 6px; }
	.select, .find { position: relative; border-radius: 10px; border: 1px solid var(--dl-line-strong); background: var(--dl-mkt-card); min-width: 0; }
	.find { gap: 9px; color: var(--dl-ink-mute); padding: 0 14px; }
	.find:focus-within, .select:focus-within { outline: 2px solid var(--dl-accent); }
	.select :global(svg) { position: absolute; right: 12px; pointer-events: none; }
	.tools .select :global(svg:first-child) { left: 12px; }
	input, select { appearance: none; min-width: 0; width: 100%; min-height: 44px; color: var(--dl-ink); outline: none; background: transparent; font-size: .958rem; font-weight: 540; letter-spacing: -.025em; }
	input::placeholder { color: var(--dl-ink-mute); }
	select { padding: 0 30px 0 13px; text-overflow: ellipsis; }
	.tools select { padding-left: 36px; font-weight: 620; }
	.workspace { margin-top: 26px; scroll-margin-top: 65px; }
	.filters { display: grid; grid-template-columns: 285px minmax(0,1fr) 17% 19%; gap: 10px; padding: 15px 0; position: sticky; top: 56px; background: var(--dl-mkt-bg); z-index: 3; }
	.count { flex-wrap: wrap; gap: 0 6px; }
	.count h2 { width: 100%; line-height: 1.22; }
	.count small, .count span { font-size: .83rem; }
	em { color: var(--dl-accent); font-size: 1.25rem; font-style: normal; }
	.columns { display: grid; grid-template-columns: 245px minmax(0,1fr); gap: 24px; align-items: start; }
	aside { position: sticky; top: 142px; max-height: calc(100dvh - 158px); overflow: auto; padding-right: 4px; }
	nav { display: grid; gap: 2px; }
	aside a { min-height: 45px; border-radius: 10px; padding: 0 15px; gap: 10px; font-weight: 590; color: var(--dl-ink-mute); }
	aside a:hover, aside a[aria-current] { color: var(--dl-accent); background: var(--dl-accent-soft); }
	aside b { margin-left: auto; font-weight: 540; font-size: .92rem; }
	.compact { display: none; }
	.shortcuts { margin-top: 16px; border-top: 1px solid var(--dl-line); padding-top: 12px; }
	.shortcuts a { font-size: .925rem; }
	section, .unavailable { padding: 20px 28px 0; background: var(--dl-mkt-card); border-radius: 17px; border: 1px solid var(--dl-line); margin-bottom: 20px; }
	section h2 { margin-bottom: 12px; }
	section p { font-size: .91rem; color: var(--dl-ink-mute); margin: 4px 0 12px; }
	section, article { scroll-margin-top: 146px; }
	article { border-top: 1px solid var(--dl-line); padding: 14px 0 20px; }
	.targeted, article:target { border-color: var(--dl-accent); background: linear-gradient(var(--dl-accent-soft), transparent 90px); }
	.heading { align-items: start; margin-bottom: 4px; }
	.heading span { min-width: 33px; color: var(--dl-accent); font-size: .96rem; font-weight: 710; padding-top: 9px; }
	h3 { font-size: 1.16rem; line-height: 1.45; padding-top: 7px; flex: 1; }
	.gap, .answers, .method, .actions { margin-left: 33px; }
	.gap { background: var(--dl-accent-soft); padding: 12px 16px; border-radius: 10px; margin-block: 10px 16px; }
	.gap p { margin-bottom: 0; }
	.pair { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 26px; }
	.method { font-size: .875rem; color: var(--dl-ink-mute); line-height: 1.66; margin-top: 8px; }
	.method b { margin-right: 10px; }
	.actions { gap: 0 18px; flex-wrap: wrap; }
	.actions a, .actions button, .unavailable a, .unavailable button { display: inline-flex; min-height: 44px; align-items: center; font-size: .88rem; color: var(--dl-accent); font-weight: 650; }
	.actions a:hover, .actions button:hover { text-decoration: underline; }
	.unavailable { padding: 20px; }
	.notice:not(:empty) { position: fixed; z-index: 60; bottom: 24px; left: 50%; transform: translateX(-50%); padding: 12px 18px; border-radius: 12px; color: var(--dl-mkt-card); background: var(--dl-ink); width: max-content; max-width: 90vw; }
	@media (max-width: 1030px) {
		.filters { grid-template-columns: 190px minmax(0,1fr) 19% 21%; }
		.columns { grid-template-columns: 180px minmax(0,1fr); gap: 14px; }
		section { padding-inline: 17px; }
		aside a { padding-inline: 10px; }
		.gap, .answers, .method, .actions { margin-left: 0; }
	}
	@media (max-width: 830px) {
		.columns { display: block; }
		.filters { position: static; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 7px; padding-top: 0; }
		.count, .find { grid-column: 1 / -1; }
		.count h2 { width: auto; font-size: 1.23rem; }
		.count small { display: none; }
		aside { z-index: 3; background: var(--dl-mkt-bg); top: 56px; padding: 0; max-height: none; }
		.compact { display: flex; justify-content: space-between; border-bottom: 1px solid var(--dl-line); }
		.compact a { min-height: 44px; padding: 0; gap: 4px; font-size: .81rem; color: var(--dl-ink); }
		.compact a:last-child { color: var(--dl-accent); }
		nav { grid-template-columns: repeat(4,minmax(0,1fr)); gap: 0; margin-bottom: 6px; }
		nav a { justify-content: center; min-height: 44px; padding: 0; font-size: .84rem; border-radius: 0; }
		nav a[aria-current] { box-shadow: inset 0 -2px var(--dl-accent); }
		nav :global(svg), nav b, .shortcuts { display: none; }
		section, article { scroll-margin-top: 200px; }
		section { padding: 16px 16px 0; }
		section h2 { font-size: 1.18rem; }
	}
	@media (max-width: 620px) {
		.headline { min-height: 66px; }
		h1 { font-size: 1.34rem; }
		.headline small, .share, .primary span, .tools .select :global(svg:first-child) { display: none; }
		.tools { gap: 6px; }
		.tools select { padding: 0 22px 0 9px; font-size: .875rem; }
		.tools .select :global(svg) { right: 5px; }
		.primary { padding: 0 10px; font-size: .875rem; }
		.workspace { margin-top: 16px; }
		.filters { padding-bottom: 2px; }
		.find input { font-size: 1rem; }
		article { padding-block: 10px 12px; }
		.heading { margin-bottom: 0; }
		h3 { font-size: 1rem; padding-top: 6px; }
		.heading span { min-width: 25px; font-size: .82rem; }
		.method, .actions a, .actions button { font-size: .825rem; }
		.pair { gap: 10px; }
		.gap { padding: 10px; font-size: .94rem; margin-block: 7px 9px; }
		.gap p { font-size: .84rem; }
		.filters select { font-size: .88rem; padding-left: 9px; }
	}
	@media (max-width: 400px) {
		h1 { font-size: 1.16rem; }
		.tools select { font-size: .815rem; padding-left: 7px; }
		.primary { padding: 0 8px; }
		section { padding-inline: 12px; }
	}
	@media (max-width: 355px) {
		.headline { flex-wrap: wrap; padding: 4px 0 8px; }
		.tools { gap: 4px; }
		.tools select { font-size: .782rem; }
		.primary { min-width: 44px; justify-content: center; }
		.primary :global(svg) { display: none; }
		.filters select { font-size: .805rem; }
		.compact a { font-size: .77rem; }
		nav a { font-size: .76rem; }
	}
</style>
