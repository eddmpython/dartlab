<script lang="ts">
	// 분석 질문을 공시뷰어처럼 분기별로 읽는 시안입니다. 승인 후 /company/<코드>의 본문으로 이동합니다.
	// 헤더는 공용 헤더 하나입니다. 헤더의 분석 도구가 회사와 기간을 유지하고, 회사명과 분기 이동, 비교 선택은 본문에 표시합니다.
	import { page } from '$app/state';
	import { base } from '$site';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import QuarterStudy from '$lib/companyStudy/QuarterStudy.svelte';
	import { useCompanyCondition } from '$lib/companyCondition.svelte';
	import { companyHrefs } from '$lib/companyScreens';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const condition = useCompanyCondition();
	// 직전 분기와 비교하는지 여부입니다. 정적 페이지이므로 주소의 조건은 화면을 연 다음에 읽습니다.
	let last = $state(false);
	$effect(() => { last = page.url.searchParams.get('from') === 'last'; });
	const company = $derived(data.company);
	const period = $derived(condition.current.period || company.study.quarters[0].period);
	const hrefs = $derived(companyHrefs(base, company.code, { period, vs: condition.current.vs }));
</script>

<svelte:head>
	<title>{company.name} 분기별 분석 시안 | DartLab</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<div class="page">
	<Header companyLinks={{ ...hrefs, scan: `${base}/scan` }} />
	<main>
		<QuarterStudy {company} peers={data.peers} {period} {last} vs={condition.current.vs} />
	</main>
</div>
<Footer />

<style>
	main { padding-top: 56px; background: var(--dl-mkt-bg); }
	/* 헤더의 로고와 본문의 왼쪽 끝을 맞춥니다. */
	.page :global(.siteHeader .inner) { max-width: 1536px; }
</style>
