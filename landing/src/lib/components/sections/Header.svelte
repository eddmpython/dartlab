<script lang="ts">
	// 사이트 머리글. 읽는 메뉴(기업이야기·카드뉴스·블로그)와 분석 도구(공시뷰어·터미널·스캔·산업지도)를 선으로 나누고,
	// 회사 검색(Ctrl K)과 알림 종을 오른쪽에 둔다. 라이브러리 안내(Developers·Skills·Notebooks)와 SNS 는 바닥글에 있다.
	import { base } from '$site';
	import { page } from '$app/state';
	import { Search, Menu, X, Bell, Construction } from 'lucide-svelte';
	import { notifyReady, OPEN_NOTIFY_EVENT } from '$lib/components/NotifyOptIn.svelte';

	interface Props {
		context?: 'landing' | 'default' | 'blog' | 'skills';
		companyLinks?: { viewer: string; terminal: string; scan: string; map: string };
	}

	let { context = 'landing', companyLinks }: Props = $props();
	let scrolled = $state(false);
	let mobileOpen = $state(false);

	function handleScroll() {
		scrolled = window.scrollY > 8;
	}

	function openSearch() {
		window.dispatchEvent(new CustomEvent('open-command-palette'));
	}

	function openNotify() {
		window.dispatchEvent(new CustomEvent(OPEN_NOTIFY_EVENT));
	}

	interface NavLink {
		label: string;
		href: string;
		match: RegExp;
	}

	const readLinks: NavLink[] = [
		{ label: '기업이야기', href: `${base}/blog/category/company-story`, match: /^\/(company\/|blog\/category\/company-story)/ },
		{ label: '카드뉴스', href: `${base}/cards`, match: /^\/cards(\/|$)/ },
		{ label: '블로그', href: `${base}/blog`, match: /^\/blog(\/|$)/ }
	];
	const toolLinks: NavLink[] = $derived([
		{ label: '공시뷰어', href: companyLinks?.viewer ?? `${base}/viewer`, match: /^\/viewer(\/|$)/ },
		{ label: '터미널', href: companyLinks?.terminal ?? `${base}/terminal`, match: /^\/terminal(\/|$)/ },
		{ label: '스캔', href: companyLinks?.scan ?? `${base}/scan`, match: /^\/scan(\/|$)/ },
		{ label: '산업지도', href: companyLinks?.map ?? `${base}/map`, match: /^\/(map|industry)(\/|$)/ }
	]);

	const path = $derived.by(() => {
		const p = page.url.pathname;
		const stripped = base && p.startsWith(base) ? p.slice(base.length) : p;
		return stripped || '/';
	});

	// 한 화면에서 메뉴 하나만 켠다. 기업이야기 범주는 블로그 안이지만 기업이야기를 켠다.
	const activeLabel = $derived.by(() => {
		for (const link of [...readLinks, ...toolLinks]) if (link.match.test(path)) return link.label;
		return context === 'blog' ? '블로그' : '';
	});

	const isDashboard = $derived(path === '/dashboard' || path.startsWith('/dashboard/'));
</script>

<svelte:window onscroll={handleScroll} />

<header class={['siteHeader', { scrolled }]}>
	<nav class="inner">
		<a href="{base}/" class="logo">
			<picture>
				<source srcset="{base}/avatar.webp" type="image/webp" />
				<img src="{base}/avatar.png" alt="" width="30" height="30" />
			</picture>
			<span>DartLab</span>
		</a>
		{#if isDashboard}
			<span class="devBadge" title="이 페이지는 개발 중 · 데이터·기능 검증 중, 정확성 보장 안 함">
				<Construction size={12} /> 개발 중
			</span>
		{/if}

		<div class="menu">
			{#each readLinks as link (link.label)}
				<a href={link.href} class={{ on: activeLabel === link.label }}>{link.label}</a>
			{/each}
			<span class="sep" aria-hidden="true"></span>
			{#each toolLinks as link (link.label)}
				<a href={link.href} class={{ on: activeLabel === link.label }}>{link.label}</a>
			{/each}
		</div>

		<div class="right">
			<button type="button" class="searchBox" onclick={openSearch}>
				<Search size={16} />
				<span>제품, 회사 이름, 종목코드</span>
				<kbd>Ctrl K</kbd>
			</button>
			{#if $notifyReady}
				<button type="button" class="iconBtn deskOnly" onclick={openNotify} title="알림 받기" aria-label="알림 받기">
					<Bell size={18} />
				</button>
			{/if}
			<button type="button" class="iconBtn mobileOnly" onclick={openSearch} title="회사 검색" aria-label="회사 검색">
				<Search size={18} />
			</button>
			<button
				type="button"
				class="iconBtn mobileOnly"
				onclick={() => (mobileOpen = !mobileOpen)}
				title="메뉴"
				aria-label="메뉴"
				aria-expanded={mobileOpen}
			>
				{#if mobileOpen}<X size={18} />{:else}<Menu size={18} />{/if}
			</button>
		</div>
	</nav>

	{#if mobileOpen}
		<div class="sheet">
			{#each readLinks as link (link.label)}
				<a href={link.href} class={{ on: activeLabel === link.label }} onclick={() => (mobileOpen = false)}>{link.label}</a>
			{/each}
			<span class="sheetSep" aria-hidden="true"></span>
			{#each toolLinks as link (link.label)}
				<a href={link.href} class={{ on: activeLabel === link.label }} onclick={() => (mobileOpen = false)}>{link.label}</a>
			{/each}
			{#if $notifyReady}
				<button
					type="button"
					onclick={() => {
						mobileOpen = false;
						openNotify();
					}}><Bell size={15} /> 알림 받기</button
				>
			{/if}
		</div>
	{/if}
</header>

<style>
	.siteHeader {
		position: fixed;
		top: 0;
		left: 0;
		right: 0;
		z-index: 50;
		background: color-mix(in srgb, var(--dl-mkt-bg) 94%, transparent);
		backdrop-filter: blur(12px);
		border-bottom: 1px solid transparent;
		transition: border-color 0.2s ease;
	}
	.siteHeader.scrolled {
		border-bottom-color: var(--dl-mkt-border);
	}
	.inner {
		max-width: 1248px;
		margin: 0 auto;
		padding: 0 24px;
		height: 56px;
		display: flex;
		align-items: center;
		gap: 24px;
	}
	.logo {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-shrink: 0;
		font-size: 18px;
		font-weight: 800;
		letter-spacing: -0.02em;
		color: var(--dl-ink);
		text-decoration: none;
	}
	:global(:root[data-theme='light']) .logo {
		color: var(--dl-red-deep);
	}
	.logo img {
		width: 30px;
		height: 30px;
		border-radius: 50%;
	}
	.devBadge {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		height: 22px;
		padding: 0 8px;
		border-radius: 6px;
		font-size: 11px;
		font-weight: 700;
		color: var(--dl-accent);
		background: rgba(var(--dl-accent-rgb), 0.12);
		white-space: nowrap;
	}
	.menu {
		display: flex;
		align-items: center;
		gap: 18px;
		font-size: 15px;
		font-weight: 600;
	}
	.menu a {
		color: var(--dl-ink-mute);
		text-decoration: none;
		white-space: nowrap;
		transition: color 0.15s ease;
	}
	.menu a:hover,
	.menu a.on {
		color: var(--dl-ink);
	}
	.menu a.on {
		text-decoration: underline;
		text-decoration-color: var(--dl-accent);
		text-decoration-thickness: 2px;
		text-underline-offset: 19px;
	}
	.sep {
		width: 1px;
		height: 16px;
		background: var(--dl-line-strong);
	}
	.right {
		margin-left: auto;
		display: flex;
		align-items: center;
		gap: 6px;
	}
	.searchBox {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 248px;
		height: 38px;
		padding: 0 8px 0 12px;
		border-radius: 10px;
		border: 1px solid var(--dl-mkt-border);
		background: var(--dl-mkt-card);
		color: var(--dl-ink-dim);
		font-size: 14px;
		cursor: pointer;
		transition: border-color 0.15s ease;
	}
	.searchBox:hover {
		border-color: var(--dl-accent);
	}
	.searchBox span {
		flex: 1;
		text-align: left;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	kbd {
		font-family: inherit;
		font-size: 11px;
		color: var(--dl-ink-dim);
		border: 1px solid var(--dl-mkt-border);
		border-radius: 5px;
		padding: 1px 5px;
		background: var(--dl-mkt-bg);
		white-space: nowrap;
	}
	.iconBtn {
		width: 38px;
		height: 38px;
		border-radius: 10px;
		display: inline-grid;
		place-items: center;
		color: var(--dl-ink-mute);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.iconBtn:hover {
		background: var(--dl-mkt-card-2);
		color: var(--dl-ink);
	}
	.mobileOnly {
		display: none;
	}
	.sheet {
		display: none;
	}
	/* 메뉴 7개와 검색 칸이 한 줄에 들어가는 폭(1100)보다 좁으면 메뉴 단추로 연다. */
	@media (max-width: 1099px) {
		.menu,
		.searchBox,
		.deskOnly {
			display: none;
		}
		.mobileOnly {
			display: inline-grid;
		}
		.inner {
			padding: 0 12px 0 16px;
		}
		.sheet {
			display: flex;
			flex-direction: column;
			padding: 6px 16px 12px;
			border-top: 1px solid var(--dl-mkt-border);
			background: var(--dl-mkt-bg);
		}
		.sheet a,
		.sheet button {
			display: flex;
			align-items: center;
			gap: 8px;
			padding: 10px 0;
			font-size: 15px;
			font-weight: 600;
			color: var(--dl-ink-mute);
			text-decoration: none;
			background: none;
			border: 0;
			cursor: pointer;
			text-align: left;
		}
		.sheet a.on {
			color: var(--dl-accent);
		}
		.sheetSep {
			height: 1px;
			margin: 4px 0;
			background: var(--dl-mkt-border);
		}
	}
</style>
