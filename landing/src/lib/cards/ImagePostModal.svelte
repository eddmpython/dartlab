<script lang="ts">
	// 인스타그램에 게시한 카드뉴스 한 편을 여는 창. 왼쪽은 다 그린 장 그림(4:5)을 넘겨 보고, 오른쪽은 설명 글과
	// 다운로드, 인스타그램 게시물, 기업 페이지 링크다. 바탕 클릭과 Esc 로 닫고 방향키로 장을 넘긴다.
	import { Download, ExternalLink, Building2, X } from 'lucide-svelte';
	import ImageDeck from './ImageDeck.svelte';
	import type { PublishedCardNews } from '$lib/instagram';

	let {
		post,
		base = '',
		companyLink = true,
		onClose
	}: {
		post: PublishedCardNews;
		base?: string;
		/** 기업 페이지 안에서 열 때는 같은 페이지로 가는 링크라 숨긴다. */
		companyLink?: boolean;
		onClose: () => void;
	} = $props();

	let current = $state(0);
	let deck = $state<{ go: (index: number) => void } | null>(null);

	const images = $derived(post.images.map((path) => `${base}${path}`));
	const paras = $derived(
		post.caption
			.split(/\n\s*\n/)
			.map((p) => p.trim())
			.filter(Boolean)
	);
	const dateText = $derived(
		/^\d{4}-\d{2}-\d{2}$/.test(post.date)
			? new Date(`${post.date}T00:00:00`).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' })
			: post.date
	);

	function onKey(e: KeyboardEvent) {
		if (e.key === 'Escape') onClose();
		else if (e.key === 'ArrowRight') deck?.go(current + 1);
		else if (e.key === 'ArrowLeft') deck?.go(current - 1);
	}
</script>

<svelte:window onkeydown={onKey} />

<!-- 키보드는 창 전체(svelte:window)에서 Esc 와 방향키로 받는다. 바탕 클릭은 마우스로 닫는 보조 수단이다. -->
<!-- svelte-ignore a11y_click_events_have_key_events -->
<div class="post" role="dialog" tabindex="-1" aria-modal="true" aria-label="{post.corpName} 카드뉴스" onclick={onClose}>
	<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
	<div class="inner" role="document" onclick={(e) => e.stopPropagation()}>
		<div class="left">
			<ImageDeck bind:this={deck} bind:current {images} alt="{post.corpName} 카드뉴스" />
		</div>
		<aside class="right">
			<header class="head">
				<picture>
					<source srcset="{base}/avatar.webp" type="image/webp" />
					<img src="{base}/avatar.png" alt="DartLab" width="34" height="34" />
				</picture>
				<div class="who"><b>dartlab.ai</b><small>{dateText}</small></div>
			</header>
			<div class="scroll">
				<p class="corp">{post.corpName} · {post.code}</p>
				<h2>{post.title}</h2>
				{#each paras as para (para)}<p class="para">{para}</p>{/each}
			</div>
			<div class="actions">
				<a class="btn primary" href={images[current]} download="{post.slug}-{String(current + 1).padStart(2, '0')}.jpg">
					<Download size={16} /> 다운로드
				</a>
				<a class="btn" href={post.url} target="_blank" rel="noopener"><ExternalLink size={16} /> 인스타그램</a>
				{#if companyLink}
					<a class="btn" href="{base}/company/{post.code}"><Building2 size={16} /> 기업 페이지</a>
				{/if}
			</div>
		</aside>
		<button type="button" class="close" onclick={onClose} aria-label="닫기"><X size={20} /></button>
	</div>
</div>

<style>
	.post {
		position: fixed;
		inset: 0;
		z-index: 10060;
		display: flex;
		align-items: center;
		justify-content: center;
		padding: 3vh 3vw;
		background: rgba(23, 22, 29, 0.72);
		backdrop-filter: blur(4px);
	}
	.inner {
		position: relative;
		display: flex;
		height: min(90vh, 860px);
		max-width: 96vw;
		overflow: hidden;
		border-radius: 14px;
		background: #fffdf7;
		box-shadow: 0 24px 60px rgba(23, 22, 29, 0.35);
	}
	.left {
		flex: 0 0 auto;
		height: 100%;
		aspect-ratio: 4 / 5;
	}
	.right {
		display: flex;
		flex-direction: column;
		width: 380px;
		max-width: 42vw;
		height: 100%;
		border-left: 1px solid #e6e3dc;
		color: #17161d;
	}
	.head {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 16px 18px;
		border-bottom: 1px solid #e6e3dc;
	}
	.head img {
		border-radius: 50%;
	}
	.who {
		display: flex;
		flex-direction: column;
		line-height: 1.25;
	}
	.who b {
		font-size: 14px;
		font-weight: 800;
	}
	.who small {
		font-size: 12px;
		color: #726f79;
	}
	.scroll {
		flex: 1;
		overflow-y: auto;
		padding: 18px;
	}
	.corp {
		margin: 0 0 6px;
		font-size: 12.5px;
		font-weight: 700;
		color: #5b3fd0;
	}
	h2 {
		margin: 0 0 14px;
		font-size: 19px;
		font-weight: 800;
		line-height: 1.35;
		word-break: keep-all;
	}
	.para {
		margin: 0 0 12px;
		font-size: 14.5px;
		line-height: 1.65;
		color: #33313b;
		white-space: pre-line;
		word-break: keep-all;
	}
	.actions {
		display: grid;
		grid-auto-flow: column;
		grid-auto-columns: 1fr;
		gap: 6px;
		padding: 14px 18px 18px;
		border-top: 1px solid #e6e3dc;
	}
	.btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 5px;
		padding: 9px 8px;
		white-space: nowrap;
		border: 1px solid #d6d2c8;
		border-radius: 10px;
		background: #fff;
		color: #17161d;
		font-size: 13.5px;
		font-weight: 700;
		text-decoration: none;
	}
	.btn:hover {
		border-color: #5b3fd0;
		color: #5b3fd0;
	}
	.btn.primary {
		border-color: #5b3fd0;
		background: #5b3fd0;
		color: #fff;
	}
	.btn.primary:hover {
		background: #4a31b8;
		color: #fff;
	}
	.close {
		position: absolute;
		top: 12px;
		right: 12px;
		display: grid;
		place-items: center;
		width: 36px;
		height: 36px;
		border: 1px solid #e6e3dc;
		border-radius: 50%;
		background: #fffdf7;
		color: #17161d;
		cursor: pointer;
		z-index: 2;
	}
	@media (max-width: 820px) {
		.inner {
			flex-direction: column;
			height: auto;
			max-height: 92vh;
			overflow-y: auto;
		}
		.left {
			width: 100%;
			height: auto;
		}
		.right {
			width: 100%;
			max-width: none;
			height: auto;
			border-left: 0;
			border-top: 1px solid #e6e3dc;
		}
		.scroll {
			flex: 0 0 auto;
			overflow-y: visible;
		}
	}
	@media (max-width: 640px) {
		.post {
			padding: 0;
			background: #fffdf7;
			backdrop-filter: none;
		}
		.inner {
			width: 100vw;
			max-width: 100vw;
			height: 100dvh;
			max-height: 100dvh;
			border-radius: 0;
			box-shadow: none;
		}
		.close {
			top: calc(8px + env(safe-area-inset-top, 0px));
			left: 12px;
			right: auto;
		}
	}
</style>
