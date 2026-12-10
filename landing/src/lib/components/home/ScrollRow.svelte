<script lang="ts">
	// 옆으로 넘기는 줄. 마우스로 보는 화면에는 양 끝에 이전·다음 단추가 보이고, 휴대폰은 손가락으로 넘긴다.
	import type { Snippet } from 'svelte';
	import { ChevronLeft, ChevronRight } from 'lucide-svelte';

	let { gap = 16, label, children }: { gap?: number; label: string; children: Snippet } = $props();

	let track = $state<HTMLDivElement | null>(null);
	let atStart = $state(true);
	let atEnd = $state(false);

	function update() {
		if (!track) return;
		atStart = track.scrollLeft <= 2;
		atEnd = track.scrollLeft + track.clientWidth >= track.scrollWidth - 2;
	}

	function go(dir: 1 | -1) {
		if (!track) return;
		track.scrollBy({ left: dir * track.clientWidth * 0.9, behavior: 'smooth' });
	}

	$effect(() => {
		if (!track) return;
		update();
		const observer = new ResizeObserver(update);
		observer.observe(track);
		return () => observer.disconnect();
	});
</script>

<div class="wrap">
	<div class="track" style="--gap:{gap}px" bind:this={track} onscroll={update} role="region" aria-label={label}>
		{@render children()}
	</div>
	{#if !atStart}
		<button type="button" class="nav prev" aria-label="이전" onclick={() => go(-1)}><ChevronLeft size={20} /></button>
	{/if}
	{#if !atEnd}
		<button type="button" class="nav next" aria-label="다음" onclick={() => go(1)}><ChevronRight size={20} /></button>
	{/if}
</div>

<style>
	.wrap {
		position: relative;
	}
	.track {
		display: flex;
		gap: var(--gap);
		overflow-x: auto;
		scroll-snap-type: x mandatory;
		scrollbar-width: none;
		padding: 2px 2px 4px;
		margin: -2px -2px 0;
	}
	.track::-webkit-scrollbar {
		display: none;
	}
	.track > :global(*) {
		scroll-snap-align: start;
	}
	.nav {
		position: absolute;
		top: 38%;
		transform: translateY(-50%);
		display: grid;
		place-items: center;
		width: 40px;
		height: 40px;
		border: 1px solid var(--dl-line);
		border-radius: 50%;
		background: var(--dl-bg-raised);
		color: var(--dl-ink);
		box-shadow: 0 6px 18px rgba(23, 22, 29, 0.14);
		cursor: pointer;
	}
	.nav:hover {
		color: var(--dl-accent);
		border-color: var(--dl-accent);
	}
	.prev {
		left: -18px;
	}
	.next {
		right: -18px;
	}
	@media (hover: none), (max-width: 760px) {
		.nav {
			display: none;
		}
	}
	@media (max-width: 760px) {
		.track {
			margin-right: -16px;
			padding-right: 16px;
		}
	}
</style>
