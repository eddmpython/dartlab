<script lang="ts">
	// 사이트 바닥글. 머리글에서 뺀 라이브러리 안내(Developers·Skills·Notebooks)와 SNS·후원을 여기에 모은다.
	import { base } from '$app/paths';
	import { brand } from '$lib/brand';

	const footerLinks = {
		'라이브러리': [
			{ label: 'Developers', href: `${base}/developers` },
			{ label: 'Skills', href: `${base}/skills` },
			{ label: 'Notebooks', href: `${base}/notebooks` },
			{ label: '시작하기', href: `${base}/skills/start.installUv` },
			{ label: '릴리즈', href: `${brand.repo}/releases` },
			{ label: 'PyPI', href: brand.pypi }
		],
		'리소스': [
			{ label: '블로그', href: `${base}/blog/` },
			{ label: 'GitHub', href: brand.repo },
			{ label: '이슈', href: `${brand.repo}/issues` },
			{ label: '데이터셋', href: `https://huggingface.co/datasets/${brand.hfRepo}` }
		],
		'커뮤니티': [
			{ label: 'YouTube · @eddmpython', href: brand.youtube },
			{ label: 'Threads · @dartlab.ai', href: brand.threads },
			{ label: 'Instagram · @dartlab.ai', href: brand.instagram },
			{ label: '이메일', href: 'mailto:eddmpython@gmail.com' }
		]
	};
</script>

<footer class="siteFooter">
	<div class="inner">
		<div class="grid">
			<div class="brandCol">
				<div class="brandRow">
					<picture>
						<source srcset="{base}/avatar.webp" type="image/webp" />
						<img src="{base}/avatar.png" alt="" width="22" height="22" loading="lazy" decoding="async" />
					</picture>
					<span>DartLab</span>
				</div>
				<p>{brand.description}</p>
				<a href={brand.coffee} target="_blank" rel="noopener" class="coffee">
					<img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" width="120" height="34" loading="lazy" decoding="async" />
				</a>
			</div>

			{#each Object.entries(footerLinks) as [title, links] (title)}
				<div>
					<h5>{title}</h5>
					<div class="links">
						{#each links as link (link.label)}
							<a
								href={link.href}
								target={link.href.startsWith('http') ? '_blank' : undefined}
								rel={link.href.startsWith('http') ? 'noopener' : undefined}
							>
								{link.label}
							</a>
						{/each}
					</div>
				</div>
			{/each}
		</div>

		<div class="bottom">
			<span>Apache License 2.0</span>
			<span>공시 숫자로 쓴 글이며 투자 권유가 아닙니다.</span>
			<span>Made by <a href="https://github.com/eddmpython">eddmpython</a></span>
		</div>
	</div>
</footer>

<style>
	.siteFooter {
		border-top: 1px solid var(--dl-mkt-border);
		background: var(--dl-mkt-bg-0);
		padding: 40px 24px 24px;
	}
	.inner {
		max-width: 1200px;
		margin: 0 auto;
	}
	.grid {
		display: grid;
		grid-template-columns: 1.2fr 1fr 1fr 1fr;
		gap: 32px;
		margin-bottom: 32px;
	}
	.brandRow {
		display: flex;
		align-items: center;
		gap: 7px;
		margin-bottom: 8px;
		font-size: 15px;
		font-weight: 800;
		color: var(--dl-ink);
	}
	.brandRow img {
		border-radius: 50%;
	}
	.brandCol p {
		max-width: 240px;
		margin: 0 0 12px;
		font-size: 13px;
		line-height: 1.6;
		color: var(--dl-ink-dim);
	}
	.coffee img {
		display: block;
	}
	h5 {
		margin: 0 0 12px;
		font-size: 12px;
		font-weight: 700;
		color: var(--dl-ink-mute);
	}
	.links {
		display: flex;
		flex-direction: column;
		gap: 7px;
	}
	.links a,
	.bottom a {
		font-size: 13px;
		color: var(--dl-ink-dim);
		text-decoration: none;
	}
	.links a:hover,
	.bottom a:hover {
		color: var(--dl-ink);
	}
	.bottom {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		gap: 6px 16px;
		padding-top: 16px;
		border-top: 1px solid var(--dl-mkt-border);
		font-size: 12px;
		color: var(--dl-ink-dim);
	}
	@media (max-width: 767px) {
		.grid {
			grid-template-columns: 1fr 1fr;
		}
		.brandCol {
			grid-column: span 2;
		}
		.bottom {
			flex-direction: column;
			align-items: center;
			text-align: center;
		}
	}
</style>
