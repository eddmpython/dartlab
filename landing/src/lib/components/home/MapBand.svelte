<script lang="ts">
	// 산업지도로 가는 띠. 그림은 종이 화면의 산업지도를 기본 보기로 찍은 것(static/home/map-band.webp)이다.
	// 빌드한 HTML 의 base 는 상대 경로라 CSS url() 대신 img 로 둔다(CSS 안의 상대 주소는 스타일 파일 기준으로 풀린다).
	import { base } from '$app/paths';
	import { ArrowRight } from 'lucide-svelte';

	let { industryCount }: { industryCount: number } = $props();
</script>

<section class="band">
	<a class="card" href="{base}/map">
		<div class="text">
			<small>산업지도</small>
			<h2>{industryCount > 0 ? `업종 ${industryCount}개를 ` : ''}공급망으로 연결해 봅니다</h2>
			<p>원의 크기는 소속 회사 수, 선은 거래 흐름입니다. 업종을 누르면 그 안의 회사가 보입니다.</p>
			<span class="btn">산업지도 열기 <ArrowRight size={16} strokeWidth={2.2} /></span>
		</div>
		<div class="art" aria-hidden="true">
			<img src="{base}/home/map-band.webp" alt="" width="1560" height="960" loading="lazy" decoding="async" />
		</div>
	</a>
</section>

<style>
	.band {
		max-width: 1200px;
		margin: 64px auto 0;
		padding: 0 24px;
	}
	.card {
		display: grid;
		grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
		align-items: stretch;
		min-height: 360px;
		overflow: hidden;
		border: 1px solid var(--dl-line);
		border-radius: 20px;
		background: var(--dl-paper, var(--dl-bg-raised));
		color: var(--dl-ink);
		text-decoration: none;
		transition: border-color 0.18s ease, box-shadow 0.18s ease;
	}
	.card:hover {
		border-color: var(--dl-line-strong);
		box-shadow: 0 10px 32px rgba(23, 22, 29, 0.07);
	}
	.text {
		display: flex;
		flex-direction: column;
		justify-content: center;
		padding: 48px 8px 48px 48px;
	}
	small {
		color: var(--dl-accent);
		font-size: 14px;
		font-weight: 700;
	}
	h2 {
		margin: 10px 0 0;
		font-size: 30px;
		line-height: 1.28;
		letter-spacing: -0.03em;
		font-weight: 800;
		color: var(--dl-ink-print);
		word-break: keep-all;
	}
	p {
		margin: 12px 0 0;
		color: var(--dl-ink-mute);
		font-size: 16px;
		line-height: 1.6;
		word-break: keep-all;
	}
	.btn {
		display: inline-flex;
		align-self: flex-start;
		align-items: center;
		gap: 6px;
		height: 44px;
		margin-top: 28px;
		padding: 0 18px;
		border-radius: 10px;
		background: var(--dl-red-deep);
		color: #fff;
		font-size: 15px;
		font-weight: 700;
		transition: background 0.15s ease;
	}
	.card:hover .btn {
		background: var(--dl-accent);
	}
	/* 그림은 왼쪽 끝을 종이색으로 흐려 글 칸과 이어지게 한다. */
	.art {
		position: relative;
		min-width: 0;
	}
	.art img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
		object-position: left center;
		mask-image: linear-gradient(90deg, transparent 0, #000 64px);
	}
	@media (max-width: 860px) {
		.card {
			grid-template-columns: minmax(0, 1fr);
		}
		.text {
			padding: 32px 24px 8px;
		}
		.art {
			height: 240px;
		}
		.art img {
			mask-image: linear-gradient(180deg, transparent 0, #000 40px);
		}
	}
	@media (max-width: 760px) {
		.band {
			margin-top: 48px;
			padding: 0 16px;
		}
		h2 {
			font-size: 23px;
		}
		p {
			font-size: 15px;
		}
	}
</style>
