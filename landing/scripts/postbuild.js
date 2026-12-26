import { writeFileSync, readFileSync, mkdirSync, existsSync, copyFileSync, readdirSync } from 'fs';
import { resolve, dirname, relative } from 'path';
import { fileURLToPath } from 'url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const buildDir = resolve(__dirname, '..', 'build');
const projectRoot = resolve(__dirname, '..', '..');
const basePath = process.env.BASE_PATH || '';
const siteUrl = 'https://eddmpython.github.io/dartlab';
	const target = `${basePath}/skills`;
const extraPages = [
	{ loc: `${siteUrl}/scan`, changefreq: 'daily', priority: 0.95 },
	{ loc: `${siteUrl}/map`, changefreq: 'daily', priority: 0.92 },
	{ loc: `${siteUrl}/terminal`, changefreq: 'daily', priority: 0.92 },
	{ loc: `${siteUrl}/developers`, changefreq: 'weekly', priority: 0.85 }
];

const docsDir = resolve(buildDir, 'docs');

// GitHub Pages에서 쿼리로 공유한 기업 비교 주소가 404.html로 열리지 않도록 검사한다.
if (!existsSync(resolve(buildDir, 'compare.html')) && !existsSync(resolve(buildDir, 'compare', 'index.html'))) {
	throw new Error('기업 비교 정적 HTML 누락. /compare 직접 접속을 위해 prerender 설정을 확인하세요.');
}

// docs/index.html - redirect to Skill OS
const docsIndex = resolve(docsDir, 'index.html');
if (!existsSync(docsIndex)) {
	mkdirSync(docsDir, { recursive: true });
	writeFileSync(docsIndex, `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="0;url=${target}">
<link rel="canonical" href="${target}">
<title>Redirecting...</title>
</head>
<body>
<script>window.location.replace("${target}")</script>
</body>
</html>
`);
	console.log(`  -> docs/index.html redirect to ${target}`);
}

// blog/index.html - copy from blog.html if SvelteKit generated it as blog.html
const blogHtml = resolve(buildDir, 'blog.html');
const blogDir = resolve(buildDir, 'blog');
const blogIndex = resolve(blogDir, 'index.html');

if (existsSync(blogHtml) && !existsSync(blogIndex)) {
	mkdirSync(blogDir, { recursive: true });
	copyFileSync(blogHtml, blogIndex);
	console.log('  -> blog/index.html copied from blog.html');
}

// llms.txt + llms-full.txt - auto-generate from docs/ and blog/ markdown
function collectMdFiles(dir, prefix = '', options = {}) {
	const results = [];
	if (!existsSync(dir)) return results;
	const { includeIndex = false } = options;
	for (const entry of readdirSync(dir, { withFileTypes: true })) {
		if (entry.name === 'STATUS.md') continue;
		if (entry.name === 'index.md' && !includeIndex) continue;
		if (entry.name === '_deprecated' || entry.name === '_backup' || entry.name === '_reference') continue;
		const full = resolve(dir, entry.name);
		if (entry.isDirectory()) {
			results.push(...collectMdFiles(full, `${prefix}${entry.name}/`, options));
		} else if (entry.name.endsWith('.md')) {
			results.push({ path: full, rel: `${prefix}${entry.name}` });
		}
	}
	return results;
}

function extractTitle(content) {
	const fm = content.match(/^---\s*\n([\s\S]*?)\n---/);
	if (fm) {
		const titleMatch = fm[1].match(/title:\s*(.+)/);
		if (titleMatch) return titleMatch[1].trim().replace(/^['"]|['"]$/g, '');
	}
	const h1 = content.match(/^#\s+(.+)/m);
	if (h1) return h1[1].trim();
	return null;
}

function stripFrontmatter(content) {
	return content.replace(/^---\s*\n[\s\S]*?\n---\s*\n/, '').trim();
}

function normalizeLongDashes(text) {
	return String(text ?? '').replace(/[\u2014\u2013]/g, '-');
}

function writeMarkdownMirror(relPath, title, url, description, content) {
	const outPath = resolve(buildDir, 'markdown', relPath);
	const body = stripFrontmatter(content);
	const parts = [`# ${title}`, `Source: ${url}`];
	if (description) parts.push(`Summary: ${description}`);
	parts.push(body);
	mkdirSync(dirname(outPath), { recursive: true });
	writeFileSync(outPath, parts.join('\n\n').trim() + '\n', 'utf-8');
	return `${siteUrl}/markdown/${relPath.replace(/\\/g, '/')}`;
}

const blogRoot = resolve(projectRoot, 'blog');

const blogFiles = collectMdFiles(blogRoot, '', { includeIndex: true }).filter((file) =>
	/^[^/]+\/\d+-[^/]+\/index\.md$/.test(file.rel)
);

const sections = [
	{
		heading: 'Blog',
		description: 'DART, EDGAR, 사업보고서 읽기, 재무 해석, 데이터 자동화에 관한 장문 가이드.',
		files: blogFiles,
		urlPrefix: `${siteUrl}/blog/`,
		pathToUrl: (rel) => {
			const match = rel.match(/^[^/]+\/\d+-([^/]+)\/index\.md$/);
			return match?.[1] ?? rel.replace(/\.md$/, '');
		}
	}
];

let llmsTxt = `# DartLab - DART 전자공시 분석 Python 라이브러리

> One company map from electronic disclosure filings - DART (Korea) + EDGAR (US).
> DART 전자공시와 EDGAR 공시를 하나의 회사 맵으로 바꾸는 Python 라이브러리.

DartLab은 한국 DART 전자공시와 미국 SEC EDGAR 공시 문서를 하나의 회사 맵으로 바꾸는 Python 라이브러리다.
sections(topic × period 수평화)가 뼈대이고, 그 위에 재무제표(BS/IS/CF), 47개 재무비율, 7영역 인사이트 등급이 올라간다.
한국과 미국 상장기업을 종목코드 하나로 분석할 수 있다.
AI 크롤러와 답변 엔진을 위해 각 페이지의 markdown mirror도 함께 제공한다.

## Keywords
전자공시, DART, EDGAR, 사업보고서, 재무제표, 공시분석, financial statements, annual report, 10-K, XBRL, Python, dartlab

## AI 에이전트 바로 쓰기
웹 AI와 에이전트가 설치 없이 공시 데이터를 조회하는 길이다. 모든 주소는 읽기 전용 GET이고 키가 필요 없다.

- [SKILL.md](${siteUrl}/ai/dartlab/SKILL.md) - 파이썬 길과 HTTPS 길, 기간과 단위 읽는 규칙. Claude.ai 스킬 묶음: ${siteUrl}/ai/dartlab-skill.zip
- [openapi.json](${siteUrl}/ai/openapi.json) - ChatGPT GPT 작업(Actions)에 가져오는 읽기 전용 API 스키마
- 회사 찾기: https://eddmpython-dartlab.hf.space/api/search?q=삼성전자
- 재무제표(분기 단독 값): https://eddmpython-dartlab.hf.space/api/company/005930/show/IS (BS, CF, ratios)
- 사업보고서 목차: https://eddmpython-dartlab.hf.space/api/company/005930/panel/toc
- 사업보고서 본문 한 절: https://eddmpython-dartlab.hf.space/api/company/005930/panel?section={sectionKey}&periods=2025Q4 (section 없이 부르지 않는다)

`;

let fullParts = [];

for (const section of sections) {
	if (section.files.length === 0) continue;
	llmsTxt += `## ${section.heading}\n`;
	llmsTxt += `${section.description}\n\n`;
	for (const file of section.files) {
		const content = readFileSync(file.path, 'utf-8');
		const fm = extractFrontmatter(content);
		const title = normalizeLongDashes(extractTitle(content) || file.rel);
		const url = section.urlPrefix + section.pathToUrl(file.rel);
		const description = normalizeLongDashes(fm.description || '');
		const mirrorRelPath = `blog/${section.pathToUrl(file.rel)}.md`;
		const mirrorUrl = writeMarkdownMirror(mirrorRelPath, title, url, description, content);
		const detail = description ? ` - ${description}` : '';
		llmsTxt += `- [${title}](${url})${detail} | Markdown: ${mirrorUrl}\n`;
		fullParts.push(`# ${title}\n\nSource: ${url}\n\n${stripFrontmatter(content)}`);
	}
	llmsTxt += '\n';
}

// Skills - inject from compiled SSOT catalog.json (src/dartlab/skills/catalog.json)
const skillsIndexPath = resolve(projectRoot, 'src', 'dartlab', 'skills', 'catalog.json');
let skillEntries = [];
if (existsSync(skillsIndexPath)) {
	try {
		const skillsRaw = JSON.parse(readFileSync(skillsIndexPath, 'utf-8'));
		skillEntries = (skillsRaw.skills || []).filter((s) => s.category !== 'capability');
	} catch (err) {
		console.warn(`  -> skills index parse failed: ${err.message}`);
	}
}

if (skillEntries.length > 0) {
	llmsTxt += `## Skills\n`;
	llmsTxt += `사람과 LLM이 같은 절차로 작업하는 실행 문서. 각 skill 은 직접 링크·인용·인덱싱이 가능한 전용 페이지를 가진다.\n\n`;
	for (const skill of skillEntries) {
		const url = `${siteUrl}/skills/${skill.id}`;
		const title = normalizeLongDashes(skill.title || skill.id);
		const purpose = normalizeLongDashes(skill.purpose || '').replace(/\s+/g, ' ').trim();
		llmsTxt += `- [${title}](${url})${purpose ? ` - ${purpose}` : ''}\n`;
	}
	llmsTxt += '\n';
}

const llmsContent = llmsTxt.trim() + '\n';
writeFileSync(resolve(buildDir, 'llms.txt'), llmsContent, 'utf-8');
writeFileSync(resolve(__dirname, '..', 'static', 'llms.txt'), llmsContent, 'utf-8');
console.log(`  -> llms.txt generated (${sections.reduce((n, s) => n + s.files.length, 0)} files + ${skillEntries.length} skills)`);

const fullContent = fullParts.join('\n\n---\n\n') + '\n';
writeFileSync(resolve(buildDir, 'llms-full.txt'), fullContent, 'utf-8');
console.log(`  -> llms-full.txt generated (${Math.round(fullParts.join('').length / 1024)}KB)`);

// sitemap.xml - auto-generate with blog + skills
function extractFrontmatter(content) {
	const fm = content.match(/^---\s*\n([\s\S]*?)\n---/);
	if (!fm) return {};
	const result = {};
	for (const line of fm[1].split('\n')) {
		const m = line.match(/^(\w+):\s*(.+)/);
		if (m) result[m[1]] = m[2].trim().replace(/^['"]|['"]$/g, '');
	}
	return result;
}

const blogPosts = blogFiles.map(f => {
	const content = readFileSync(f.path, 'utf-8');
	const fm = extractFrontmatter(content);
	const slugMatch = f.rel.match(/^[^/]+\/\d+-([^/]+)\/index\.md$/);
	const slug = slugMatch?.[1] ?? f.rel.replace(/\.md$/, '');
	return {
		loc: `${siteUrl}/blog/${slug}`,
		priority: '0.8',
		changefreq: 'monthly',
		lastmod: fm.date || null,
		title: normalizeLongDashes(fm.title || slug),
		description: normalizeLongDashes(fm.description || ''),
		date: fm.date || null
	};
});

const blogCategories = [...new Set(blogFiles
	.map(f => {
		const content = readFileSync(f.path, 'utf-8');
		const fm = extractFrontmatter(content);
		return fm.category || null;
	})
	.filter(Boolean))];

const blogSeries = [...new Set(blogFiles
	.map(f => {
		const content = readFileSync(f.path, 'utf-8');
		const fm = extractFrontmatter(content);
		return fm.series || null;
	})
	.filter(Boolean))];

let sitemap = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n`;
sitemap += `  <url>\n    <loc>${siteUrl}/</loc>\n    <changefreq>weekly</changefreq>\n    <priority>1.0</priority>\n  </url>\n`;
sitemap += `  <url>\n    <loc>${siteUrl}/blog/</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.9</priority>\n  </url>\n`;
sitemap += `  <url>\n    <loc>${siteUrl}/skills</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.85</priority>\n  </url>\n`;
for (const skill of skillEntries) {
	sitemap += `  <url>\n    <loc>${siteUrl}/skills/${skill.id}</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.6</priority>\n  </url>\n`;
}
for (const extraPage of extraPages) {
	sitemap += `  <url>\n    <loc>${extraPage.loc}</loc>\n    <changefreq>${extraPage.changefreq}</changefreq>\n    <priority>${extraPage.priority}</priority>\n  </url>\n`;
}
for (const category of blogCategories) {
	sitemap += `  <url>\n    <loc>${siteUrl}/blog/category/${category}</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.75</priority>\n  </url>\n`;
}
for (const series of blogSeries) {
	sitemap += `  <url>\n    <loc>${siteUrl}/blog/series/${series}</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.72</priority>\n  </url>\n`;
}
for (const p of blogPosts) {
	sitemap += `  <url>\n    <loc>${p.loc}</loc>\n    <changefreq>${p.changefreq}</changefreq>\n    <priority>${p.priority}</priority>\n`;
	if (p.lastmod) sitemap += `    <lastmod>${p.lastmod}</lastmod>\n`;
	sitemap += `  </url>\n`;
}
// 기업 페이지 · 미리 만든 build/company/<코드>.html 을 그대로 싣는다(글이나 카드뉴스가 있는 회사만 만들어진다).
const companyDir = resolve(buildDir, 'company');
const companyPages = existsSync(companyDir)
	? readdirSync(companyDir).filter((name) => name.endsWith('.html')).map((name) => name.slice(0, -'.html'.length))
	: [];
for (const code of companyPages) {
	sitemap += `  <url>\n    <loc>${siteUrl}/company/${code}</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.8</priority>\n  </url>\n`;
}

sitemap += `</urlset>\n`;

writeFileSync(resolve(buildDir, 'sitemap.xml'), sitemap, 'utf-8');
writeFileSync(resolve(__dirname, '..', 'static', 'sitemap.xml'), sitemap, 'utf-8');
console.log(`  -> sitemap.xml generated (${blogPosts.length} blog posts + ${companyPages.length} company pages + ${skillEntries.length} skills)`);

// RSS feed (Atom)
const feedUpdated = blogPosts.length > 0 ? blogPosts[0].date || new Date().toISOString().slice(0, 10) : new Date().toISOString().slice(0, 10);

let atom = `<?xml version="1.0" encoding="UTF-8"?>\n`;
atom += `<feed xmlns="http://www.w3.org/2005/Atom">\n`;
atom += `  <title>DartLab Blog</title>\n`;
atom += `  <subtitle>DART 전자공시 데이터 분석 - Read Beyond the Numbers</subtitle>\n`;
atom += `  <link href="${siteUrl}/feed.xml" rel="self" type="application/atom+xml"/>\n`;
atom += `  <link href="${siteUrl}/blog/" rel="alternate" type="text/html"/>\n`;
atom += `  <id>${siteUrl}/blog/</id>\n`;
atom += `  <updated>${feedUpdated}T00:00:00Z</updated>\n`;
atom += `  <author>\n    <name>eddmpython</name>\n    <uri>https://github.com/eddmpython</uri>\n  </author>\n`;

for (const p of blogPosts) {
	atom += `  <entry>\n`;
	atom += `    <title>${p.title.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</title>\n`;
	atom += `    <link href="${p.loc}" rel="alternate" type="text/html"/>\n`;
	atom += `    <id>${p.loc}</id>\n`;
	if (p.date) atom += `    <published>${p.date}T00:00:00Z</published>\n`;
	if (p.date) atom += `    <updated>${p.date}T00:00:00Z</updated>\n`;
	if (p.description) atom += `    <summary>${p.description.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</summary>\n`;
	atom += `  </entry>\n`;
}

atom += `</feed>\n`;

writeFileSync(resolve(buildDir, 'feed.xml'), atom, 'utf-8');
console.log(`  -> feed.xml generated (${blogPosts.length} entries)`);
