<script lang="ts">
	// 모든 상장사의 첫 화면 시안입니다. 재무제표를 화면에서 읽어 결론과 이유를 작성합니다(?sym=종목코드). 회사를 선택하지 않으면 상황이 다른 회사들의 결론을 차례로 표시합니다.
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { base } from '$site';
	import { Search } from 'lucide-svelte';
	import type { IndexRow } from '@dartlab/ui-contracts';
	import { loadJson } from '@dartlab/ui-runtime/data/dartlabData';
	import { loadFinanceRows } from '@dartlab/ui-runtime/data/financeRows';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import { useCompanyCondition } from '$lib/companyCondition.svelte';
	import { companyHrefs } from '$lib/companyScreens';
	import { openingOf, standing } from '$lib/companyStudy/opening';
	import QuarterGlance from '$lib/companyStudy/QuarterGlance.svelte';
	import QuarterHero from '$lib/companyStudy/QuarterHero.svelte';
	import { keep } from '$lib/companyStudy/quarters';
	import { ledgerOf, type Ledger } from '$lib/companyStudy/statement';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	/** 매출과 이익의 방향, 흑자와 적자, 매출이 없는 회사, 금융회사처럼 상황이 서로 다른 회사입니다. */
	const EXAMPLES = ['005930', '003230', '352820', '051910', '277810', '028300', '015760', '310210', '032830', '180640'];

	const condition = useCompanyCondition();
	// 정적 페이지이므로 주소의 조건은 화면을 연 다음에 읽습니다.
	let sym = $state<string | null>(null);
	let last = $state(false);
	$effect(() => {
		const code = page.url.searchParams.get('sym') ?? '';
		last = page.url.searchParams.get('from') === 'last';
		if (data.studies.includes(code)) void goto(`${base}/lab/company/${code}${page.url.search.replace(/([?&])sym=[^&]*&?/, '$1').replace(/[?&]$/, '')}`, { replace: true });
		else sym = code;
	});

	let names = $state.raw(new Map<string, string>());
	$effect(() => { void loadJson<IndexRow[]>('map/search-index.json', { fetchFn: fetch }).then((rows) => { names = new Map((rows ?? []).map(({ stockCode, corpName }) => [stockCode, corpName])); }); });

	/** 회사별 분기 금액입니다. 자료가 없으면 null입니다. */
	let ledgers = $state.raw(new Map<string, Ledger | null>());
	$effect(() => {
		if (sym == null) return;
		for (const code of sym ? [sym] : EXAMPLES) if (!ledgers.has(code)) void loadFinanceRows(code).then((rows) => {
			ledgers = new Map(ledgers).set(code, rows && ledgerOf(rows));
		});
	});

	const label = (period: string) => `${period.slice(0, 4)}년 ${period.slice(5)}분기`;
	const ledger = $derived(sym ? ledgers.get(sym) : undefined);
	/** 결론을 작성할 수 있는 분기의 순서입니다. */
	const choices = $derived(ledger ? ledger.axis.map((_, i) => i).filter((i) => i >= 4 && ledger.values.netIncome[i] != null) : []);
	const at = $derived(ledger ? (choices.find((i) => ledger.axis[i] === condition.current.period) ?? choices.at(-1)) : undefined);
	const from = $derived(at == null ? 0 : at - (last ? 1 : 4));
	const when = $derived(ledger && last ? label(ledger.axis[from]!) : '1년 전');
	const said = $derived(ledger && at != null ? openingOf(ledger, at, from, when) : null);
	const name = $derived((sym && names.get(sym)) || sym || '');
	const hrefs = $derived(sym ? companyHrefs(base, sym, { period: ledger && at != null ? ledger.axis[at]! : '', vs: condition.current.vs }) : undefined);
	const search = () => window.dispatchEvent(new CustomEvent('open-command-palette', { detail: { switchTo: `${base}/lab/company?sym={code}` } }));
</script>

<svelte:head>
	<title>{name ? `${name} ` : ''}분기 실적 시안 | DartLab</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<div class="page">
	<Header companyLinks={hrefs && { ...hrefs, scan: `${base}/scan` }} />
	<main>
		{#if sym && ledger && at != null && said}
			{const receipt = $derived(ledger.receipts[at])}
			<QuarterHero code={sym} {name} label={label(ledger.axis[at]!)} older={ledger.axis[choices[choices.indexOf(at) - 1]!]} newer={ledger.axis[choices[choices.indexOf(at) + 1]!]} {said}
				choices={[{ label: '1년 전', on: !last, change: { from: '' } }, { label: '직전 분기', on: last, change: { from: 'last' } }]}>
				<QuarterGlance companies={[{ code: sym, name, gauges: standing(ledger) }]} axis={ledger.axis} {from} {at} {when} />
				<p class="note">{ledger.scopes[at] === 'CFS' ? '연결재무제표' : '별도재무제표'}의 석 달 금액입니다. {#if receipt}<a href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}" target="_blank" rel="noreferrer">공시 원문</a>{/if}</p>
			</QuarterHero>
		{:else if sym}
			<p class="wait">{ledger === undefined ? `${name}의 재무제표를 읽고 있습니다.` : `${name}의 분기 재무제표가 없습니다. 원화로 공시한 한국 상장사의 분기 금액만 표시합니다.`}</p>
			{#if ledger !== undefined}<button type="button" class="find" onclick={search}><Search size={18} />다른 회사</button>{/if}
		{:else}
			<h1>회사마다 이번 분기에 달라진 점</h1>
			<button type="button" class="find" onclick={search}><Search size={18} />회사 이름이나 종목코드</button>
			<div class="list">
				{#each EXAMPLES as code (code)}
					{const one = $derived(ledgers.get(code))}
					{const end = $derived(one ? one.axis.length - 1 : 0)}
					{const text = $derived(one && openingOf(one, end, end - 4, '1년 전'))}
					<a href="{base}/lab/company?sym={code}">
						<b>{names.get(code) ?? code}</b><small>{one ? label(one.axis[end]!) : ''}</small>
						{#if text}<h2>{keep(text.title)}</h2>{#each text.reasons as reason (reason)}<p>{keep(reason)}</p>{/each}{:else}<p>{one === null ? '분기 재무제표가 없습니다.' : '재무제표를 읽고 있습니다.'}</p>{/if}
					</a>
				{/each}
			</div>
		{/if}
	</main>
</div>
<Footer />

<style>
	main { --page: var(--dl-mkt-bg); min-height: 70vh; padding: 56px 24px 96px; background: var(--page); color: var(--dl-ink); word-break: keep-all; }
	main > :global(*) { max-width: 840px; margin-inline: auto; }
	.page :global(.siteHeader .inner) { max-width: 1536px; }
	h1, h2, p { margin-block: 0; }
	.note, .wait { font-size: 14px; line-height: 1.7; color: var(--dl-ink-dim); }
	.note { margin-top: 20px; }
	.note a { color: var(--dl-ink-mute); text-decoration: underline; text-decoration-color: var(--dl-line-strong); text-underline-offset: 3px; }
	.wait { padding-top: 64px; font-size: 18px; }

	h1 { padding-top: 44px; font-size: 38px; line-height: 1.38; font-weight: 800; letter-spacing: -0.045em; }
	.find { display: flex; align-items: center; gap: 10px; width: 100%; height: 52px; margin-top: 24px; padding: 0 18px; border: 1px solid var(--dl-line-strong); border-radius: 12px; background: var(--dl-mkt-card); color: var(--dl-ink-dim); font: 500 16px/1 var(--dl-font-ui); letter-spacing: -0.02em; cursor: pointer; }
	.find:hover { border-color: var(--dl-accent); }
	.list { margin-top: 28px; }
	.list a { display: block; padding: 26px 0; border-top: 1px solid var(--dl-line); color: inherit; text-decoration: none; }
	.list b { font-size: 16px; font-weight: 700; letter-spacing: -0.03em; color: var(--dl-ink-mute); }
	.list small { margin-left: 8px; font-size: 14px; color: var(--dl-ink-dim); }
	.list h2 { margin-top: 4px; font-size: 24px; line-height: 1.42; font-weight: 800; letter-spacing: -0.04em; text-wrap: balance; }
	.list a:hover h2 { color: var(--dl-accent); }
	.list p { margin-top: 6px; font-size: 16px; line-height: 1.7; letter-spacing: -0.02em; color: var(--dl-ink-mute); text-wrap: pretty; }

	@media (max-width: 720px) {
		main { padding-inline: 16px; }
		h1 { padding-top: 28px; font-size: 27px; }
		.list a { padding: 20px 0; }
		.list h2 { font-size: 21px; }
	}
</style>
