<script lang="ts">
	// 글 카드 한 장(표지, 분류, 날짜, 제목, 요약). 첫 화면 글 목록과 기업 페이지의 그 회사 글 목록이 같이 쓴다.
	import { base } from '$app/paths';
	import { Calendar } from 'lucide-svelte';
	import CardThumb from '$lib/blog/CardThumb.svelte';
	import type { FeedItem } from '$lib/blog/posts';

	let { post }: { post: FeedItem } = $props();

	function assetUrl(path: string) {
		return /^https?:\/\//i.test(path) ? path : `${base}${path}`;
	}

	function formatDate(iso: string): string {
		return new Date(iso).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' });
	}
</script>

<a href="{base}/blog/{post.slug}" class="feed-card">
	<div class="feed-thumb">
		<CardThumb
			image={assetUrl(post.cardPreview)}
			imageWebp={post.cardPreviewWebp ? assetUrl(post.cardPreviewWebp) : undefined}
			keyword={post.cardKeyword}
			kicker={post.corpName ?? post.categoryLabel}
			alt={post.title}
		/>
	</div>
	<div class="feed-body">
		<div class="feed-meta">
			<span class="feed-badge">{post.categoryLabel}</span>
			<span class="feed-date"><Calendar size={12} /> {formatDate(post.date)} · {post.readingMinutes}분</span>
		</div>
		<h3 class="feed-title">{post.title}</h3>
		{#if post.description}<p class="feed-desc">{post.description}</p>{/if}
	</div>
</a>

<style>
	.feed-card {
		display: flex;
		flex-direction: column;
		gap: 0.7rem;
		color: inherit;
		text-decoration: none;
	}
	.feed-thumb {
		aspect-ratio: 1200 / 630;
		transition: transform 0.2s ease;
	}
	.feed-card:hover .feed-thumb {
		transform: translateY(-3px);
	}
	.feed-body {
		display: flex;
		flex-direction: column;
		gap: 0.35rem;
	}
	.feed-meta {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.5rem;
		font-size: 0.75rem;
		color: var(--dl-ink-dim);
	}
	.feed-badge {
		padding: 0.12rem 0.5rem;
		border-radius: 999px;
		font-weight: 700;
		color: var(--dl-red);
		background: color-mix(in srgb, var(--dl-red) 12%, transparent);
	}
	.feed-date {
		display: inline-flex;
		align-items: center;
		gap: 0.3rem;
	}
	.feed-title {
		margin: 0;
		font-size: 1rem;
		font-weight: 700;
		line-height: 1.4;
		color: var(--dl-ink);
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
	}
	.feed-card:hover .feed-title {
		color: var(--dl-red);
	}
	.feed-desc {
		margin: 0;
		font-size: 0.85rem;
		line-height: 1.55;
		color: var(--dl-ink-mute);
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
	}
</style>
