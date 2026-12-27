<script lang="ts">
	// 다 그린 카드뉴스 장 그림(4:5)을 넘겨 보는 칸. 장 번호는 장 그림에 들어 있어 따로 쓰지 않고 아래 점으로 위치를 보인다. 휴대폰은 손가락으로 밀고, PC 는 양옆 화살표나 키보드 방향키로 넘긴다.
	// 지금 보고 있는 장 번호(current)는 부모가 bind 로 받아 다운로드할 장을 정한다.
	import { ChevronLeft, ChevronRight } from 'lucide-svelte';

	let { images, alt, current = $bindable(0) }: { images: string[]; alt: string; current?: number } = $props();

	let track = $state<HTMLDivElement | null>(null);

	function onScroll() {
		if (!track || !track.clientWidth) return;
		current = Math.max(0, Math.min(images.length - 1, Math.round(track.scrollLeft / track.clientWidth)));
	}

	export function go(index: number) {
		if (!track) return;
		const next = Math.max(0, Math.min(images.length - 1, index));
		track.scrollTo({ left: next * track.clientWidth, behavior: 'smooth' });
	}
</script>

<div class="deck">
	<div class="track" bind:this={track} onscroll={onScroll}>
		{#each images as src, i (src)}
			<img {src} alt="{alt} {i + 1}/{images.length}" loading={i < 2 ? 'eager' : 'lazy'} decoding="async" draggable="false" />
		{/each}
	</div>
	{#if images.length > 1}
		{#if current > 0}
			<button type="button" class="nav prev" onclick={() => go(current - 1)} aria-label="이전 장"><ChevronLeft size={20} /></button>
		{/if}
		{#if current < images.length - 1}
			<button type="button" class="nav next" onclick={() => go(current + 1)} aria-label="다음 장"><ChevronRight size={20} /></button>
		{/if}
		<div class="dots" aria-hidden="true">
			{#each images as src, i (src)}<span class={{ on: i === current }}></span>{/each}
		</div>
	{/if}
</div>

<style>
	.deck {
		position: relative;
		width: 100%;
		height: 100%;
		overflow: hidden;
		background: #ece9e1;
	}
	.track {
		display: flex;
		width: 100%;
		height: 100%;
		overflow-x: auto;
		scroll-snap-type: x mandatory;
		scrollbar-width: none;
		overscroll-behavior-x: contain;
	}
	.track::-webkit-scrollbar {
		display: none;
	}
	.track img {
		flex: 0 0 100%;
		width: 100%;
		height: 100%;
		object-fit: cover;
		scroll-snap-align: start;
		user-select: none;
	}
	.nav {
		position: absolute;
		top: 50%;
		display: grid;
		place-items: center;
		width: 34px;
		height: 34px;
		margin-top: -17px;
		border: 0;
		border-radius: 50%;
		background: rgba(255, 253, 247, 0.92);
		color: #17161d;
		box-shadow: 0 2px 8px rgba(23, 22, 29, 0.18);
		cursor: pointer;
	}
	.prev {
		left: 10px;
	}
	.next {
		right: 10px;
	}
	.dots {
		position: absolute;
		left: 0;
		right: 0;
		bottom: 12px;
		display: flex;
		justify-content: center;
		gap: 5px;
		pointer-events: none;
	}
	.dots span {
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: rgba(255, 255, 255, 0.55);
		box-shadow: 0 0 0 1px rgba(23, 22, 29, 0.18);
	}
	.dots span.on {
		background: #fff;
		width: 16px;
		border-radius: 3px;
	}
	@media (hover: none) {
		.nav {
			display: none;
		}
	}
</style>
