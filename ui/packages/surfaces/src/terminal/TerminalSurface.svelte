<script lang="ts">
	// ── 터미널 구역 규칙 (불가침) ──
	// 좌측 레일 + 상단 헤더 = 네비게이션 (검색·목록·이동·상태)
	// 중앙 스택            = 시각화 중심 (차트·그래프·전체화면 분석)
	// 우측 스택            = 테이블·텍스트·수치·정성 · 그래프 배치 금지 (그래프는 중앙으로)
	import './terminal.css';
	import { untrack } from 'svelte';
	import type { DartLabRuntime, LensProductBundle, MacroLatest } from '@dartlab/ui-contracts';
	import { setDartLabRuntime } from '@dartlab/ui-runtime';
	import type { Engine } from './lib/engine';
	import type { TerminalHosts, TerminalBrandLinks } from './lib/hosts';
	import type { Lang } from './lib/types';
	import { chgClass, sign } from './ui/helpers';
	import BrandMark from './ui/BrandMark.svelte'; // 브랜드 마크 SSOT (아바타·이름·표면 태그)
	import BrandSocial from './ui/BrandSocial.svelte'; // SNS 행 SSOT (마크업+간격+별 배지 소유)
	import BrandSwitch from './ui/BrandSwitch.svelte'; // 브랜드 색 테마 · SNS 행 첫 아이콘(카드·랜딩 Header 와 동일 컨트롤)
	import DataMenu from './ui/DataMenu.svelte'; // 상단 「데이터」 · 이 회사 데이터 공개 다운로드(viewer DataDownloadMenu 동형)
	import LeftRail from './panels/LeftRail.svelte';
	import StrategyDock from './charts/StrategyDock.svelte'; // 백테스트 모드 = 좌패널 전체를 조작 패널로 교체(좌중우 중 좌)
	import CenterStack from './panels/CenterStack.svelte';
	import RightStack from './panels/RightStack.svelte';
	import SourcesModal from './panels/SourcesModal.svelte';
	import GiscusPanel from './panels/GiscusPanel.svelte';
	import SupportDialog from './panels/SupportDialog.svelte';
	import IndustryDialog from './panels/IndustryDialog.svelte';
	import FilingSearchDialog from './panels/FilingSearchDialog.svelte';
	import IpoDialog from './panels/IpoDialog.svelte';
	import { ChartCtl } from './charts/chartState.svelte';
	import { classifyTailwind, hasNegativeTailwind } from './lib/macroMappings';
	import { LAST_SYM_KEY } from './lib/lastSymbol';
	import { warmCompany } from './lib/warmup';
	import { fetchGithubStars } from './lib/githubStars';
	import { readStore, writeStore } from './lib/termStore';
	import { symbolNotice, type SymbolMatch } from './lib/symbolNotice';

	interface Props {
		eng: Engine;
		/** 데이터 포트 묶음 · 앱 셸(landing route · ui/web 브리지)이 주입. 전역 locator 금지. */
		runtime: DartLabRuntime;
		/** 뷰어 컴포넌트 주입 · 셸이 lazy 로더 제공 (terminal → viewer 역의존 제거, 4a-3). */
		hosts: TerminalHosts;
		/** 헤더 SNS·외부 링크 · 셸이 자기 brand 에서 주입 (surface 가 brand 소유 안 함, 4b). */
		links: TerminalBrandLinks;
		/** 카드뉴스(편집 캐러셀) 보유 종목코드 집합 · 셸(landing /terminal)이 manifests/carousels.json을 로드해 주입.
		 *  회사명 옆 링크 줄에 *해당 종목에 한해* 「카드뉴스」를 노출(개별). 미주입 시 링크 없음(standalone 무해). */
		cardsCodes?: Set<string>;
		/** 카드뉴스 클릭 핸들러 · 셸이 인스타식 포스트 다이얼로그(Deck+캡션)를 오버레이로 띄운다. Deck=landing 의존이라
		 *  surface 는 콜백만 받는다(viewer 포트와 동형 호스트 주입). */
		onOpenCards?: (code: string) => void;
		initial?: string;
		/** 위 줄에서 같은 회사로 여는 다른 화면 · 셸이 이름과 주소를 준다. 미주입이면 공시뷰어와 보고서만 보인다. */
		companyScreens?: (code: string) => { key: string; label: string; en: string; href: string }[];
		/** 터미널에서 선택한 회사를 현재 화면 주소에 반영한다. */
		onCompanyChange?: (code: string) => void;
		/** 지금 화면 밝기 · onToggleTheme 과 함께 주면 위 줄 오른쪽 끝에 밝은/어두운 화면 선택이 보인다(로컬 앱은 미주입). */
		theme?: 'light' | 'dark';
		onToggleTheme?: () => void;
	}
	let { eng, runtime, hosts, links, cardsCodes, onOpenCards, initial, companyScreens, onCompanyChange, theme, onToggleTheme }: Props = $props();
	// 하위 패널 전체가 useDartLabRuntime() 컨텍스트로 같은 인스턴스를 본다 (컴포넌트 init 시 1회).
	setDartLabRuntime(untrack(() => runtime));
	// base path · $app/paths 대신 runtime 환경 계약 (ui/web 셸에서도 동작)
	const base = $derived(runtime.env.basePath);
	const allowTerminalAsk = $derived(runtime.env.kind === 'local');

	// 종목 결정 우선순위: 요청한 종목(?sym= 딥링크, 셸이 준 initial) > 마지막 본 종목(localStorage) > 005930
	const urlSym = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('sym') : null;
	const lastSym = typeof localStorage !== 'undefined' ? localStorage.getItem(LAST_SYM_KEY) : null;
	function openingMatch(): SymbolMatch {
		const requested = urlSym || initial;
		if (requested) return eng.matchSymbol(requested);
		const last = lastSym ? eng.matchSymbol(lastSym) : null;
		return last?.shown ? last : eng.matchSymbol('005930');
	}
	let match = $state(openingMatch());
	let sym = $state(untrack(() => match.shown ?? ''));
	let lang = $state<Lang>('kr');
	let sourcesOpen = $state(false);
	let discussOpen = $state(false); // 종목 토론 드로어 (giscus)
	let supportOpen = $state(false); // 후원·기여 센터 다이얼로그
	let industryOpen = $state(false); // 산업 분석 다이얼로그 (좌측 산업 sweep 행 클릭)
	let industryId = $state('');
	let filingSearchOpen = $state(false); // 전역 공시 본문 검색 팔레트 (⌘⇧F · statusBar)
	// IPO 공모 다이얼로그 · ?ipo=1 딥링크(왓처 newIpo 푸시 클릭)로도 열림. 시장 수준 발굴이라 종목 무관.
	const urlIpo = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('ipo') : null;
	let ipoOpen = $state(urlIpo === '1');
	let sectorFilter = $state('');
	let bottomTab = $state<'screener' | 'watch'>(readStore<string>('dlTerm.bottomTab', 'screener') === 'watch' ? 'watch' : 'screener');
	const chartCtl = new ChartCtl();
	// GitHub 스타 수 · SNS 버튼 옆 라이브 배지(사회적 증명). null = 미조회/실패(배지 숨김).
	let ghStars = $state<number | null>(null);
	$effect(() => {
		let active = true;
		ghStars = null;
		void fetchGithubStars(links.repo).then((n) => { if (active) ghStars = n; });
		return () => { active = false; };
	});
	// 출처 모달 "최근 일자" · 라이브 재무 최신 분기 (finance.bundle in-flight dedup, 추가 다운로드 0)
	let finLatest = $state('');
	$effect(() => {
		const c = co?.code;
		finLatest = '';
		if (!c) return;
		void runtime.finance.bundle(c).then((b) => {
			if (co?.code !== c) return;
			finLatest = b?.views.quarter?.periods.at(-1) ?? b?.views.annual?.periods.at(-1) ?? '';
		});
	});
	let cmd = $state('');
	let flash = $state<string | null>(null);
	let flashTimer: ReturnType<typeof setTimeout> | null = null;
	$effect(() => { writeStore('dlTerm.bottomTab', bottomTab === 'watch' ? 'watch' : null); });

	// viewer 식 자동완성 검색 · 입력이 비어 있으면 주요 회사(옛 종목 시세 띠)를 1개월 등락과 함께 보인다.
	let cmdInput = $state<HTMLInputElement | null>(null);
	let showSuggest = $state(false);
	let selIdx = $state(-1);
	const suggestions = $derived.by<{ code: string; name: string; side: string; cls: string }[]>(() => {
		if (!showSuggest) return [];
		if (cmd.trim()) return eng.suggest(cmd, 8).map((s) => ({ code: s.code, name: s.name, side: s.industry, cls: '' }));
		return tickerCodes.flatMap((c) => {
			const px = eng.priceOf(c);
			return px ? [{ code: c, name: eng.nameOf(c), side: sign(px.return1m, 1) + '%', cls: 'mono ' + chgClass(px.return1m) }] : [];
		}).slice(0, 8);
	});
	function onInput() {
		showSuggest = true;
		selIdx = -1;
	}
	function onKey(e: KeyboardEvent) {
		if (!suggestions.length) return;
		if (e.key === 'ArrowDown') { e.preventDefault(); selIdx = (selIdx + 1) % suggestions.length; }
		else if (e.key === 'ArrowUp') { e.preventDefault(); selIdx = (selIdx - 1 + suggestions.length) % suggestions.length; }
		else if (e.key === 'Escape') { showSuggest = false; selIdx = -1; }
		else if (e.key === 'Enter' && selIdx >= 0) { e.preventDefault(); choose(suggestions[selIdx].code); }
	}
	function choose(code: string) {
		pick(code);
		cmd = '';
		showSuggest = false;
		selIdx = -1;
	}
	// 위 줄 「더보기」 메뉴 · 바깥을 누르면 닫는다. 데이터 다운로드 창은 메뉴 밖에 두고 열림만 연결한다.
	let moreOpen = $state(false);
	// 휴대폰과 태블릿 세로 폭(1023px 이하) · 세 칸을 한 칸씩 보여 준다. 차트·재무(가운데), 분석(오른쪽), 시장·공시(왼쪽). 넓은 화면은 이 값을 쓰지 않는다.
	let phoneTab = $state<'chart' | 'analysis' | 'market'>('chart');
	let dataOpen = $state(false);
	$effect(() => {
		if (!moreOpen) return;
		const onDoc = (e: MouseEvent) => {
			if (!(e.target as HTMLElement | null)?.closest('.moreWrap')) moreOpen = false;
		};
		const onEsc = (e: KeyboardEvent) => { if (e.key === 'Escape') moreOpen = false; };
		document.addEventListener('click', onDoc);
		window.addEventListener('keydown', onEsc);
		return () => { document.removeEventListener('click', onDoc); window.removeEventListener('keydown', onEsc); };
	});
	const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || '');
	const cmdKey = isMac ? '⌘K' : 'Ctrl K';
	$effect(() => {
		const onDocKey = (e: KeyboardEvent) => {
			// 차트 전체화면 중엔 양보 · 오버레이 밑 보이지 않는 검색창에 포커스가 걸려 이후 모든
			// 타이핑·ESC 를 삼키던 트랩 버그. 전체화면의 ⌘K·/ 는 차트 심볼 점프(PriceChart)가 받는다.
			if (document.querySelector('.dlTerm .chartWrap.full')) return;
			const tag = (e.target as HTMLElement | null)?.tagName;
			const inInput = tag === 'INPUT' || tag === 'TEXTAREA';
			// ⌘⇧F = 전역 공시 본문 검색 팔레트(cmdBar ⌘K=종목 점프와 분리). 차트 전체화면 가드 위에서 이미 양보.
			if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'f') { e.preventDefault(); filingSearchOpen = true; }
			else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); cmdInput?.focus(); }
			else if (e.key === '/' && !inInput) { e.preventDefault(); cmdInput?.focus(); }
		};
		window.addEventListener('keydown', onDocKey);
		return () => window.removeEventListener('keydown', onDocKey);
	});

	const co = $derived(eng.buildCompany(sym));
	const notice = $derived(symbolNotice(match, co && { code: co.code, name: co.name.kr }, lang));
	const screens = $derived.by(() => {
		if (!co) return [];
		if (companyScreens) return companyScreens(co.code).filter((screen) => screen.key !== 'terminal');
		return [
			{ key: 'viewer', label: '공시뷰어', en: 'Viewer', href: `${base}/viewer/company/${co.code}` },
			{ key: 'report', label: '보고서', en: 'Report', href: `${base}/report?sym=${co.code}` }
		];
	});
	let lensBundle = $state<LensProductBundle | null>(null);
	let lensState = $state<'loading' | 'ready' | 'empty'>('loading');
	$effect(() => {
		const code = co?.code;
		if (!code) {
			lensBundle = null;
			lensState = 'empty';
			return;
		}
		let cancelled = false;
		lensState = 'loading';
		lensBundle = null;
		runtime.lens.products(code).then((bundle) => {
			if (cancelled || co?.code !== code) return;
			if (bundle && bundle.target !== code) {
				lensBundle = null;
				lensState = 'empty';
				return;
			}
			lensBundle = bundle;
			lensState = bundle ? 'ready' : 'empty';
		}).catch(() => {
			if (cancelled || co?.code !== code) return;
			lensBundle = null;
			lensState = 'empty';
		});
		return () => { cancelled = true; };
	});
	// 회사 선택 시 포트 경유로 모든 온디맨드 소스를 병렬 워밍업(패널 effect 전 캐시 준비).
	$effect(() => {
		const c = co;
		if (c) warmCompany(runtime, c.code);
	});
	const tickerCodes = $derived(eng.featured(14));
	// 실 경제지표 최신값 (ECOS·FRED 시계열) · 종목명·주가차트 윗단 KPI 티커에 합류.
	let macroLatest = $state<MacroLatest[]>([]);
	$effect(() => {
		let active = true;
		macroLatest = [];
		void runtime.macro.getLatest().then((m) => { if (active) macroLatest = m; });
		return () => { active = false; };
	});
	const fmtMacro = (m: MacroLatest): string => {
		const v = m.v.toLocaleString('en-US', { maximumFractionDigits: m.def.digits ?? 2 });
		const signed = m.def.yoy && m.v > 0 ? '+' + v : v;
		const u = m.def.unit;
		return u === 'pt' || u === '원' ? signed : u === '$/t' ? '$' + signed : signed + u;
	};
	// 경제·시장 KPI (CenterStack 헤더 티커) · 실 지표 최신값+스파크라인 + 매크로 국면 KR/US + 섹터 순풍·역풍 + 시장폭/평균.
	const macroKpis = $derived.by<{ l: string; v: string; t: string; s?: number[]; id?: string }[]>(() => {
		const m = eng.raw.macro;
		const tw = eng.sectorTailwinds();
		const r1 = Object.values(eng.raw.prices.data).map((p) => p.return1m).filter((x): x is number => x != null);
		const up = r1.length ? (r1.filter((x) => x > 0).length / r1.length) * 100 : null;
		const avg = r1.length ? r1.reduce((a, b) => a + b, 0) / r1.length : null;
		const out: { l: string; v: string; t: string; s?: number[]; id?: string }[] = [];
		// id = MACRO_SERIES 시계열 식별자 → 마퀴 클릭 시 차트 econ 오버레이 토글(04 §5). 아래 파생 항목은 id 없음(비클릭).
		for (const ml of macroLatest)
			out.push({ l: lang === 'en' ? ml.def.en : ml.def.kr, v: fmtMacro(ml), t: ml.chg == null || ml.chg === 0 ? 'tNeu' : ml.chg > 0 ? 'tUp' : 'tDn', s: ml.spark, id: ml.def.id });
		if (m) {
			// quadrant 결측(빌더 입력 부족) 방어 · 방향 미상은 중립 톤 (크래시 금지)
			const dir = (g?: string) => (g == null ? 'tNeu' : g === 'rising' || g === '상승' ? 'tUp' : 'tDn');
			out.push({ l: 'KR', v: lang === 'en' ? m.kr.phase : m.kr.phaseLabel, t: dir(m.kr.quadrant?.growth) });
			out.push({ l: 'US', v: lang === 'en' ? m.us.phase : m.us.phaseLabel, t: dir(m.us.quadrant?.growth) });
		}
		if (tw[0]) out.push({ l: lang === 'en' ? 'tailwind' : '순풍', v: (lang === 'en' ? tw[0].en : tw[0].kr) + ' +' + tw[0].blended.toFixed(2), t: 'tUp' });
		if (tw.length > 1) {
			const lo = tw[tw.length - 1];
			const cls = classifyTailwind(lo.blended);
			const negative = hasNegativeTailwind(tw) && lo.blended < 0;
			const kpiTone = negative ? 'tDn' : cls.tone === 'up' ? 'tUp' : cls.tone === 'good' ? 'tGood' : 'tNeu';
			const value = (lang === 'en' ? lo.en : lo.kr) + ' ' + (lo.blended > 0 ? '+' : '') + lo.blended.toFixed(2);
			out.push({ l: negative ? (lang === 'en' ? 'headwind' : '역풍') : (lang === 'en' ? 'weak tw' : '약순풍'), v: value, t: kpiTone });
		}
		if (up != null) out.push({ l: lang === 'en' ? 'breadth' : '시장폭', v: up.toFixed(0) + '%↑', t: up >= 50 ? 'tUp' : 'tDn' });
		if (avg != null) out.push({ l: lang === 'en' ? 'avg 1M' : '평균1M', v: sign(avg, 1) + '%', t: avg >= 0 ? 'tUp' : 'tDn' });
		return out;
	});
	const langTabs: { k: Lang; l: string }[] = [{ k: 'kr', l: '한국어' }, { k: 'en', l: 'EN' }];

	function setFlash(msg: string, ms = 900) {
		flash = msg;
		if (flashTimer) clearTimeout(flashTimer);
		flashTimer = setTimeout(() => (flash = null), ms);
	}
	function pick(code: string) {
		match = eng.matchSymbol(code);
		if (!match.shown) return;
		sym = match.shown;
		onCompanyChange?.(sym);
		try { localStorage.setItem(LAST_SYM_KEY, sym); } catch { /* 시크릿 모드 등 */ }
		setFlash(sym + ' · ' + eng.nameOf(sym));
	}
	function handleSectorFilter(id: string) {
		sectorFilter = sectorFilter === id ? '' : id;
		bottomTab = 'screener';
	}
	function openIndustry(id: string) {
		industryId = id;
		industryOpen = true;
	}
	function go(e: Event) {
		e.preventDefault();
		const r = eng.search(cmd);
		if (r) choose(r);
		else setFlash(lang === 'en' ? 'no match' : '검색 결과 없음', 1300);
	}

	// clock
	let now = $state(new Date());
	$effect(() => {
		const id = setInterval(() => (now = new Date()), 1000);
		return () => clearInterval(id);
	});
	const usCount = $derived(eng.raw.index.filter((row) => row.market === 'US').length);
	const pad = (n: number) => String(n).padStart(2, '0');
	const clock = $derived(`${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())} KST`);
</script>

{#snippet search()}
	<form class="cmdBar" onsubmit={go} role="search">
		<svg class="cmdIcon" viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2" /><path d="m20 20-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
		<input class="cmdInput" bind:this={cmdInput} bind:value={cmd} spellcheck={false}
			oninput={onInput} onkeydown={onKey} onfocus={onInput}
			onblur={() => setTimeout(() => (showSuggest = false), 120)}
			aria-label={lang === 'en' ? 'Search company' : '회사 검색'}
			placeholder={lang === 'en' ? 'Company name or code' : '회사 이름 또는 종목코드'} />
		<kbd class="cmdKbd">{cmdKey}</kbd>
		{#if flash}<span class="cmdFlash">{flash}</span>{/if}
		{#if showSuggest && suggestions.length}
			<div class="suggest">
				{#each suggestions as s, i (s.code)}
					<button type="button" class={'suggestRow' + (i === selIdx ? ' on' : '')}
						onmousedown={() => choose(s.code)} onmouseenter={() => (selIdx = i)}>
						<span class="sgName">{s.name}</span>
						<span class="sgCode mono">{s.code}</span>
						<span class={'sgInd ' + s.cls}>{s.side}</span>
					</button>
				{/each}
			</div>
		{/if}
	</form>
{/snippet}

<div class="dlTerm">
	{#if !co}
		<header class="topBar">
			<BrandMark tag="terminal" href="{base}/" {base} title="dartlab" />
			{@render search()}
		</header>
		<main class="noCompany">
			<h1>{match.requested}</h1>
			<p role="alert">{notice}</p>
			<div class="noCompanyList">
				{#each tickerCodes.slice(0, 8) as code (code)}
					<button type="button" onclick={() => pick(code)}><b>{eng.nameOf(code)}</b><span class="mono">{code}</span></button>
				{/each}
			</div>
		</main>
	{:else}
		<!-- 위 줄 한 줄: 브랜드 · 회사 검색 · 지금 회사 · 같은 회사로 여는 다른 화면 · 더보기 · 밝은/어두운 화면.
		     옛 메뉴 버튼 줄과 종목 시세 띠(두 줄)는 더보기 메뉴와 검색창의 주요 회사 목록으로 옮겼다. -->
		<header class="topBar">
			<BrandMark tag="terminal" href="{base}/" {base} title="dartlab" />
			{@render search()}
			<span class="coChip" title={co.name.kr + ' · ' + co.code + ' · ' + co.marketLabel}>
				<b>{lang === 'en' && co.name.en ? co.name.en : co.name.kr}</b><span class="mono">{co.code}</span><span class="coMkt">{co.marketLabel}</span>
			</span>
			<nav class="topRight" aria-label={lang === 'en' ? 'Other views' : '다른 화면'}>
				{#each screens as screen (screen.key)}
					<a class="navLink" href={screen.href}>{lang === 'en' ? screen.en : screen.label}</a>
				{/each}
				<div class="moreWrap">
					<button class={'moreBtn' + (moreOpen ? ' on' : '')} onclick={() => (moreOpen = !moreOpen)} aria-haspopup="menu" aria-expanded={moreOpen} title={lang === 'en' ? 'More' : '더보기'} aria-label={lang === 'en' ? 'More' : '더보기'}>
						<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><circle cx="5" cy="12" r="1.8" fill="currentColor" /><circle cx="12" cy="12" r="1.8" fill="currentColor" /><circle cx="19" cy="12" r="1.8" fill="currentColor" /></svg>
					</button>
					{#if moreOpen}
						<div class="moreMenu" role="menu">
							<button role="menuitem" onclick={() => { dataOpen = true; moreOpen = false; }} title={lang === 'en' ? 'Download data for this company' : '이 회사 데이터 다운로드'}>{lang === 'en' ? 'Data download' : '데이터 다운로드'}</button>
							<a role="menuitem" href="{base}/cards" target="_blank" rel="noopener" title={lang === 'en' ? 'Card stories · Instagram-style feed (all companies)' : '카드뉴스 · 인스타그램형 피드(전체 회사)'}>{lang === 'en' ? 'Cards' : '카드뉴스'}</a>
							<a role="menuitem" href="{base}/blog" target="_blank" rel="noopener" title={lang === 'en' ? 'Blog · company stories, disclosure reading, dartlab news' : '블로그 · 기업 이야기·공시 읽기·dartlab 소식'}>{lang === 'en' ? 'Blog' : '블로그'}</a>
							<button role="menuitem" onclick={() => { ipoOpen = true; moreOpen = false; }} title={lang === 'en' ? 'IPO offerings · live discovery from registration statements (equity)' : '신규상장 IPO 공모 발굴 · 증권신고서(지분증권) 라이브'}>{lang === 'en' ? 'IPO offerings' : 'IPO 공모'}</button>
							<button role="menuitem" onclick={() => { discussOpen = !discussOpen; moreOpen = false; }} title="종목 토론 · giscus(GitHub Discussions) 인-터미널">{lang === 'en' ? 'Discuss' : '종목 토론'}</button>
							<a role="menuitem" href="{links.repo}/issues/new" target="_blank" rel="noopener" title="GitHub 이슈 등록 · 버그·요청">{lang === 'en' ? 'Report issue' : '이슈 등록'}</a>
							{#if allowTerminalAsk}
								<a role="menuitem" href={runtime.navigation.href({ kind: 'chat' })} title="AI 챗 모드 · 대화형 분석 작업대">{lang === 'en' ? 'Chat' : '챗'}</a>
							{/if}
							<div class="moreSep"></div>
							<div class="moreLang" role="group" aria-label={lang === 'en' ? 'Language' : '언어'}>
								{#each langTabs as t (t.k)}<button class={lang === t.k ? 'on' : ''} onclick={() => (lang = t.k)}>{t.l}</button>{/each}
							</div>
							<div class="moreSns">
								<BrandSocial {links} {ghStars} {lang} onSupport={() => { supportOpen = true; moreOpen = false; }}>
									{#snippet leading()}<BrandSwitch />{/snippet}
								</BrandSocial>
							</div>
						</div>
					{/if}
				</div>
				{#if onToggleTheme}
					<div class="themeSeg" role="group" aria-label={lang === 'en' ? 'Screen brightness' : '화면 밝기'}>
						<button class={theme !== 'dark' ? 'on' : ''} onclick={() => theme === 'dark' && onToggleTheme?.()} title={lang === 'en' ? 'Light' : '밝은 화면'} aria-label={lang === 'en' ? 'Light' : '밝은 화면'} aria-pressed={theme !== 'dark'}>
							<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
						</button>
						<button class={theme === 'dark' ? 'on' : ''} onclick={() => theme !== 'dark' && onToggleTheme?.()} title={lang === 'en' ? 'Dark' : '어두운 화면'} aria-label={lang === 'en' ? 'Dark' : '어두운 화면'} aria-pressed={theme === 'dark'}>
							<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" /></svg>
						</button>
					</div>
				{/if}
			</nav>
		</header>
		{#if notice}
			<div class="symNotice" role="status">
				<span>{notice}</span>
				<button type="button" onclick={() => (match = { ...match, gap: null })}>{lang === 'en' ? 'Close' : '닫기'}</button>
			</div>
		{/if}
		<DataMenu {runtime} code={co.code} corpName={co.name.kr} {lang} trigger={false} bind:open={dataOpen} />

		<main class={'board phone-' + phoneTab}>
			<div class="col colL">
				{#if chartCtl.btReportMode}
					<!-- 백테스트 모드 · 좌패널 전체가 조작 패널(스코프·프리셋버튼·커스텀·검증). LeftRail(매크로·스크리너) 교체. -->
					<StrategyDock ctl={chartCtl} {lang} code={co.code} name={co.name.kr} fill onClose={() => { chartCtl.clearBtAll(); chartCtl.btReportMode = false; chartCtl.btDockOpen = false; }} />
				{:else}
					<LeftRail {eng} {lang} active={sym} onPick={pick} onIndustry={openIndustry} onFilingSearch={() => (filingSearchOpen = true)} {sectorFilter} {bottomTab} onSectorFilter={handleSectorFilter} onBottomTab={(tab) => (bottomTab = tab)} />
				{/if}
			</div>
			<div class="col colC"><CenterStack {co} {lang} DcfDialog={hosts.dcfDialog} ctl={chartCtl} kpis={macroKpis} suggest={(q, n) => eng.suggest(q, n)} onPick={pick} {cardsCodes} {onOpenCards} /></div>
			<div class="col colR"><RightStack {co} {lang} {hosts} {screens} repoUrl={links.repo} onPick={pick} lookupListed={eng.lookupListed} percentileIn={eng.percentileIn} {lensBundle} {lensState} /></div>
		</main>

		<!-- 휴대폰 아래 탭 · 넓은 화면에서는 CSS 로 숨긴다 -->
		<nav class="phoneTabs" aria-label={lang === 'en' ? 'Panels' : '터미널 칸'}>
			<button class={phoneTab === 'chart' ? 'on' : ''} onclick={() => (phoneTab = 'chart')} aria-pressed={phoneTab === 'chart'}>{lang === 'en' ? 'Chart' : '차트·재무'}</button>
			<button class={phoneTab === 'analysis' ? 'on' : ''} onclick={() => (phoneTab = 'analysis')} aria-pressed={phoneTab === 'analysis'}>{lang === 'en' ? 'Analysis' : '분석'}</button>
			<button class={phoneTab === 'market' ? 'on' : ''} onclick={() => (phoneTab = 'market')} aria-pressed={phoneTab === 'market'}>{lang === 'en' ? 'Market' : '시장·공시'}</button>
		</nav>
		<footer class="statusBar">
			<span class="sbItem"><b class="tAmber">⌘K</b> {lang === 'en' ? 'JUMP' : '종목점프'}</span>
			<span class="sbItem"><b class="tAmber">/</b> {lang === 'en' ? 'FOCUS' : '검색창'}</span>
			<button class="sbItem sbSrcBtn" onclick={() => (sourcesOpen = true)} title={lang === 'en' ? 'data sources & licenses' : '데이터 출처·라이선스'}>
				<b class="tAmber">ⓘ</b> {lang === 'en' ? 'SOURCES' : '데이터 출처'}
			</button>
			<span class="sbItem dim">DATA · {eng.source}</span>
			<span class="sbItem" style="gap:6px">
				<span class="provTag pReal">{lang === 'en' ? 'REAL' : '실데이터'}</span><span class="dim">{lang === 'en' ? 'EOD · daily batch' : 'EOD·일배치'}</span>
				<span class="provTag pDeriv">파생</span><span class="dim">{lang === 'en' ? 'computed' : '계산'}</span>
			</span>
			<span class="sbSpacer"></span>
			<span class="sbItem dim mono">{clock}</span>
			<span class="sbItem dim">prices {co.price.asOf} · KR {eng.raw.index.length - usCount}{usCount ? ` · US ${usCount}` : ''} {lang === 'en' ? 'companies' : '종목'}</span>
			<span class="sbItem"><b class="tUp">{co.code}</b> {co.name.kr} · {co.marketLabel}</span>
		</footer>
		<SourcesModal {lang} open={sourcesOpen} onClose={() => (sourcesOpen = false)} pricesAsOf={co.price.asOf} pricesUs={co.currency === 'USD'} macroAsOf={eng.raw.macro?.asOf ?? ''} financeLatest={finLatest || (co.trendQuarter?.periods.at(-1) ?? '')} />
		<GiscusPanel code={co.code} name={co.name.kr} {lang} open={discussOpen} onClose={() => (discussOpen = false)} />
		<SupportDialog {lang} {links} {base} open={supportOpen} onClose={() => (supportOpen = false)} />
		{#if filingSearchOpen}
			<FilingSearchDialog {lang} onPick={pick} onClose={() => (filingSearchOpen = false)} />
		{/if}
		{#if ipoOpen}
			<IpoDialog {lang} onClose={() => (ipoOpen = false)} />
		{/if}
		{#if industryOpen}
			<IndustryDialog {eng} {industryId} {lang} onClose={() => (industryOpen = false)} onPick={(c) => { pick(c); industryOpen = false; }} />
		{/if}
	{/if}
</div>
