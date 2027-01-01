<script lang="ts">
	// 기업 한눈에 개편 시안입니다. 승인 후 /company/<코드>의 첫 화면으로 이동합니다.
	import { base } from '$site';
	import { encodeScanPayload } from '@dartlab/ui-surfaces/scan';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import WonStory from '$lib/companyStudy/WonStory.svelte';
	import { companyHrefs } from '$lib/companyScreens';
	import { useCompanyCondition } from '$lib/companyCondition.svelte';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const condition = useCompanyCondition();
	const code = $derived(data.study.profile.code);
	// 주소에 조건이 없으면 최근 기간에 같은 업종의 회사를 바로 비교합니다.
	const current = $derived({
		period: condition.current.period || data.study.periods[0],
		vs: condition.current.vs.length ? condition.current.vs : [data.study.profile.peer]
	});
	const hrefs = $derived(companyHrefs(base, code, current));
	let scan = $state(`${base}/scan`);
	$effect(() => {
		const q = encodeScanPayload({ v: 2, i: [], c: [], s: [{ key: 'opMargin', dir: 'desc' }], cols: ['opMargin'], sel: code });
		scan = `${base}/scan?${new URLSearchParams({ q, period: current.period, vs: current.vs.join(',') })}`;
	});
</script>

<svelte:head>
	<title>{data.study.profile.name} 기업 한눈에 시안 | DartLab</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<Header companyLinks={{ ...hrefs, scan }} />
<main>
	{#key code}
		<WonStory study={data.study} condition={current} />
	{/key}
</main>
<Footer />

<style>
	main { padding-top: 56px; background: var(--dl-paper); overflow-x: clip; }
</style>
