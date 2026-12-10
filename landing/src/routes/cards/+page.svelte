<script lang="ts">
	// 카드뉴스 화면 · 인스타그램에 게시한 새 카드뉴스(다 그린 장 그림)를 맨 앞에, 지난 카드뉴스(manifests/carousels.json 을
	// 화면에서 그리는 편)를 그 다음에 최신순으로 둔다. 회사 이름·종목코드·제목으로 거르고, ?sym=<코드> 는 그 회사로 거른 채,
	// ?post=<slug> 는 그 편을 연 채로 시작한다. 지난 카드뉴스는 화면에 들어올 때만 그린다(FeedCard).
	import type { PageData } from './$types';
	import { base } from '$app/paths';
	import { Search } from 'lucide-svelte';
	import { setStaticBase } from '@dartlab/ui-runtime/data/dartlabData';
	import { getPublicRuntime } from '$lib/runtime/publicRuntime';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import { loadMediaIndex } from '$lib/cards/media';
	import { loadCarousels, contractToCards } from '$lib/cards/contract';
	import type { MediaIndex, CarouselContract } from '$lib/cards/model';
	import PostModal from '$lib/cards/PostModal.svelte';
	import ImagePostModal from '$lib/cards/ImagePostModal.svelte';
	import FeedCard from '$lib/cards/FeedCard.svelte';
	import { latestCardNews, cardNewsBySlug, type PublishedCardNews } from '$lib/instagram';

	let { data }: { data: PageData } = $props();

	setStaticBase(base);
	const rt = getPublicRuntime();

	let media = $state<MediaIndex | null>(null);
	let posts = $state<CarouselContract[]>([]);
	let loaded = $state(false);
	let query = $state(data.sym || '');
	let visibleCount = $state(24);
	let sentinel = $state<HTMLDivElement | null>(null);
	let post = $state<{ code: string; slug: string; corpName: string } | null>(null);
	let imagePost = $state<PublishedCardNews | null>(cardNewsBySlug(data.post));

	const fresh = latestCardNews();

	loadMediaIndex().then((m) => (media = m));
	loadCarousels().then((p) => {
		// 계약 목록은 발행 최신순으로 온다(빌드가 date 내림차순으로 정렬한다).
		posts = p;
		loaded = true;
		// 터미널에서 종목코드로 들어왔는데 그 회사 카드뉴스가 없으면 전체 목록을 보인다.
		if (data.sym && !posts.some((x) => x.code === data.sym) && !fresh.some((x) => x.code === data.sym)) query = '';
		if (data.post && !imagePost) {
			const hit = posts.find((x) => x.slug === data.post);
			if (hit) post = { code: hit.code, slug: hit.slug, corpName: hit.name || media?.companies[hit.code]?.displayName || hit.code };
		}
	});

	function matches(q: string, ...fields: string[]): boolean {
		return fields.some((field) => field.toLowerCase().includes(q));
	}

	const q = $derived(query.trim().toLowerCase());
	const freshRows = $derived(q ? fresh.filter((x) => matches(q, x.corpName, x.code, x.title)) : fresh);

	const feedRows = $derived.by(() => {
		const rows = posts.map((p) => ({
			stockCode: p.code,
			slug: p.slug,
			title: p.title ?? '',
			caption: p.caption ?? '',
			pinnedComment: p.pinnedComment ?? '',
			standalone: !!p.standalone,
			leadCards: contractToCards(p),
			corpName: p.name || media?.companies[p.code]?.displayName || p.code
		}));
		return q ? rows.filter((r) => matches(q, r.corpName, r.stockCode, r.title)) : rows;
	});
	const visible = $derived(feedRows.slice(0, visibleCount));
	const total = $derived(fresh.length + posts.length);

	$effect(() => {
		if (!sentinel) return;
		const io = new IntersectionObserver(
			(e) => {
				if (e[0]?.isIntersecting && visibleCount < feedRows.length) visibleCount += 24;
			},
			{ rootMargin: '800px' }
		);
		io.observe(sentinel);
		return () => io.disconnect();
	});

	$effect(() => {
		query;
		visibleCount = 24;
	});
</script>

<svelte:head>
	<title>카드뉴스 · DartLab</title>
	<meta name="description" content="공시 숫자로 회사 하나를 카드 몇 장에 정리한 DartLab 카드뉴스. 넘겨 보고 내려받을 수 있습니다." />
</svelte:head>

<Header />

<main class="cards">
	<div class="wrap">
		<header class="head">
			<div>
				<h1>카드뉴스</h1>
				<p>공시 숫자로 회사 하나를 카드 몇 장에 정리합니다.{#if loaded}&nbsp;{total.toLocaleString('ko-KR')}편{/if}</p>
			</div>
			<label class="search">
				<Search size={16} />
				<input bind:value={query} spellcheck={false} placeholder="회사 이름, 종목코드" aria-label="카드뉴스 검색" />
			</label>
		</header>

		<div class="grid">
			{#each freshRows as item (item.slug)}
				<button type="button" class="tile" onclick={() => (imagePost = item)}>
					<span class="frame">
						<img src="{base}{item.images[0]}" alt="{item.corpName} 카드뉴스 표지" loading="lazy" decoding="async" />
						<span class="badge">{item.corpName}</span>
					</span>
				</button>
			{/each}
			{#each visible as row (row.slug)}
				<FeedCard {rt} code={row.stockCode} slug={row.slug} corpName={row.corpName} title={row.title} caption={row.caption} pinnedComment={row.pinnedComment} standalone={row.standalone} leadCards={row.leadCards} {base} {media} onOpen={() => (post = { code: row.stockCode, slug: row.slug, corpName: row.corpName })} />
			{/each}
		</div>
		<div bind:this={sentinel} class="sentinel"></div>
		{#if !loaded}
			<p class="empty">카드뉴스를 불러오는 중입니다.</p>
		{:else if feedRows.length === 0 && freshRows.length === 0}
			<p class="empty">{query ? `'${query}' 검색 결과가 없습니다.` : '게시한 카드뉴스가 없습니다.'}</p>
		{/if}
	</div>
	<Footer />
</main>

{#if post}
	<PostModal {rt} code={post.code} slug={post.slug} corpName={post.corpName} {media} {base} tone="light" onClose={() => (post = null)} />
{/if}
{#if imagePost}
	<ImagePostModal post={imagePost} {base} onClose={() => (imagePost = null)} />
{/if}

<style>
	.cards {
		min-height: 100vh;
		overflow-x: hidden;
		color: var(--dl-ink);
		background: var(--dl-bg-base);
	}
	.wrap {
		max-width: 1248px;
		margin: 0 auto;
		padding: 96px 24px 80px;
	}
	.head {
		display: flex;
		align-items: flex-end;
		justify-content: space-between;
		gap: 20px;
		margin-bottom: 28px;
	}
	h1 {
		margin: 0;
		font-size: 30px;
		font-weight: 800;
		letter-spacing: -0.02em;
	}
	.head p {
		margin: 6px 0 0;
		color: var(--dl-ink-dim);
		font-size: 14.5px;
	}
	.search {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 300px;
		padding: 0 14px;
		height: 42px;
		border: 1px solid var(--dl-line-strong);
		border-radius: 10px;
		background: var(--dl-bg-raised);
		color: var(--dl-ink-dim);
	}
	.search:focus-within {
		border-color: var(--dl-accent);
	}
	.search input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: transparent;
		color: var(--dl-ink);
		font-size: 14.5px;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
		gap: 22px;
		align-items: start;
	}
	.tile {
		display: block;
		width: 100%;
		padding: 0;
		border: 0;
		background: none;
		cursor: pointer;
	}
	.frame {
		position: relative;
		display: block;
		aspect-ratio: 4 / 5;
		overflow: hidden;
		border-radius: 16px;
		background: var(--dl-bg-deep);
		box-shadow: 0 0 0 1px var(--dl-line);
		transition:
			transform 0.18s ease,
			box-shadow 0.18s ease;
	}
	.tile:hover .frame,
	.tile:focus-visible .frame {
		transform: translateY(-3px);
		box-shadow:
			0 0 0 1px var(--dl-line),
			0 14px 32px rgba(23, 22, 29, 0.2);
	}
	.frame img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.badge {
		position: absolute;
		top: 14px;
		left: 16px;
		padding: 6px 13px;
		border-radius: 999px;
		background: rgba(23, 22, 29, 0.7);
		color: #fff;
		font-size: 13px;
		font-weight: 700;
	}
	.sentinel {
		height: 1px;
	}
	.empty {
		padding: 40px 0;
		color: var(--dl-ink-dim);
		text-align: center;
	}
	@media (max-width: 760px) {
		.wrap {
			padding: 80px 16px 64px;
		}
		.head {
			flex-direction: column;
			align-items: stretch;
		}
		.search {
			width: auto;
		}
	}
	@media (max-width: 640px) {
		.grid {
			grid-template-columns: 1fr;
			gap: 32px;
		}
	}
</style>
