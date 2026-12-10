<script lang="ts">
	// SNS 채널 묶음 SSOT (GitHub·스타 배지·후원 하트·YouTube·Threads·Instagram).
	//
	// 이 컴포넌트가 마크업뿐 아니라 **자기 래퍼(nav)·간격·색·크기까지 전부 소유**한다. 예전에는 마크업만
	// 여기 있고 스타일은 terminal.css 의 `.dlTerm` 스코프에 있어서, 쓰는 표면마다 `.dlTerm` 래퍼와
	// `nav.sns` 를 각자 재현해야 했다. 하나라도 빠뜨리면 별 모양·간격이 표면마다 달라졌다(터미널 vs 노트북
	// 툴바 회귀). 이제는 어디서든 `<BrandSocial ... />` 한 줄이면 동일한 모양이 나온다.
	//
	// 헤더 좌측에 BrandSwitch 같은 컨트롤을 같은 행에 두려면 `leading` 스니펫으로 넘긴다.
	import type { Snippet } from 'svelte';
	import { fmtStars } from '../lib/githubStars';

	let {
		links,
		ghStars = null,
		onSupport,
		lang = 'kr',
		leading
	}: {
		links: { repo: string; youtube: string; threads: string; instagram: string };
		ghStars?: number | null;
		onSupport: () => void;
		lang?: 'kr' | 'en';
		leading?: Snippet;
	} = $props();

	const t = $derived(
		lang === 'en'
			? { star: 'Star on GitHub', support: 'Support & contribute', channels: 'dartlab channels' }
			: { star: 'GitHub 스타로 응원', support: '후원·기여', channels: 'dartlab 채널' }
	);
</script>

<nav class="sns" aria-label={t.channels}>
	{@render leading?.()}
	<a class="snsBtn" href={links.repo} target="_blank" rel="noopener" title="GitHub" aria-label="GitHub">
		<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4" /><path d="M9 18c-4.51 2-5-2-7-2" /></svg>
	</a>
	{#if ghStars != null}
		<a class="ghStars" href={links.repo} target="_blank" rel="noopener" title={t.star}><span class="ghStar">★</span>{fmtStars(ghStars)}</a>
	{/if}
	<button class="snsBtn snsHeart" onclick={onSupport} title={t.support} aria-label={t.support}>
		<svg viewBox="0 0 24 24" width="15" height="15" fill="rgba(251, 113, 133, 0.32)" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" /></svg>
	</button>
	<a class="snsBtn" href={links.youtube} target="_blank" rel="noopener" title="YouTube" aria-label="YouTube">
		<svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor" aria-hidden="true"><path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z" /></svg>
	</a>
	<a class="snsBtn" href={links.threads} target="_blank" rel="noopener" title="Threads · @dartlab.ai" aria-label="Threads">
		<svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor" aria-hidden="true"><path d="M12.186 24h-.007c-3.581-.024-6.334-1.205-8.184-3.509C2.35 18.44 1.5 15.586 1.472 12.01v-.017c.03-3.579.879-6.43 2.525-8.482C5.845 1.205 8.6.024 12.18 0h.014c2.746.02 5.043.725 6.826 2.098 1.677 1.29 2.858 3.13 3.509 5.467l-2.04.569c-1.104-3.96-3.898-5.984-8.304-6.015-2.91.022-5.11.936-6.54 2.717C4.307 6.504 3.616 8.914 3.589 12c.027 3.086.718 5.496 2.057 7.164 1.43 1.783 3.631 2.698 6.54 2.717 2.623-.02 4.358-.631 5.8-2.045 1.647-1.613 1.618-3.593 1.09-4.798-.31-.71-.873-1.3-1.634-1.75-.192 1.352-.622 2.446-1.284 3.272-.886 1.102-2.14 1.704-3.73 1.79-1.202.065-2.361-.218-3.259-.801-1.063-.689-1.685-1.74-1.752-2.964-.065-1.19.408-2.285 1.33-3.082.88-.76 2.119-1.207 3.583-1.291a13.853 13.853 0 0 1 3.02.142c-.126-.742-.375-1.332-.75-1.757-.513-.586-1.308-.883-2.359-.89h-.029c-.844 0-1.992.232-2.721 1.32L7.734 7.847c.98-1.454 2.568-2.256 4.478-2.256h.044c3.194.02 5.097 1.975 5.287 5.388.108.046.216.094.321.142 1.49.7 2.58 1.761 3.154 3.07.797 1.82.871 4.79-1.548 7.158-1.85 1.81-4.094 2.628-7.277 2.65Zm1.003-11.69c-.242 0-.487.007-.739.021-1.836.103-2.98.946-2.916 2.143.067 1.256 1.452 1.839 2.784 1.767 1.224-.065 2.818-.543 3.086-3.71a10.5 10.5 0 0 0-2.215-.221z" /></svg>
	</a>
	<a class="snsBtn" href={links.instagram} target="_blank" rel="noopener" title="Instagram · @dartlab.ai" aria-label="Instagram">
		<svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor" aria-hidden="true"><path d="M12 0C8.74 0 8.333.015 7.053.072 5.775.132 4.905.333 4.14.63c-.789.306-1.459.717-2.126 1.384S.935 3.35.63 4.14C.333 4.905.131 5.775.072 7.053.012 8.333 0 8.74 0 12s.015 3.667.072 4.947c.06 1.277.261 2.148.558 2.913.306.788.717 1.459 1.384 2.126.667.666 1.336 1.079 2.126 1.384.766.296 1.636.499 2.913.558C8.333 23.988 8.74 24 12 24s3.667-.015 4.947-.072c1.277-.06 2.148-.262 2.913-.558.788-.306 1.459-.718 2.126-1.384.666-.667 1.079-1.335 1.384-2.126.296-.765.499-1.636.558-2.913.06-1.28.072-1.687.072-4.947s-.015-3.667-.072-4.947c-.06-1.277-.262-2.149-.558-2.913-.306-.789-.718-1.459-1.384-2.126C21.319 1.347 20.651.935 19.86.63c-.765-.297-1.636-.499-2.913-.558C15.667.012 15.26 0 12 0zm0 2.16c3.203 0 3.585.016 4.85.071 1.17.055 1.805.249 2.227.415.562.217.96.477 1.382.896.419.42.679.819.896 1.381.164.422.36 1.057.413 2.227.057 1.266.07 1.646.07 4.85s-.015 3.585-.074 4.85c-.061 1.17-.256 1.805-.421 2.227-.224.562-.479.96-.899 1.382-.419.419-.824.679-1.38.896-.42.164-1.065.36-2.235.413-1.274.057-1.649.07-4.859.07-3.211 0-3.586-.015-4.859-.074-1.171-.061-1.816-.256-2.236-.421-.569-.224-.96-.479-1.379-.899-.421-.419-.69-.824-.9-1.38-.165-.42-.359-1.065-.42-2.235-.045-1.26-.061-1.649-.061-4.844 0-3.196.016-3.586.061-4.861.061-1.17.255-1.814.42-2.234.21-.57.479-.96.9-1.381.419-.419.81-.689 1.379-.898.42-.166 1.051-.361 2.221-.421 1.275-.045 1.65-.06 4.859-.06l.045.03zm0 3.678c-3.405 0-6.162 2.76-6.162 6.162 0 3.405 2.76 6.162 6.162 6.162 3.405 0 6.162-2.76 6.162-6.162 0-3.405-2.76-6.162-6.162-6.162zM12 16c-2.21 0-4-1.79-4-4s1.79-4 4-4 4 1.79 4 4-1.79 4-4 4zm7.846-10.405c0 .795-.646 1.44-1.44 1.44-.795 0-1.44-.646-1.44-1.44 0-.794.646-1.439 1.44-1.439.793-.001 1.44.645 1.44 1.439z" /></svg>
	</a>
</nav>

<style>
	/* 모양 SSOT. 옛 terminal.css `.dlTerm .sns*` 규칙을 컴포넌트가 회수했다(스코프 의존 제거).
	   치수·간격·별 배지는 컴포넌트가 고정해 모든 표면이 동일하고, 색만 CSS 변수로 열어 둔다.
	   기본값은 다크 서피스(터미널·카드·노트북·리포트) 기준. 라이트/다크 토글이 있는 랜딩 헤더는
	   래퍼에서 `--brandSocial-fg` 등만 자기 토큰으로 덮는다(변종 컴포넌트 만들지 않기 위함). */
	.sns {
		display: flex;
		align-items: center;
		gap: 1px;
	}
	.snsBtn {
		width: 24px;
		height: 24px;
		border-radius: 4px;
		display: flex;
		align-items: center;
		justify-content: center;
		color: var(--brandSocial-fg, #e2e8f0);
		text-decoration: none;
		transition: color 0.15s, background 0.15s;
		border: 0;
		background: transparent;
		padding: 0;
		cursor: pointer; /* button 으로도 쓰임(후원·기여) */
	}
	.snsBtn:hover {
		color: var(--brandSocial-fgHover, #ffffff);
		background: var(--brandSocial-bgHover, rgba(var(--tl-wash-rgb, 255, 255, 255), 0.08));
	}
	.snsHeart {
		color: #fb7185; /* 후원·기여 진입. 하트 핑크(살짝 채움) */
	}
	.snsHeart:hover {
		color: #fda4c0;
		background: var(--brandSocial-bgHover, rgba(var(--tl-wash-rgb, 255, 255, 255), 0.08));
	}
	.ghStars {
		/* GitHub 스타 라이브 배지. 사회적 증명(과홍보 아님) */
		display: inline-flex;
		align-items: center;
		gap: 3px;
		height: 24px;
		padding: 0 6px;
		border-radius: 4px;
		font-family: var(--dl-font-mono, ui-monospace, SFMono-Regular, Menlo, monospace);
		font-variant-numeric: tabular-nums;
		font-size: 11px;
		color: var(--brandSocial-count, var(--dl-ink-mute, #8a93a3));
		text-decoration: none;
		transition: color 0.15s, background 0.15s;
	}
	.ghStars:hover {
		color: var(--tl-warn, #fbbf24);
		background: var(--brandSocial-bgHover, rgba(var(--tl-wash-rgb, 255, 255, 255), 0.08));
	}
	.ghStars .ghStar {
		color: var(--tl-warn, #fbbf24);
		font-size: 10px;
		line-height: 1;
	}
	@media (max-width: 640px) {
		/* 스타수 배지(가장 덜 핵심) 숨김. brand+SNS 가 한 행에 줄바꿈 없이 들어가게. */
		.ghStars {
			display: none;
		}
	}
</style>
