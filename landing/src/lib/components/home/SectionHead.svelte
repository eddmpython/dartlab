<script lang="ts">
	// 첫 화면 섹션 머리: 제목, 한 줄 설명, 오른쪽 '더 보기' 링크. 오른쪽에 다른 것(글 검색)을 둘 때는 children.
	import type { Snippet } from 'svelte';

	let {
		title,
		sub = '',
		moreHref = '',
		moreLabel = '',
		children
	}: { title: string; sub?: string; moreHref?: string; moreLabel?: string; children?: Snippet } = $props();
</script>

<div class={['sh', { wrap: !!children }]}>
	<div class="sh-text">
		<h2>{title}</h2>
		{#if sub}<p>{sub}</p>{/if}
	</div>
	{#if children}
		{@render children()}
	{:else if moreHref}
		<a class="more" href={moreHref}>{moreLabel} ›</a>
	{/if}
</div>

<style>
	.sh {
		display: flex;
		align-items: flex-end;
		justify-content: space-between;
		gap: 16px;
		margin-bottom: 18px;
	}
	.sh-text {
		min-width: 0;
	}
	h2 {
		margin: 0;
		font-size: 25px;
		line-height: 1.25;
		letter-spacing: -0.025em;
		font-weight: 800;
		color: var(--dl-ink);
	}
	p {
		margin: 4px 0 0;
		color: var(--dl-ink-mute);
		font-size: 14.5px;
	}
	.more {
		flex: none;
		color: var(--dl-ink-mute);
		font-size: 14px;
		font-weight: 600;
		white-space: nowrap;
		text-decoration: none;
	}
	.more:hover {
		color: var(--dl-accent);
	}
	@media (max-width: 760px) {
		/* 오른쪽에 글 검색 같은 입력창을 둔 머리는 휴대폰에서 입력창을 제목 아래 한 줄로 내린다. */
		.sh.wrap {
			flex-wrap: wrap;
			gap: 12px;
		}
		h2 {
			font-size: 20px;
		}
		p {
			font-size: 13.5px;
		}
	}
</style>
