<script lang="ts">
	// 첫 화면 글 카드 한 장(기업이야기 줄과 글 찾기가 같이 쓴다): 16:9 그림, 회사나 분류와 날짜, 제목 두 줄.
	import { base } from '$app/paths';
	import { assetUrl, shortDate, type ShelfPost } from './homeTypes';

	let { post, kicker }: { post: ShelfPost; kicker: string } = $props();
</script>

<a class="card" href="{base}/blog/{post.slug}">
	<div class="img">
		<picture>
			{#if post.cardPreviewWebp}<source srcset={assetUrl(base, post.cardPreviewWebp)} type="image/webp" />{/if}
			<img src={assetUrl(base, post.cardPreview)} alt="" loading="lazy" decoding="async" />
		</picture>
	</div>
	<div class="body">
		<small><span>{kicker}</span>{#if shortDate(post.date)}<i>&nbsp;·&nbsp;{shortDate(post.date)}</i>{/if}</small>
		<b>{post.title}</b>
	</div>
</a>

<style>
	.card {
		display: block;
		height: 100%;
		min-width: 0;
		overflow: hidden;
		border-radius: 16px;
		background: var(--dl-bg-raised);
		box-shadow: 0 1px 0 var(--dl-line);
		color: var(--dl-ink);
		text-decoration: none;
		transition: box-shadow 0.15s ease;
	}
	.card:hover {
		box-shadow: 0 0 0 1.5px var(--dl-accent);
	}
	.img {
		position: relative;
		aspect-ratio: 16 / 9;
		background: #ddd9cf;
		overflow: hidden;
	}
	.img img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
		transition: transform 0.25s ease;
	}
	.card:hover .img img {
		transform: scale(1.03);
	}
	.body {
		padding: 13px 15px 16px;
	}
	small {
		display: block;
		font-size: 12.5px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	small span {
		color: var(--dl-accent);
		font-weight: 700;
	}
	small i {
		font-style: normal;
		color: var(--dl-ink-dim);
	}
	b {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
		margin-top: 4px;
		font-size: 15px;
		line-height: 1.42;
		font-weight: 700;
	}
	@media (max-width: 760px) {
		.body {
			padding: 10px 11px 13px;
		}
		b {
			font-size: 14px;
		}
	}
</style>
