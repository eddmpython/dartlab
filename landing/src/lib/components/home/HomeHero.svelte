<script lang="ts">
	// 첫 화면 첫 섹션: 공시 반영 날짜, 제목, 회사 검색, 기업이야기가 있는 회사 알약, 분석 아바타.
	import { base } from '$app/paths';
	import CompanySearch from './CompanySearch.svelte';
	import { shortDate } from './homeTypes';

	let {
		companyCodes,
		storyCompanies,
		asOf
	}: { companyCodes: string[]; storyCompanies: { code: string; name: string }[]; asOf: string | null } = $props();
</script>

<section class="hero">
	<div class="hero-in">
		<div class="hero-main">
			{#if shortDate(asOf)}
				<span class="kick"><i></i>{shortDate(asOf)} 공시까지 반영</span>
			{/if}
			<h1>종목코드 하나로<br /><em>기업의 전체 이야기</em>를 봅니다</h1>
			<p class="sub">매일 나오는 공시와 재무 숫자를 정리했습니다.<br />회사를 검색하면 그 회사의 공시와 재무를 한 화면에서 봅니다.</p>
			<div class="search"><CompanySearch {companyCodes} /></div>
			{#if storyCompanies.length}
				<div class="chips">
					<span>기업이야기가 있는 회사</span>
					{#each storyCompanies as company (company.code)}
						<a href="{base}/company/{encodeURIComponent(company.code)}">{company.name}</a>
					{/each}
				</div>
			{/if}
		</div>
		<div class="hero-art" aria-hidden="true">
			<img src="{base}/avatar-analyze.webp" alt="" width="300" height="300" decoding="async" />
		</div>
	</div>
</section>

<style>
	.hero {
		position: relative;
		background:
			radial-gradient(700px 360px at 80% 42%, rgba(91, 63, 208, 0.1), transparent 70%),
			radial-gradient(circle, var(--dl-grid-dot) 1.1px, transparent 1.45px) 0 0 / 22px 22px,
			var(--dl-paper);
		border-bottom: 1px solid var(--dl-line);
	}
	.hero-in {
		display: grid;
		grid-template-columns: minmax(0, 1.25fr) minmax(0, 0.75fr);
		align-items: center;
		gap: 32px;
		max-width: 1200px;
		margin: 0 auto;
		/* 머리글(56px)이 화면 위에 고정되어 그만큼 더 비운다. */
		padding: 116px 24px 64px;
	}
	.kick {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		font-size: 14px;
		font-weight: 700;
		color: var(--dl-accent);
	}
	.kick i {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: var(--dl-accent);
		box-shadow: 0 0 0 4px rgba(91, 63, 208, 0.16);
	}
	h1 {
		margin: 14px 0 0;
		font-size: 46px;
		line-height: 1.18;
		letter-spacing: -0.035em;
		font-weight: 800;
		color: var(--dl-ink);
	}
	h1 em {
		font-style: normal;
		color: var(--dl-accent);
	}
	.sub {
		margin: 14px 0 0;
		color: var(--dl-ink-mute);
		font-size: 18px;
		line-height: 1.55;
	}
	.search {
		margin-top: 28px;
	}
	/* 회사 칩은 한 줄로 둔다. 넘치는 칩은 옆으로 넘기고 오른쪽 끝을 흐리게 한다. */
	.chips {
		margin-top: 16px;
		display: flex;
		flex-wrap: nowrap;
		overflow-x: auto;
		scrollbar-width: none;
		gap: 8px;
		align-items: center;
		mask-image: linear-gradient(90deg, #000 calc(100% - 40px), transparent);
	}
	.chips::-webkit-scrollbar {
		display: none;
	}
	.chips span,
	.chips a {
		flex: none;
		white-space: nowrap;
	}
	.chips span {
		color: var(--dl-ink-dim);
		font-size: 14px;
		margin-right: 4px;
	}
	.chips a {
		padding: 6px 13px;
		border-radius: 999px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-line);
		font-size: 14px;
		color: var(--dl-ink-mute);
		text-decoration: none;
	}
	.chips a:hover {
		border-color: var(--dl-accent);
		color: var(--dl-accent);
	}
	.hero-art {
		justify-self: center;
		filter: drop-shadow(0 24px 40px rgba(43, 33, 96, 0.28));
	}
	.hero-art img {
		display: block;
		width: 300px;
		height: 300px;
		object-fit: contain;
	}
	@media (max-width: 960px) {
		.hero-art img {
			width: 220px;
			height: 220px;
		}
		h1 {
			font-size: 38px;
		}
	}
	@media (max-width: 760px) {
		.hero-in {
			grid-template-columns: minmax(0, 1fr);
			padding: 84px 16px 44px;
		}
		.hero-art {
			display: none;
		}
		h1 {
			font-size: 30px;
		}
		.sub {
			font-size: 15.5px;
		}
		.sub br {
			display: none;
		}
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
		.chips span,
		.chips a {
			flex: none;
			white-space: nowrap;
		}
	}
</style>
