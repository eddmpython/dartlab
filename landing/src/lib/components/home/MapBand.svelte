<script lang="ts">
	// 산업지도로 가는 띠. 그림은 산업지도 화면을 찍은 것(static/home/map-band.webp)이다.
	// 빌드한 HTML 의 base 는 상대 경로라 CSS url() 대신 img 로 둔다(CSS 안의 상대 주소는 스타일 파일 기준으로 풀린다).
	import { base } from '$app/paths';

	let { industryCount }: { industryCount: number } = $props();
</script>

<section class="band">
	<img class="map" src="{base}/home/map-band.webp" alt="" width="1140" height="640" loading="lazy" decoding="async" />
	<div class="band-in">
		<small>산업지도</small>
		<h2>{industryCount > 0 ? `업종 ${industryCount}개, ` : ''}공급망으로<br />연결된 회사들</h2>
		<p>원의 크기는 소속 회사 수, 선은 거래 흐름입니다. 업종을 누르면 회사가 보입니다.</p>
		<a class="btn" href="{base}/map">산업지도 열기 →</a>
	</div>
</section>

<style>
	.band {
		position: relative;
		overflow: hidden;
		margin-top: 64px;
		color: #fff;
		background: #0b0a14;
	}
	.band::after {
		content: '';
		position: absolute;
		inset: 0;
		background: linear-gradient(90deg, #17123a 0%, #1d1747 42%, rgba(29, 23, 71, 0) 76%);
	}
	.map {
		position: absolute;
		right: 0;
		top: 50%;
		transform: translateY(-50%);
		width: auto;
		max-width: none;
		height: 120%;
	}
	.band-in {
		position: relative;
		z-index: 1;
		max-width: 1200px;
		margin: 0 auto;
		padding: 64px 24px;
	}
	.band-in > * {
		max-width: 520px;
	}
	small {
		display: block;
		color: #b9acff;
		font-weight: 700;
		font-size: 14px;
	}
	h2 {
		margin: 8px 0 0;
		font-size: 31px;
		line-height: 1.25;
		letter-spacing: -0.025em;
		font-weight: 800;
	}
	p {
		margin: 10px 0 0;
		color: #c9c6d8;
		font-size: 16px;
		line-height: 1.55;
	}
	.btn {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		height: 46px;
		margin-top: 24px;
		padding: 0 20px;
		border-radius: 12px;
		background: #fff;
		color: var(--dl-red-deep);
		font-weight: 700;
		font-size: 15px;
		text-decoration: none;
	}
	.btn:hover {
		background: var(--dl-accent-soft);
	}
	/* 폭이 줄면 그림이 글 아래로 들어오므로 어두운 바탕을 더 넓게 두고 글 폭을 줄인다. */
	@media (max-width: 1080px) {
		.band::after {
			background: linear-gradient(90deg, #17123a 0%, #1d1747 50%, rgba(29, 23, 71, 0.4) 80%, rgba(29, 23, 71, 0) 100%);
		}
		.band-in > * {
			max-width: 420px;
		}
	}
	@media (max-width: 760px) {
		.band-in > * {
			max-width: none;
		}
		.band {
			margin-top: 48px;
			background: #17123a;
		}
		.band::after {
			background: linear-gradient(180deg, rgba(11, 10, 20, 0.1) 0, #17123a 250px);
		}
		.map {
			top: 0;
			left: 50%;
			right: auto;
			transform: translateX(-50%);
			height: 260px;
		}
		.band-in {
			padding: 190px 16px 36px;
		}
		h2 {
			font-size: 24px;
		}
		p {
			font-size: 15px;
		}
	}
</style>
