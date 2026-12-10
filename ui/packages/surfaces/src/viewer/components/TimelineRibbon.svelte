<script lang="ts">
	// 타임라인 리본 · 전체 기간 축(최신좌측) 칩 + 현재 윈도우 강조 + 좌(최신)/우(과거) 이동.
	// ui/web TimelineRibbon 이식, scan 디자인(다크 #050811 + 오렌지 단일 액센트).
	import { ChevronLeft, ChevronRight } from 'lucide-svelte';

	let {
		periods,
		windowPeriods,
		onpick,
		onnewer,
		onolder,
		canNewer,
		canOlder,
		labelOf = (p: string) => p
	}: {
		periods: string[];
		windowPeriods: string[];
		onpick: (p: string) => void;
		onnewer: () => void;
		onolder: () => void;
		canNewer: boolean;
		canOlder: boolean;
		labelOf?: (p: string) => string; // 칩 글자(2026 3분기) · 미주입이면 기간 키 그대로
	} = $props();

	const winSet = $derived(new Set(windowPeriods));
	const windowStart = $derived(windowPeriods[0]);
	const windowLast = $derived(windowPeriods[windowPeriods.length - 1]);
</script>

{#if periods.length}
	<div class="ribbon">
		<button type="button" class="chev" disabled={!canNewer} onclick={onnewer} title="더 최신으로" aria-label="더 최신으로">
			<ChevronLeft size={16} />
		</button>
		<div class="track">
			<div class="chips">
				{#each periods as p (p)}
					<button
						type="button"
						class="chip"
						class:in-window={winSet.has(p)}
						class:start={p === windowStart}
						class:end={p === windowLast}
						onclick={() => onpick(p)}
						title={p}
					>
						{labelOf(p)}
					</button>
				{/each}
			</div>
		</div>
		<button type="button" class="chev" disabled={!canOlder} onclick={onolder} title="더 과거로" aria-label="더 과거로">
			<ChevronRight size={16} />
		</button>
	</div>
{/if}

<style>
	.ribbon {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.chev {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 28px;
		height: 28px;
		flex-shrink: 0;
		border: 1px solid var(--dl-tool-line);
		border-radius: 5px;
		background: var(--dl-tool-bg);
		color: var(--dl-tool-ink-2);
		cursor: pointer;
	}
	.chev:hover:not(:disabled) {
		border-color: var(--amber);
		color: var(--amber);
	}
	.chev:disabled {
		opacity: 0.3;
		cursor: default;
	}
	.track {
		min-width: 0;
		flex: 1 1 auto;
		overflow-x: auto;
		scrollbar-width: thin;
	}
	.chips {
		display: flex;
		align-items: stretch;
		gap: 1px;
	}
	.chip {
		flex-shrink: 0;
		padding: 4px 8px;
		font-family: monospace;
		font-size: 10px;
		border: 1px solid transparent;
		border-top-color: var(--dl-tool-line);
		border-bottom-color: var(--dl-tool-line);
		background: transparent;
		color: var(--dl-tool-ink-mute);
		cursor: pointer;
		white-space: nowrap;
		transition: background 0.12s, color 0.12s;
	}
	.chip:hover {
		background: rgba(var(--amber-rgb), 0.06);
		color: var(--dl-tool-ink);
	}
	.chip.in-window {
		background: rgba(var(--amber-rgb), 0.12);
		border-color: rgba(var(--amber-rgb), 0.4);
		color: var(--dl-tool-ink-print);
	}
	.chip.start {
		border-top-left-radius: 5px;
		border-bottom-left-radius: 5px;
		border-left-color: rgba(var(--amber-rgb), 0.4);
	}
	.chip.end {
		border-top-right-radius: 5px;
		border-bottom-right-radius: 5px;
		border-right-color: rgba(var(--amber-rgb), 0.4);
	}
	/* 종이 화면 · 보는 기간은 먹보라로 채운 둥근 칩, 나머지는 테두리 없는 글자. 어두운 화면은 위 규칙 그대로. */
	:global(:root[data-theme='light']) .chips {
		gap: 4px;
	}
	:global(:root[data-theme='light']) .chip {
		padding: 5px 11px;
		border: none;
		border-radius: 999px;
		font-family: inherit;
		font-size: 12px;
		font-weight: 500;
		color: var(--dl-tool-ink-mute);
	}
	:global(:root[data-theme='light']) .chip:hover {
		background: var(--dl-bg-overlay);
		color: var(--dl-tool-ink);
	}
	:global(:root[data-theme='light']) .chip.in-window {
		background: var(--dl-red-deep);
		color: var(--p-white);
		font-weight: 700;
	}
</style>
