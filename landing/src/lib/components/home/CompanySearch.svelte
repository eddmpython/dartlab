<script lang="ts">
	// 첫 화면 회사 검색. 회사 목록(map/search-index*.json)은 입력창에 처음 들어올 때 받는다.
	// 기업 페이지(/company/<코드>)가 있는 회사는 기업 페이지로, 나머지는 터미널로 간다.
	import { base } from '$app/paths';
	import { goto } from '$app/navigation';
	import { loadJson, setStaticBase } from '@dartlab/ui-runtime/data/dartlabData';
	import type { IndexRow } from '@dartlab/ui-contracts';
	import { Search } from 'lucide-svelte';

	let { companyCodes = [] }: { companyCodes?: string[] } = $props();
	const companyPages = $derived(new Set(companyCodes));

	type Row = IndexRow & { market: '한국' | '미국' };
	let rows = $state<Row[]>([]);
	let loading = $state(false);
	let query = $state('');
	let open = $state(false);
	let active = $state(0);
	let input = $state<HTMLInputElement | null>(null);
	let requested: Promise<void> | null = null;

	function ensureRows() {
		requested ??= (async () => {
			loading = true;
			setStaticBase(base);
			const [kr, us] = await Promise.all([
				loadJson<IndexRow[]>('map/search-index.json', { fetchFn: fetch }).catch(() => null),
				loadJson<IndexRow[]>('map/search-index-us.json', { fetchFn: fetch }).catch(() => null)
			]);
			rows = [
				...(kr ?? []).map((row): Row => ({ ...row, market: '한국' })),
				...(us ?? []).map((row): Row => ({ ...row, market: '미국' }))
			];
			loading = false;
			if (rows.length === 0) requested = null;
		})();
		return requested;
	}

	const hits = $derived.by(() => {
		const q = query.trim().toLowerCase();
		if (!q) return [] as Row[];
		const starts: Row[] = [];
		const contains: Row[] = [];
		for (const row of rows) {
			const name = row.corpName?.toLowerCase() ?? '';
			const code = row.stockCode?.toLowerCase() ?? '';
			if (name.startsWith(q) || code.startsWith(q)) starts.push(row);
			else if (name.includes(q)) contains.push(row);
			if (starts.length >= 8) break;
		}
		return [...starts, ...contains].slice(0, 8);
	});

	$effect(() => {
		if (active >= hits.length) active = 0;
	});

	function rowHref(code: string) {
		return companyPages.has(code)
			? `${base}/company/${encodeURIComponent(code)}`
			: `${base}/terminal?sym=${encodeURIComponent(code)}`;
	}

	function choose(row: Row | undefined) {
		if (!row) return;
		open = false;
		goto(rowHref(row.stockCode));
	}

	// 엔터와 검색 단추: 목록을 아직 받지 않았으면 받은 다음 첫 결과로 간다. 결과가 없으면 목록에 '없습니다'가 보인다.
	async function submit() {
		if (!query.trim()) {
			input?.focus();
			return;
		}
		open = true;
		await ensureRows();
		choose(hits[active] ?? hits[0]);
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'ArrowDown' && hits.length) {
			event.preventDefault();
			active = (active + 1) % hits.length;
		} else if (event.key === 'ArrowUp' && hits.length) {
			event.preventDefault();
			active = (active - 1 + hits.length) % hits.length;
		} else if (event.key === 'Enter') {
			event.preventDefault();
			void submit();
		} else if (event.key === 'Escape') {
			open = false;
		}
	}
</script>

<div class="company-search" role="search">
	<div class="search-box">
		<Search size={20} class="search-icon" />
		<input
			bind:this={input}
			type="search"
			placeholder="회사 이름 또는 종목코드"
			autocomplete="off"
			spellcheck="false"
			aria-label="회사 검색"
			bind:value={query}
			onfocus={() => {
				open = true;
				void ensureRows();
			}}
			oninput={() => (open = true)}
			onblur={() => setTimeout(() => (open = false), 150)}
			onkeydown={onKeydown}
		/>
		<button type="button" class="search-go" onclick={() => void submit()}>검색</button>
	</div>

	{#if open && query.trim()}
		<ul class="search-results" role="listbox">
			{#if loading && rows.length === 0}
				<li class="search-empty">회사 목록을 받는 중...</li>
			{:else if hits.length === 0}
				<li class="search-empty">찾는 회사가 없습니다.</li>
			{:else}
				{#each hits as row, i (row.stockCode)}
					<li role="option" aria-selected={i === active} class:active={i === active}>
						<a
							class="result-main"
							href={rowHref(row.stockCode)}
							onmouseenter={() => (active = i)}
							onclick={(event) => {
								event.preventDefault();
								choose(row);
							}}
						>
							<span class="result-name">{row.corpName}</span>
							<span class="result-code">{row.stockCode}</span>
							{#if companyPages.has(row.stockCode)}<span class="result-story">기업 페이지</span>{/if}
							<span class="result-market">{row.market}</span>
						</a>
					</li>
				{/each}
			{/if}
		</ul>
	{/if}
</div>

<style>
	.company-search {
		position: relative;
		width: 100%;
		max-width: 620px;
	}
	.search-box {
		display: flex;
		align-items: center;
		gap: 12px;
		height: 62px;
		padding: 0 9px 0 22px;
		border-radius: 16px;
		border: 1.5px solid var(--dl-line);
		background: var(--dl-bg-raised);
		box-shadow: 0 12px 32px rgba(43, 33, 96, 0.08);
		cursor: text;
	}
	.search-box:focus-within {
		border-color: var(--dl-accent);
	}
	.search-box :global(.search-icon) {
		color: var(--dl-ink-dim);
		flex-shrink: 0;
	}
	.search-box input {
		flex: 1;
		min-width: 0;
		background: transparent;
		border: 0;
		outline: none;
		font: inherit;
		font-size: 18px;
		color: var(--dl-ink);
	}
	.search-box input::placeholder {
		color: var(--dl-ink-dim);
	}
	.search-box input::-webkit-search-cancel-button {
		display: none;
	}
	.search-go {
		flex: none;
		height: 44px;
		padding: 0 24px;
		border: 0;
		border-radius: 11px;
		background: var(--dl-accent);
		color: #fff;
		font: inherit;
		font-size: 16px;
		font-weight: 700;
		cursor: pointer;
	}
	.search-go:hover {
		background: var(--dl-red-deep);
	}
	.search-results {
		position: absolute;
		z-index: 30;
		top: calc(100% + 6px);
		left: 0;
		right: 0;
		margin: 0;
		padding: 6px;
		list-style: none;
		border-radius: 14px;
		border: 1px solid var(--dl-line);
		background: var(--dl-bg-raised);
		box-shadow: 0 18px 40px rgba(23, 22, 29, 0.14);
	}
	.search-results li {
		border-radius: 9px;
	}
	.search-results li.active {
		background: var(--dl-accent-soft);
	}
	.result-main {
		display: flex;
		align-items: baseline;
		gap: 10px;
		padding: 10px 12px;
		color: var(--dl-ink);
		text-decoration: none;
	}
	.result-name {
		min-width: 0;
		font-weight: 700;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.result-code {
		font-family: var(--dl-font-mono);
		font-size: 12.5px;
		color: var(--dl-ink-dim);
	}
	.result-story {
		flex: none;
		padding: 1px 8px;
		border-radius: 999px;
		font-size: 12px;
		font-weight: 700;
		color: var(--dl-accent);
		background: var(--dl-accent-soft);
	}
	li.active .result-story {
		background: var(--dl-bg-raised);
	}
	.result-market {
		margin-left: auto;
		font-size: 12.5px;
		color: var(--dl-ink-mute);
		white-space: nowrap;
	}
	.search-empty {
		padding: 11px 12px;
		font-size: 14px;
		color: var(--dl-ink-dim);
	}
	@media (max-width: 760px) {
		.search-box {
			height: 54px;
			padding-left: 16px;
			gap: 10px;
		}
		.search-box input {
			font-size: 16px;
		}
		.search-go {
			height: 40px;
			padding: 0 14px;
			font-size: 15px;
		}
	}
</style>
