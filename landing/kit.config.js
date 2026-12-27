import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import { mdsvex } from 'mdsvex';
import { createHighlighter } from 'shiki';
import { visit } from 'unist-util-visit';
import { readdirSync, existsSync } from 'node:fs';
import { dirname, relative, resolve } from 'node:path';

const configuredBase = process.env.BASE_PATH || '';
if (configuredBase && (!configuredBase.startsWith('/') || configuredBase.endsWith('/'))) {
	throw new Error('BASE_PATH must begin with / and omit the trailing slash');
}
const basePath = /** @type {'' | `/${string}`} */ (configuredBase);
const projectRoot = resolve('..');
const repoBlobBase = 'https://github.com/eddmpython/dartlab/blob/master';

// 공시뷰어 동적 라우트(/viewer/company/[code]) prerender — 없으면 GitHub Pages 가 404.html(404 status) 로 fallback
// 해 콘솔 404 + 캐시 꼬임(ERR_CACHE) + 로드 실패 유발. 회사별 정적 shell(ssr=false) 로 200 응답.
// (옛 /company/[code] 회사 내러티브 페이지는 폐기 — 터미널 체계 일원화. map/companies 목록은 뷰어 prerender 에만 사용)
/**
 * @param {string} folder
 * @param {string} route
 */
function routeEntries(folder, route) {
	const directory = resolve('./static/map', folder);
	/** @type {`/${string}`[]} */
	const entries = [];
	if (existsSync(directory)) {
		for (const file of readdirSync(directory)) {
			if (file.endsWith('.json')) entries.push(`/${route}/${file.slice(0, -5)}`);
		}
	}
	return entries;
}

const viewerEntries = routeEntries('companies', 'viewer/company');
const industryEntries = routeEntries('industries', 'industry');

// 블로그 자산 폴백 — 아직 못 만든 이미지(FLUX webp 등)를 같은 글의 첫 SVG 로 대체한다. prerender 가 없는
// 자산을 404 로 만나면 handleHttpError 가 throw 해 deploy 가 중단되는데, 이 폴백이 src 를 실재 파일로 바꿔
// (1) 404 차단 + (2) 깨진 이미지 대신 그 글 다이어그램 노출. 파일명 `{글번호}-*` 규약 기반, 빌드 1회 스캔.
const blogAssetsDir = resolve('./static/blog/assets');
const blogAssetFiles = existsSync(blogAssetsDir) ? readdirSync(blogAssetsDir) : [];
/** @param {string} fileName */
function blogAssetFallback(fileName) {
	if (existsSync(resolve(blogAssetsDir, fileName))) return fileName; // 있으면 그대로 참조
	const m = fileName.match(/^(\d+)-/);
	if (!m) return fileName;
	const prefix = m[1] + '-';
	const svg = blogAssetFiles.filter((f) => f.startsWith(prefix) && f.endsWith('.svg')).sort()[0];
	return svg ?? fileName; // 같은 글 첫 SVG, 없으면 원본 유지(그 글에 SVG 도 없는 경우)
}

function rehypeBaseUrl() {
	/**
	 * @param {import('hast').Root} tree
	 * @param {{path?: string, history?: string[]}} file
	 */
	return (tree, file) => {
		// 호출 컨텍스트 식별: skill 본문이면 ./assets/foo → /skills/assets/foo,
		// 블로그(또는 그 외) 이면 /blog/assets/foo (기존 동작).
		const filePath = file?.path ?? file?.history?.[0] ?? '';
		const isSkillFile =
			filePath.includes('/skills/specs/') || filePath.includes('\\skills\\specs\\');
		const assetsBase = isSkillFile ? '/skills/assets/' : '/blog/assets/';

		visit(tree, 'element', (node) => {
			if (node.tagName === 'img' && typeof node.properties?.src === 'string') {
				const src = node.properties.src;
				// 1) 본문의 ./assets/foo.svg|webp|png 상대경로 →
				//    평면 구조 (skills 본문은 /skills/assets/, 그 외는 /blog/assets/) 로 변환.
				//    `./` 를 빠뜨린 `assets/foo` 도 같은 규칙으로 정규화한다. 정규화를 안 하면 그 src 가
				//    그대로 남아 페이지 URL 기준으로 /blog/assets/foo 로 잘못 풀리고, 누락 자산 폴백도
				//    못 타서 prerender 가 404 로 deploy 를 중단시킨다 (09-investment-stories 사고).
				const assetPrefix = src.startsWith('./assets/')
					? './assets/'
					: src.startsWith('assets/')
						? 'assets/'
						: null;
				if (assetPrefix) {
					const raw = src.slice(assetPrefix.length);
					// 블로그만 누락 자산 폴백(skill 자산은 평면 변환만). 없는 파일은 같은 글 첫 SVG 로.
					const fileName = isSkillFile ? raw : blogAssetFallback(raw);
					node.properties.src = `${basePath}${assetsBase}${fileName}`;
					return;
				}
				// 2) 절대경로 (/avatar.png 등) → basePath 접두
				if (src.startsWith('/')) {
					node.properties.src = basePath + src;
				}
			}
			if (node.tagName === 'a' && typeof node.properties?.href === 'string') {
				const href = node.properties.href;
				if (isSkillFile && (href.startsWith('../') || href.startsWith('./'))) {
					const target = resolve(dirname(filePath), href);
					if (target.startsWith(projectRoot)) {
						const rel = relative(projectRoot, target).replace(/\\/g, '/');
						node.properties.href = `${repoBlobBase}/${rel}`;
					}
					return;
				}
				if (
					isSkillFile &&
					(href.startsWith('/tests/') || href.startsWith('/src/') || href.startsWith('/scripts/'))
				) {
					node.properties.href = `${repoBlobBase}${href}`;
					return;
				}
				if (href.startsWith('/')) {
					node.properties.href = basePath + href;
				}
			}
		});
	};
}

/** @returns {import('svelte/compiler').PreprocessorGroup} */
function escapeSkillMarkdownForSvelte() {
	/** @param {string | undefined} filename */
	const isSkillSpec = (filename) =>
		filename?.endsWith('.md') &&
		(filename.includes('/skills/specs/') || filename.includes('\\skills\\specs\\'));

	/** @param {string} line */
	const escapeLine = (line) =>
		line
			.replace(/<(?![A-Za-z/!][^>]*>)(?!!--)(?!\?)(?!&[a-zA-Z#0-9]+;)/g, '&lt;')
			.replace(/\{/g, '\uE000')
			.replace(/\}/g, '\uE001')
			.replace(/\uE000/g, '{@html String.fromCharCode(123)}')
			.replace(/\uE001/g, '{@html String.fromCharCode(125)}');

	return {
		name: 'escape-skill-markdown-for-svelte',
		markup({ content, filename }) {
			if (!isSkillSpec(filename)) {
				return;
			}

			const lines = content.split('\n');
			let inFence = false;
			let inFrontmatter = lines[0]?.trim() === '---';
			let frontmatterClosed = false;

			const code = lines
				.map((line, index) => {
					const trimmed = line.trim();
					if (index > 0 && inFrontmatter && trimmed === '---') {
						inFrontmatter = false;
						frontmatterClosed = true;
						return line;
					}
					if (inFrontmatter && !frontmatterClosed) {
						return line;
					}
					if (/^(```|~~~)/.test(trimmed)) {
						inFence = !inFence;
						return line;
					}
					if (inFence) {
						return line;
					}
					return escapeLine(line);
				})
				.join('\n');

			return { code };
		}
	};
}

const highlighter = await createHighlighter({
	themes: ['github-dark'],
	langs: ['python', 'bash', 'powershell', 'json', 'yaml', 'toml', 'javascript', 'typescript', 'svelte', 'markdown', 'text']
});

/** @type {import('@sveltejs/kit/vite').Config} */
const config = {
	extensions: ['.svelte', '.md'],
	preprocess: [
		vitePreprocess(),
		escapeSkillMarkdownForSvelte(),
		mdsvex({
			extensions: ['.md'],
			rehypePlugins: [rehypeBaseUrl],
			highlight: {
				highlighter: (code, lang) => {
					const supported = highlighter.getLoadedLanguages();
					const safeLang = lang && supported.includes(lang) ? lang : 'text';
					const html = highlighter.codeToHtml(code, {
						lang: safeLang,
						theme: 'github-dark'
					});
					// 언어를 마크업에 남긴다. shiki 는 안 남긴다. dartlab 이야기 본문의 python 블록을
					// 페이지가 이 표시로 찾아 실행 셀로 승격시킨다(`blog/[slug]/+page.svelte`).
					const tagged = html.replace('<pre class="shiki', `<pre data-lang="${safeLang}" class="shiki`);
					return `{@html \`${tagged.replace(/`/g, '\\`').replace(/\$/g, '\\$')}\`}`;
				}
			}
		}),
		{
			// mdsvex가 frontmatter에서 생성한 첫 모듈만 변환한다. 본문 코드 예시는 보존한다.
			markup({ content, filename }) {
				if (!filename?.endsWith('.md')) return;
				const moduleCode = content.replace(
					/^(\s*)<script context="module">(?=\s*export const metadata\s*=)/,
					'$1<script module>'
				);
				// 제목이 없는 기존 영상에는 글의 제목을 접근성 이름으로 제공한다.
				if (!/^\s*<script module>\s*export const metadata\s*=/.test(moduleCode)) return;
				const code = moduleCode.replace(
					/^(\s*<iframe)(?=\s+src="https:\/\/www\.youtube\.com\/embed\/)(?![^>]*\stitle\s*=)/gm,
					'$1 title={metadata.title || "영상"}'
				);
				if (code !== content) return { code };
			}
		}
	],
	adapter: adapter({
		pages: 'build',
		assets: 'build',
		fallback: '404.html',
		precompress: false,
		strict: false
	}),
	prerender: {
		entries: ['*', '/docs/', '/blog/', '/cheatsheet', ...viewerEntries, ...industryEntries],
		handleHttpError: ({ path, referrer, message }) => {
			// basePath prefix 제거 후 검사 (CI에서 path는 /dartlab/... 형태)
			const stripped = basePath && path.startsWith(basePath) ? path.slice(basePath.length) : path;
			// /industry/ 는 아직 구현 전 — 무시
			if (stripped.startsWith('/industry/')) {
				return;
			}
			// /map/companies/ JSON fetch 실패는 무시 (뷰어 prerender 데이터)
			if (stripped.startsWith('/map/companies/')) {
				return;
			}
			// /feed/ RSS/iCal 링크 — 정적 파일이라 prerender 불필요
			if (stripped.startsWith('/feed/')) {
				return;
			}
			// /thumbnails/ blog 썸네일 — static 자산으로 build 에 복사되며 prerender 방문 불필요
			if (stripped.startsWith('/thumbnails/')) {
				return;
			}
			// app.html icon 링크. static/favicon.ico 는 build assets 로 복사되므로 prerender 방문 불필요.
			if (stripped === '/favicon.ico') {
				return;
			}
			// /skills/ 내부 spec 교차링크 — Skill OS spec 중 공개 페이지(index.json 등재)는 일부. 미등재 내부
			// SSOT spec(operation.* 하위·engines/recipes 깊은 하위 등) 링크는 prerender 페이지가 없어 404 →
			// 무시(공개 skill 은 entries 로 정상 prerender, 깊은 교차참조만 관용). 운영자 index.json 재생성 시 해소.
			if (stripped.startsWith('/skills/')) {
				return;
			}
			// /notebooks/[id] = 사용자 로컬(IndexedDB) 노트북. 런타임 uuid 라 prerender 불가 → SPA 셸이 클라 로드.
			if (stripped.startsWith('/notebooks/')) {
				return;
			}
			throw new Error(`${message} (linked from ${referrer})`);
		}
	},
	paths: {
		base: basePath,
		relative: false
	}
};

export default config;
