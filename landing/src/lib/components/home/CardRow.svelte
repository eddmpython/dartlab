<script lang="ts">
	// 카드뉴스 가로 줄: 첫 장 그림(4:5)과 첫 장 문장. 누르면 카드뉴스 화면에서 그 편이 열린다.
	import { base } from '$app/paths';
	import ScrollRow from './ScrollRow.svelte';
	import SectionHead from './SectionHead.svelte';
	import { shortDate } from './homeTypes';

	interface Cover {
		slug: string;
		name: string;
		date: string;
		line: string;
		image: string | null;
	}

	let { cards, count }: { cards: Cover[]; count: number } = $props();
</script>

{#if cards.length}
	<section class="home-sec">
		<SectionHead title="카드뉴스" sub="한 회사, 한 주제를 카드 몇 장으로" moreHref="{base}/cards" moreLabel="카드뉴스 {count}편" />
		<ScrollRow label="카드뉴스">
			{#each cards as card (card.slug)}
				<a class="cover" href="{base}/cards?post={encodeURIComponent(card.slug)}">
					<div class="img">
						{#if card.image}
							<img src={card.image} alt="" loading="lazy" decoding="async" />
						{:else}
							<span class="ph">{card.name}</span>
						{/if}
					</div>
					<small>{card.name}{#if shortDate(card.date)}&nbsp;·&nbsp;{shortDate(card.date)}{/if}</small>
					<b>{card.line}</b>
				</a>
			{/each}
		</ScrollRow>
	</section>
{/if}

<style>
	.cover {
		flex: none;
		display: block;
		width: 200px;
		color: var(--dl-ink);
		text-decoration: none;
	}
	.img {
		position: relative;
		aspect-ratio: 4 / 5;
		overflow: hidden;
		border-radius: 12px;
		background: var(--dl-red-deep);
		box-shadow: 0 0 0 1px var(--dl-line);
	}
	.img img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
		transition: transform 0.25s ease;
	}
	.cover:hover .img img {
		transform: scale(1.03);
	}
	.ph {
		position: absolute;
		inset: auto 14px 14px;
		color: #fff;
		font-weight: 800;
		font-size: 18px;
		line-height: 1.3;
	}
	small {
		display: block;
		margin-top: 10px;
		color: var(--dl-ink-dim);
		font-size: 12.5px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	b {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
		margin-top: 2px;
		font-size: 14.5px;
		line-height: 1.4;
		font-weight: 600;
	}
	.cover:hover b {
		color: var(--dl-accent);
	}
	@media (max-width: 760px) {
		.cover {
			width: 150px;
		}
		b {
			font-size: 13.5px;
		}
	}
</style>
