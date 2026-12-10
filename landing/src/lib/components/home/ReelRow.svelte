<script lang="ts">
	// 릴스 가로 줄: 다트랩 인스타그램에 게시한 기업스토리 릴스 표지(9:16). 누르면 인스타그램 게시물이 새 탭으로 열리고,
	// 회사 이름은 그 회사 기업 페이지로 간다. 게시한 릴스가 없으면 줄 전체를 숨긴다.
	import { base } from '$app/paths';
	import { Play } from 'lucide-svelte';
	import ScrollRow from './ScrollRow.svelte';
	import SectionHead from './SectionHead.svelte';
	import { assetUrl, shortDate } from './homeTypes';
	import type { PublishedReel } from '$lib/instagram';

	let { reels, companyCodes }: { reels: PublishedReel[]; companyCodes: Set<string> } = $props();
</script>

{#if reels.length}
	<section class="home-sec">
		<SectionHead title="릴스" sub="회사 하나를 1분 영상으로" />
		<ScrollRow label="릴스">
			{#each reels as reel (reel.url)}
				<div class="reel">
					<a class="img" href={reel.url} target="_blank" rel="noopener" aria-label="{reel.corpName} 릴스 보기">
						<img src={assetUrl(base, reel.cover)} alt="" loading="lazy" decoding="async" />
						<span class="play"><Play size={18} fill="currentColor" /></span>
					</a>
					<small>
						{#if companyCodes.has(reel.code)}<a href="{base}/company/{reel.code}">{reel.corpName}</a>{:else}<span>{reel.corpName}</span>{/if}{#if shortDate(reel.date)}<i>&nbsp;·&nbsp;{shortDate(reel.date)}</i>{/if}
					</small>
					<b>{reel.title}</b>
				</div>
			{/each}
		</ScrollRow>
	</section>
{/if}

<style>
	.reel {
		flex: none;
		width: 180px;
	}
	.img {
		position: relative;
		display: block;
		aspect-ratio: 9 / 16;
		overflow: hidden;
		border-radius: 14px;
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
	.img:hover img {
		transform: scale(1.03);
	}
	.play {
		position: absolute;
		left: 10px;
		bottom: 10px;
		display: grid;
		place-items: center;
		width: 34px;
		height: 34px;
		border-radius: 50%;
		background: rgba(11, 10, 20, 0.6);
		color: #fff;
	}
	small {
		display: block;
		margin-top: 10px;
		font-size: 12.5px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	small a,
	small span {
		color: var(--dl-accent);
		font-weight: 700;
		text-decoration: none;
	}
	small a:hover {
		text-decoration: underline;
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
		margin-top: 2px;
		color: var(--dl-ink);
		font-size: 14.5px;
		line-height: 1.4;
		font-weight: 600;
	}
	@media (max-width: 760px) {
		.reel {
			width: 140px;
		}
		b {
			font-size: 13.5px;
		}
	}
</style>
