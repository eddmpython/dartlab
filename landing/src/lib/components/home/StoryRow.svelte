<script lang="ts">
	// 기업이야기 가로 줄: 넓은 화면은 4장이 보이고 옆으로 넘긴다.
	import { base } from '$app/paths';
	import ScrollRow from './ScrollRow.svelte';
	import SectionHead from './SectionHead.svelte';
	import ShelfCard from './ShelfCard.svelte';
	import type { ShelfPost } from './homeTypes';

	let { stories, count }: { stories: ShelfPost[]; count: number } = $props();
</script>

{#if stories.length}
	<section class="home-sec">
		<SectionHead
			title="기업이야기"
			sub="공시 숫자로 읽는 회사의 사업 구조"
			moreHref="{base}/blog/category/company-story"
			moreLabel="기업이야기 {count}편"
		/>
		<ScrollRow label="기업이야기">
			{#each stories as post (post.slug)}
				<div class="cell"><ShelfCard {post} kicker={post.corpName ?? post.categoryLabel} /></div>
			{/each}
		</ScrollRow>
	</section>
{/if}

<style>
	.cell {
		flex: none;
		width: calc((100% - 48px) / 4);
	}
	@media (max-width: 1080px) {
		.cell {
			width: calc((100% - 32px) / 3);
		}
	}
	@media (max-width: 760px) {
		.cell {
			width: 240px;
		}
	}
</style>
