<script lang="ts">
	// 분석 질문을 공시뷰어처럼 분기별로 읽는 시안입니다. 승인 후 /company/<코드>의 첫 화면으로 이동합니다.
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import CompanyBar from '$lib/components/company/CompanyBar.svelte';
	import QuarterStudy from '$lib/companyStudy/QuarterStudy.svelte';
	import { useCompanyCondition } from '$lib/companyCondition.svelte';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const condition = useCompanyCondition();
</script>

<svelte:head>
	<title>{data.profile.name} 분기별 분석 시안 | DartLab</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<Header />
<div class="bar"><CompanyBar code={data.profile.code} name={data.profile.name} /></div>
<main>
	<QuarterStudy study={data.study} links={data.links} period={condition.current.period} />
</main>
<Footer />

<style>
	main { background: var(--dl-paper); }
	/* 공시뷰어와 같이 회사 줄을 화면 왼쪽 끝에 맞춥니다. */
	.bar { display: contents; }
	.bar :global(.inner) { max-width: none; }
</style>
