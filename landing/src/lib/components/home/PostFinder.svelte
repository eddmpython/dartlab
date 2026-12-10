<script lang="ts">
	// 글 찾기: 분류 알약을 누르면 그 자리에서 그 분류 최신 8편으로 바뀌고, 글 검색은 엔터로 검색 화면에 간다.
	import { base } from '$app/paths';
	import { goto } from '$app/navigation';
	import { Search } from 'lucide-svelte';
	import SectionHead from './SectionHead.svelte';
	import ShelfCard from './ShelfCard.svelte';
	import type { PostShelf } from './homeTypes';

	let { shelves }: { shelves: PostShelf[] } = $props();

	let activeId = $state('');
	let query = $state('');
	const active = $derived(shelves.find((shelf) => shelf.id === activeId) ?? shelves[0]);

	function submit(event: SubmitEvent) {
		event.preventDefault();
		const q = query.trim();
		if (q) void goto(`${base}/search?q=${encodeURIComponent(q)}`);
	}
</script>

{#if active}
	<section class="home-sec">
		<SectionHead title="궁금했던 것부터 찾아보세요" sub="기업이야기, 공시 읽기, 투자이야기 같은 글을 분류별로 모았습니다">
			<form class="fsearch" role="search" onsubmit={submit}>
				<Search size={17} />
				<input type="search" bind:value={query} placeholder="글 검색" aria-label="글 검색" />
			</form>
		</SectionHead>
		<div class="chips" role="tablist" aria-label="글 분류">
			{#each shelves as shelf (shelf.id)}
				<button
					type="button"
					role="tab"
					class="chip"
					class:on={shelf.id === active.id}
					aria-selected={shelf.id === active.id}
					onclick={() => (activeId = shelf.id)}>{shelf.label}<small>{shelf.count}</small></button
				>
			{/each}
		</div>
		<div class="posts" role="tabpanel">
			{#each active.posts as post (post.slug)}
				<ShelfCard {post} kicker={active.id === 'all' ? post.categoryLabel : (post.corpName ?? post.categoryLabel)} />
			{/each}
		</div>
		<a class="all" href="{base}{active.href}">{active.id === 'all' ? '글' : active.label} 전체 {active.count}편 ›</a>
	</section>
{/if}

<style>
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		margin-bottom: 18px;
	}
	.chip {
		flex: none;
		padding: 8px 14px;
		border-radius: 999px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-line);
		color: var(--dl-ink-mute);
		font: inherit;
		font-size: 14px;
		font-weight: 600;
		white-space: nowrap;
		cursor: pointer;
	}
	.chip:hover {
		color: var(--dl-ink);
	}
	.chip small {
		margin-left: 5px;
		color: var(--dl-ink-dim);
		font-weight: 500;
		font-size: 12.5px;
	}
	.chip.on {
		background: var(--dl-red-deep);
		border-color: var(--dl-red-deep);
		color: #fff;
	}
	.chip.on small {
		color: rgba(255, 255, 255, 0.72);
	}
	.fsearch {
		flex: none;
		display: flex;
		align-items: center;
		gap: 8px;
		width: 280px;
		height: 42px;
		padding: 0 14px;
		border-radius: 11px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-line);
		color: var(--dl-ink-dim);
	}
	.fsearch:focus-within {
		border-color: var(--dl-accent);
	}
	.fsearch input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: none;
		color: var(--dl-ink);
		font: inherit;
		font-size: 15px;
	}
	.posts {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 16px;
	}
	.all {
		display: inline-block;
		margin-top: 16px;
		color: var(--dl-ink-mute);
		font-size: 14px;
		font-weight: 600;
		text-decoration: none;
	}
	.all:hover {
		color: var(--dl-accent);
	}
	/* 4장이면 제목이 한 줄 반만 남는 폭부터 3장씩 2줄(6편)로 둔다. */
	@media (max-width: 1080px) {
		.posts {
			grid-template-columns: repeat(3, minmax(0, 1fr));
			gap: 12px;
		}
		.posts > :global(:nth-child(n + 7)) {
			display: none;
		}
	}
	@media (max-width: 760px) {
		.chips {
			flex-wrap: nowrap;
			overflow-x: auto;
			scrollbar-width: none;
			margin-right: -16px;
			padding-right: 16px;
		}
		.chips::-webkit-scrollbar {
			display: none;
		}
		.fsearch {
			flex: 1 1 100%;
			width: 100%;
		}
		.posts {
			grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
			gap: 10px;
		}
		.posts > :global(:nth-child(n + 7)) {
			display: block;
		}
	}
</style>
