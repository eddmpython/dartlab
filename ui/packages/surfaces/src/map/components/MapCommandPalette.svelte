<script lang="ts">
	import { modal } from '../../modal';
	interface Props {
		open: boolean;
		nodes: any[];
		onSelect: (stockCode: string) => void;
		onClose: () => void;
	}

	let { open, nodes, onSelect, onClose }: Props = $props();
	let query = $state('');
	const listId = $props.id();
	let selectedIdx = $state(0);

	const RECENT_KEY = 'dartlab.map.recent';
	const MAX_RECENT = 5;

	function loadRecent(): string[] {
		if (typeof localStorage === 'undefined') return [];
		try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); }
		catch { return []; }
	}
	function saveRecent(code: string) {
		if (typeof localStorage === 'undefined') return;
		const arr = loadRecent().filter((c) => c !== code);
		arr.unshift(code);
		localStorage.setItem(RECENT_KEY, JSON.stringify(arr.slice(0, MAX_RECENT)));
	}

	let results = $derived.by(() => {
		if (!query.trim()) {
			const recent = loadRecent();
			return nodes
				.filter((n: any) => recent.includes(n.id))
				.sort((a: any, b: any) => recent.indexOf(a.id) - recent.indexOf(b.id))
				.slice(0, MAX_RECENT);
		}
		const q = query.toLowerCase();
		return nodes
			.filter((n: any) =>
				n.label?.toLowerCase().includes(q) ||
				n.id?.includes(query) ||
				n.industryName?.toLowerCase().includes(q)
			)
			.sort((a: any, b: any) => (b.revenue || 0) - (a.revenue || 0))
			.slice(0, 12);
	});

	$effect(() => {
		if (open) {
			query = '';
			selectedIdx = 0;
		}
	});

	function handleKey(e: KeyboardEvent) {
		if (e.isComposing || !results.length) return;
		if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
			e.preventDefault();
			const step = e.key === 'ArrowDown' ? 1 : -1;
			selectedIdx = Math.max(0, Math.min(selectedIdx + step, results.length - 1));
			document.getElementById(listId + '-' + selectedIdx)?.scrollIntoView({ block: 'nearest' });
		} else if (e.key === 'Enter' && results[selectedIdx]) {
			e.preventDefault();
			pick(results[selectedIdx].id);
		}
	}

	function pick(code: string) {
		saveRecent(code);
		onSelect(code);
		onClose();
	}
</script>

{#if open}
	<dialog class="backdrop dlModal" aria-label="회사 검색" {@attach modal(() => onClose())}>
		<div class="palette" role="search">
			<div class="search-row">
				<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
					<circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" />
				</svg>
				<input
					role="combobox"
					aria-label="회사 검색"
					aria-autocomplete="list"
					aria-expanded={results.length > 0}
					aria-controls={results.length ? listId : undefined}
					aria-activedescendant={results[selectedIdx] ? listId + '-' + selectedIdx : undefined}
					oninput={() => (selectedIdx = 0)}
					onkeydown={handleKey}
					type="text"
					bind:value={query}
					placeholder="회사명, 종목코드, 산업명…"
					autocomplete="off"
					spellcheck="false"
				/>
				<kbd>ESC</kbd>
			</div>
			{#if results.length > 0}
				<ul class="results" role="listbox" id={listId} aria-label="검색 결과">
					{#each results as r, i (r.id)}
						<li
							class={{ active: i === selectedIdx }}
							onmouseenter={() => (selectedIdx = i)}
							id={listId + '-' + i}
							tabindex="-1"
							onmousedown={(e) => e.preventDefault()}
							onclick={() => pick(r.id)}
							onkeydown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(r.id); } }}
							role="option"
							aria-selected={i === selectedIdx}
						>
							<span class="r-dot" style:background={r.color}></span>
							<span class="r-name">{r.label}</span>
							<span class="r-code">{r.id}</span>
							<span class="r-ind">{r.industryName}</span>
						</li>
					{/each}
				</ul>
			{:else if query.trim()}
				<div class="empty">결과 없음</div>
			{:else}
				<div class="empty">최근 검색 없음 · 회사명이나 종목코드를 입력하세요</div>
			{/if}
			<div class="footer">
				<span>↑↓ 이동 · Enter 선택 · Esc 닫기</span>
				<span class="shortcut">/</span>
			</div>
		</div>
	</dialog>
{/if}

<style>
	.backdrop {
		position: fixed;
		inset: 0;
		background: rgba(5, 8, 17, 0.6);
		backdrop-filter: blur(4px);
		z-index: 120;
		display: flex;
		align-items: flex-start;
		justify-content: center;
		padding-top: 15vh;
	}
	.palette {
		width: 560px;
		max-width: 90vw;
		background: var(--dl-tool-bg-3);
		border: 1px solid var(--dl-tool-line-3);
		border-radius: 12px;
		overflow: hidden;
		box-shadow: 0 24px 48px rgba(0, 0, 0, 0.5);
	}
	.search-row {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 14px 18px;
		border-bottom: 1px solid var(--dl-tool-line);
		color: var(--dl-tool-ink-mute);
	}
	.search-row input {
		flex: 1;
		background: transparent;
		border: none;
		outline: none;
		color: var(--dl-tool-ink-print);
		font-size: 16px;
		font-family: inherit;
	}
	.search-row input::placeholder {
		color: var(--dl-tool-ink-dim);
	}
	.search-row kbd {
		padding: 2px 6px;
		background: var(--dl-tool-line);
		border-radius: 4px;
		color: var(--dl-tool-ink-dim);
		font-size: 11px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.results {
		list-style: none;
		padding: 0;
		margin: 0;
		max-height: 360px;
		overflow-y: auto;
	}
	.results li {
		display: grid;
		grid-template-columns: 10px 1fr 70px auto;
		gap: 10px;
		align-items: center;
		padding: 10px 18px;
		cursor: pointer;
		color: var(--dl-tool-ink-2);
		font-size: 14px;
	}
	.results li:hover,
	.results li.active {
		background: color-mix(in srgb, var(--dl-info) 8%, transparent);
		color: var(--dl-tool-ink-print);
	}
	.r-dot {
		width: 8px;
		height: 8px;
		border-radius: 50%;
	}
	.r-name {
		font-weight: 600;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.r-code {
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-size: 12px;
		color: var(--dl-tool-ink-dim);
	}
	.r-ind {
		font-size: 11px;
		color: var(--dl-tool-ink-mute);
		text-align: right;
	}
	.empty {
		padding: 24px 18px;
		color: var(--dl-tool-ink-dim);
		font-size: 13px;
		text-align: center;
	}
	.footer {
		display: flex;
		justify-content: space-between;
		padding: 8px 18px;
		border-top: 1px solid var(--dl-tool-line);
		font-size: 11px;
		color: var(--dl-tool-ink-faint);
	}
	.shortcut {
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		color: var(--dl-tool-ink-dim);
	}
</style>
