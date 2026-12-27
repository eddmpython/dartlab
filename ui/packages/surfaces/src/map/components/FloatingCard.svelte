<script lang="ts">
	/**
	 * Floating card window · Figma/VSCode 스타일 떠있는 패널.
	 *
	 * - 헤더 드래그로 이동
	 * - 우측 하단 모서리 리사이즈 (CSS resize)
	 * - 클릭 시 최상단 (z-index 자동)
	 * - 닫기 버튼
	 * - 모바일(<768px)에서는 숨김 · 기본 우측 패널만 사용
	 */
	import type { Snippet } from 'svelte';

	interface Props {
		id: string;
		title: string;
		subtitle?: string;
		x: number;
		y: number;
		w?: number;
		h?: number;
		z?: number;
		onClose: () => void;
		onFocus?: () => void;
		onMove?: (x: number, y: number) => void;
		onResize?: (w: number, h: number) => void;
		children?: Snippet;
	}

	let {
		id,
		title,
		subtitle = '',
		x = $bindable(),
		y = $bindable(),
		w = $bindable(500),
		h = $bindable(640),
		z = 1,
		onClose,
		onFocus,
		onMove,
		onResize,
		children
	}: Props = $props();

	let rootEl: HTMLDivElement | null = $state(null);
	let dragging = $state(false);
	let dragStart = { mx: 0, my: 0, x: 0, y: 0 };
	let shaking = $state(false);
	let showHint = $state(false);
	let compact = $state(false); // compact: 헤더만, full: 전체

	function toggleCompact() {
		compact = !compact;
		if (compact) {
			h = 80;
		} else {
			h = 640;
		}
	}

	// 첫 사용 힌트 (1회만)
	$effect(() => {
		if (typeof localStorage === 'undefined') return;
		if (!localStorage.getItem('dartlab.fc.hint.done')) {
			showHint = true;
			setTimeout(() => {
				showHint = false;
				localStorage.setItem('dartlab.fc.hint.done', '1');
			}, 4000);
		}
	});

	/** 이미 열린 카드에 focus 시 흔들림 효과 */
	export function shake() {
		shaking = true;
		setTimeout(() => (shaking = false), 300);
	}

	function onHeaderMouseDown(e: MouseEvent) {
		e.preventDefault();
		dragging = true;
		dragStart = { mx: e.clientX, my: e.clientY, x, y };
		onFocus?.();
	}

	function onWinMouseMove(e: MouseEvent) {
		if (!dragging) return;
		const nx = dragStart.x + (e.clientX - dragStart.mx);
		const ny = dragStart.y + (e.clientY - dragStart.my);
		moveTo(nx, ny);
	}

	function onTitleKey(e: KeyboardEvent) {
		switch (e.key) {
			case 'Enter':
			case ' ':
				if (!e.repeat) toggleCompact();
				break;
			case 'ArrowLeft': moveTo(x - 10, y); break;
			case 'ArrowRight': moveTo(x + 10, y); break;
			case 'ArrowUp': moveTo(x, y - 10); break;
			case 'ArrowDown': moveTo(x, y + 10); break;
			default: return;
		}
		e.preventDefault();
	}

	function moveTo(nx: number, ny: number) {
		// viewport 밖 방지
		const maxX = window.innerWidth - 80;
		const maxY = window.innerHeight - 48;
		x = Math.max(-w + 80, Math.min(maxX, nx));
		y = Math.max(0, Math.min(maxY, ny));
		onMove?.(x, y);
	}

	function onWinMouseUp() {
		dragging = false;
	}

	// ResizeObserver 로 사용자 resize 반영
	function onResizeObserved() {
		if (!rootEl) return;
		const rect = rootEl.getBoundingClientRect();
		if (Math.abs(rect.width - w) > 2 || Math.abs(rect.height - h) > 2) {
			w = rect.width;
			h = rect.height;
			onResize?.(w, h);
		}
	}

	$effect(() => {
		if (!rootEl) return;
		const ro = new ResizeObserver(onResizeObserved);
		ro.observe(rootEl);
		return () => ro.disconnect();
	});
</script>

<svelte:window onmousemove={onWinMouseMove} onmouseup={onWinMouseUp} />

<div
	bind:this={rootEl}
	class={['fc', { dragging, shaking }]}
	style:left="{x}px"
	style:top="{y}px"
	style:width="{w}px"
	style:height="{h}px"
	style:z-index={z}
	onmousedown={() => onFocus?.()}
	role="dialog"
	tabindex="-1"
	aria-label={title}
>
	<header class="fc-head">
		<div
			class="fc-titles" role="button" tabindex="0" aria-expanded={!compact}
			title="두 번 클릭 또는 Enter로 접고 펴기 · 방향키로 이동"
			onmousedown={onHeaderMouseDown} ondblclick={toggleCompact}
			onfocus={() => onFocus?.()} onkeydown={onTitleKey}
		>
			<div class="fc-title">{title}</div>
			{#if subtitle}
				<div class="fc-subtitle">{subtitle}</div>
			{/if}
		</div>
		<div class="fc-actions">
			<button class="fc-close" onclick={onClose} aria-label="닫기" title="닫기">✕</button>
		</div>
	</header>
	{#if !compact}
		<div class="fc-body">
			{#if children}{@render children()}{/if}
		</div>
	{/if}
	{#if showHint}
		<div class="fc-hint">드래그로 이동 · 모서리로 크기 조절</div>
	{/if}
	<div class="fc-id">#{id}</div>
</div>

<style>
	@keyframes fc-shake {
		0%, 100% { transform: translateX(0); }
		25% { transform: translateX(-6px); }
		50% { transform: translateX(6px); }
		75% { transform: translateX(-3px); }
	}
	.fc.shaking {
		animation: fc-shake 0.3s ease;
	}
	.fc-hint {
		position: absolute;
		bottom: 28px;
		left: 50%;
		transform: translateX(-50%);
		padding: 6px 12px;
		background: var(--dl-tool-ink-strong);
		color: var(--dl-tool-bg);
		font-size: 11px;
		font-weight: 600;
		border-radius: 6px;
		white-space: nowrap;
		pointer-events: none;
		z-index: 2;
		animation: fadeout 4s forwards;
	}
	@keyframes fadeout {
		0%, 70% { opacity: 1; }
		100% { opacity: 0; }
	}
	.fc {
		position: fixed;
		min-width: 460px;
		min-height: 280px;
		max-width: 90vw;
		max-height: 90vh;
		background: var(--dl-tool-bg);
		border: 1px solid var(--dl-tool-line);
		border-radius: 10px;
		box-shadow: 0 16px 40px var(--dl-tool-shadow);
		display: flex;
		flex-direction: column;
		overflow: hidden;
		resize: both;
	}
	.fc.dragging {
		cursor: grabbing;
		opacity: 0.95;
	}

	.fc-head {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 8px 12px;
		background: var(--dl-tool-bg-2);
		border-bottom: 1px solid var(--dl-tool-line);
		cursor: grab;
		user-select: none;
		flex-shrink: 0;
	}
	.fc.dragging .fc-head {
		cursor: grabbing;
	}
	.fc-titles {
		flex: 1;
		min-width: 0;
	}
	.fc-title {
		font-size: 13px;
		font-weight: 600;
		color: var(--dl-tool-ink);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.fc-subtitle {
		font-size: 10px;
		color: var(--dl-tool-ink-dim);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.fc-actions {
		display: flex;
		gap: 4px;
	}
	.fc-close {
		width: 22px;
		height: 22px;
		background: transparent;
		border: none;
		border-radius: 4px;
		color: var(--dl-tool-ink-dim);
		cursor: pointer;
		font-size: 12px;
	}
	.fc-close:hover {
		background: var(--dl-tool-bg-3);
		color: var(--dl-tool-ink);
	}

	.fc-body {
		flex: 1;
		overflow-y: auto;
		background: var(--dl-tool-bg);
	}
	.fc-id {
		position: absolute;
		bottom: 2px;
		left: 6px;
		font-size: 9px;
		color: var(--dl-tool-line);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		pointer-events: none;
	}

	@media (max-width: 768px) {
		.fc {
			display: none;
		}
	}
</style>
