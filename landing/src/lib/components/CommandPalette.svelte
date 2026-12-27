<script lang="ts">
	// 머리글 검색 창(Ctrl K). 회사를 먼저 찾고 글·스킬·바로가기를 함께 보인다.
	// 회사는 기업 페이지가 있으면 그 페이지로, 없으면 터미널로 간다.
	// 회사 줄의 '+ 비교'가 { compareWith, compareName } 을 실어 열면 한국 회사만 찾고, 지금 비교하는 회사에 고른 회사를 추가해 비교 화면으로 간다.
	// 보고서처럼 회사만 바꿔 같은 화면에 머무는 곳은 { switchTo: '/report?sym={code}' } 를 실어 열고, 고른 회사의 같은 화면으로 간다.
	import { base } from '$site';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { companyHrefs, readCondition } from '$lib/companyScreens';
	import { Search, FileText, ArrowRight, Wrench, Building2 } from 'lucide-svelte';
	import { loadJson, setStaticBase } from '@dartlab/ui-runtime/data/dartlabData';
	import type { IndexRow } from '@dartlab/ui-contracts';

	let open = $state(false);
	let query = $state('');
	let selectedIndex = $state(0);
	let inputEl = $state<HTMLInputElement | null>(null);
	let compare = $state<{ codes: string[]; name: string } | null>(null);
	let switchTo = $state<string | null>(null);

	type Category = '회사' | '글' | '스킬' | '바로가기';
	interface SearchItem {
		title: string;
		href: string;
		category: Category;
		subtitle?: string;
	}

	interface SkillIndexEntry {
		id: string;
		title: string;
		category?: string;
		categoryTitle?: string;
		purpose?: string;
	}

	const quickLinks: SearchItem[] = [
		{ title: '기업이야기', href: `${base}/blog/category/company-story`, category: '바로가기' },
		{ title: '카드뉴스', href: `${base}/cards`, category: '바로가기' },
		{ title: '공시뷰어', href: `${base}/viewer`, category: '바로가기' },
		{ title: '산업지도', href: `${base}/map`, category: '바로가기' },
		{ title: '설치하기', href: `${base}/skills/start.installUv`, category: '바로가기' },
		{ title: 'Skills', href: `${base}/skills`, category: '바로가기' }
	];

	type CompanyRow = IndexRow & { market: '한국' | '미국' };

	// 목록은 창을 처음 열 때 받는다. 루트 레이아웃이 이 창을 품고 있어서
	// 맨 위에서 import 하면 모든 페이지가 첫 화면에 목록을 함께 받는다.
	let docItems = $state<SearchItem[]>(quickLinks);
	let companies = $state<CompanyRow[]>([]);
	let companyPages = $state<Set<string>>(new Set());
	let itemsLoading: Promise<void> | null = null;
	// 목록을 다 받기 전에는 '찾는 결과가 없습니다' 대신 받는 중이라고 보인다.
	let listReady = $state(false);

	function loadItems() {
		setStaticBase(base);
		itemsLoading ??= Promise.all([
			import('$lib/blog/posts'),
			import('$skills/catalog.json'),
			loadJson<IndexRow[]>('map/search-index.json', { fetchFn: fetch }).catch(() => null),
			loadJson<IndexRow[]>('map/search-index-us.json', { fetchFn: fetch }).catch(() => null),
			fetch(`${base}/company/codes.json`)
				.then((r) => (r.ok ? (r.json() as Promise<string[]>) : []))
				.catch(() => [] as string[])
		])
			.then(([{ posts }, catalog, kr, us, codes]) => {
				const skillIndex = (catalog.default ?? catalog) as { skills?: SkillIndexEntry[] };
				const skillItems: SearchItem[] = (skillIndex.skills ?? [])
					.filter((skill) => skill.category !== 'capability')
					.map((skill) => ({
						title: skill.title,
						href: `${base}/skills/${skill.id}`,
						category: '스킬' as const,
						subtitle: skill.id
					}));
				const blogItems: SearchItem[] = posts.map((post) => ({
					title: post.title,
					href: `${base}/blog/${post.slug}`,
					category: '글' as const
				}));
				docItems = [...quickLinks, ...blogItems, ...skillItems];
				companies = [
					...(kr ?? []).map((row): CompanyRow => ({ ...row, market: '한국' })),
					...(us ?? []).map((row): CompanyRow => ({ ...row, market: '미국' }))
				];
				companyPages = new Set(codes);
				listReady = true;
			})
			.catch(() => {
				itemsLoading = null;
				listReady = true;
			});
		return itemsLoading;
	}

	/** 이름 끝 글자에 받침이 있으면 '과', 없으면 '와'. 한글이 아니면 '와'. */
	function withJosa(name: string): string {
		const last = name.charCodeAt(name.length - 1) - 0xac00;
		return last >= 0 && last < 11172 && last % 28 !== 0 ? '과' : '와';
	}

	function companyHref(code: string) {
		return companyPages.has(code)
			? `${base}/company/${encodeURIComponent(code)}`
			: `${base}/terminal?sym=${encodeURIComponent(code)}`;
	}

	function companyHits(q: string): SearchItem[] {
		const starts: CompanyRow[] = [];
		const contains: CompanyRow[] = [];
		for (const row of companies) {
			// 비교 화면은 산업지도 자료로 그리므로 한국 회사만 고른다. 기준 회사는 다시 보이지 않는다.
			if (compare && (row.market !== '한국' || compare.codes.includes(row.stockCode))) continue;
			// 회사를 바꾸는 화면(보고서)은 한국 공시 자료로 그리므로 한국 회사만 고른다.
			if (switchTo && row.market !== '한국') continue;
			const name = row.corpName?.toLowerCase() ?? '';
			const code = row.stockCode?.toLowerCase() ?? '';
			if (name.startsWith(q) || code.startsWith(q)) starts.push(row);
			else if (name.includes(q)) contains.push(row);
			if (starts.length >= 6) break;
		}
		return [...starts, ...contains].slice(0, 6).map((row) => ({
			title: row.corpName,
			href: compare
				? companyHrefs(base, compare.codes[0], { period: readCondition(page.url.searchParams).period, vs: [...compare.codes.slice(1), row.stockCode] }).compare
				: switchTo
					? switchTo.replace('{code}', encodeURIComponent(row.stockCode))
					: companyHref(row.stockCode),
			category: '회사' as const,
			subtitle: `${row.stockCode} · ${row.market}${companyPages.has(row.stockCode) ? ' · 기업 페이지' : ''}`
		}));
	}

	let filtered = $derived.by(() => {
		const q = query.trim().toLowerCase();
		if (compare || switchTo) return q ? companyHits(q) : [];
		if (!q) return quickLinks;
		const docs = docItems
			.filter((item) => item.title.toLowerCase().includes(q) || (item.subtitle?.toLowerCase().includes(q) ?? false))
			.slice(0, 8);
		return [...companyHits(q), ...docs];
	});

	$effect(() => {
		if (filtered.length > 0 && selectedIndex >= filtered.length) {
			selectedIndex = 0;
		}
	});

	function handleOpen(target: { codes: string[]; name: string } | null = null, switchPath: string | null = null) {
		void loadItems();
		compare = target;
		switchTo = target ? null : switchPath;
		open = true;
		query = '';
		selectedIndex = 0;
		requestAnimationFrame(() => inputEl?.focus());
	}

	function handleClose() {
		open = false;
	}

	function navigate(href: string) {
		handleClose();
		goto(href);
	}

	function handleKeydown(e: KeyboardEvent) {
		if (!open) return;
		if (e.key === 'ArrowDown' && filtered.length) {
			e.preventDefault();
			selectedIndex = (selectedIndex + 1) % filtered.length;
		} else if (e.key === 'ArrowUp' && filtered.length) {
			e.preventDefault();
			selectedIndex = (selectedIndex - 1 + filtered.length) % filtered.length;
		} else if (e.key === 'Enter') {
			e.preventDefault();
			if (filtered[selectedIndex]) {
				navigate(filtered[selectedIndex].href);
			}
		} else if (e.key === 'Escape') {
			handleClose();
		}
	}

	function handleGlobalKeydown(e: KeyboardEvent) {
		if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
			e.preventDefault();
			if (open) handleClose();
			else handleOpen();
		}
	}

	$effect(() => {
		const handler = (e: Event) => {
			const detail = (e as CustomEvent<{ compareWith?: string[]; compareName?: string; switchTo?: string } | null>).detail;
			handleOpen(
				detail?.compareWith?.length ? { codes: detail.compareWith, name: detail.compareName || detail.compareWith[0] } : null,
				detail?.switchTo ?? null
			);
		};
		window.addEventListener('open-command-palette', handler);
		return () => window.removeEventListener('open-command-palette', handler);
	});

	function getCategoryIcon(category: Category) {
		if (category === '회사') return Building2;
		if (category === '글') return FileText;
		if (category === '스킬') return Wrench;
		return ArrowRight;
	}
</script>

<svelte:window onkeydown={handleGlobalKeydown} />

{#if open}
	<div class="fixed inset-0 z-[100] flex items-start justify-center pt-[16vh]">
		<div class="fixed inset-0 bg-black/40 backdrop-blur-sm" onclick={handleClose} role="presentation"></div>
		<div
			class="relative w-full max-w-lg mx-4 rounded-xl border border-dl-border bg-dl-bg-card shadow-2xl shadow-black/30 overflow-hidden"
			onkeydown={handleKeydown}
			role="dialog"
			aria-label="검색"
			tabindex="-1"
		>
			<div class="flex items-center gap-3 px-4 py-3 border-b border-dl-border">
				<Search class="w-4 h-4 text-dl-text-dim shrink-0" />
				<input
					bind:this={inputEl}
					bind:value={query}
					type="text"
					placeholder={compare
						? `${compare.name}${withJosa(compare.name)} 비교할 회사`
						: switchTo
							? '회사 이름이나 종목코드'
							: '회사 이름이나 종목코드, 글 제목'}
					class="flex-1 bg-transparent text-[15px] text-dl-text placeholder:text-dl-text-dim outline-none"
				/>
				<kbd class="px-1.5 py-0.5 rounded bg-dl-bg-dark border border-dl-border text-[10px] text-dl-text-dim leading-none">ESC</kbd>
			</div>

			<div class="max-h-[360px] overflow-y-auto py-2">
				{#if filtered.length === 0 && (compare || switchTo) && !query.trim()}
					<!-- 비교할 회사는 입력해야 보인다. 빈 칸에는 안내 글을 두지 않는다(입력창 글이 안내한다). -->
				{:else if filtered.length === 0}
					<div class="px-4 py-6 text-center text-sm text-dl-text-dim">
						{listReady ? '찾는 결과가 없습니다.' : '목록을 받는 중...'}
					</div>
				{:else}
					{#each filtered as item, i (item.href + item.category)}
						{const Icon = $derived(getCategoryIcon(item.category))}
						<button
							class="w-full flex items-center gap-3 px-4 py-2 text-left text-sm cursor-pointer transition-colors {i === selectedIndex ? 'bg-dl-bg-card-hover text-dl-text' : 'text-dl-text-muted hover:bg-dl-bg-card-hover'}"
							onclick={() => navigate(item.href)}
							onmouseenter={() => (selectedIndex = i)}
						>
							<Icon class="w-3.5 h-3.5 shrink-0 text-dl-text-dim" />
							<span class="flex-1 truncate">
								<span class={item.category === '회사' ? 'font-bold text-dl-text' : ''}>{item.title}</span>
								{#if item.category === '회사' && item.subtitle}<span class="ml-2 text-xs text-dl-text-dim">{item.subtitle}</span>{/if}
							</span>
							<span class="text-[11px] text-dl-text-dim">{item.category}</span>
						</button>
					{/each}
				{/if}
			</div>
		</div>
	</div>
{/if}
