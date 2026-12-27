import assert from 'node:assert/strict';
import { test } from 'node:test';
import { compile, preprocess } from 'svelte/compiler';
import config from '../kit.config.js';

test('Markdown의 메타데이터와 스크립트 예시를 구분해 Svelte 경고 없이 컴파일한다', async () => {
	const filename = 'article.md';
	const source = [
		'---', 'title: 테스트 문서', '---', '',
		'예제', '', '```text', '<script context="module">', '```'
	].join('\n');
	const { code } = await preprocess(source, config.preprocess, { filename });
	const result = compile(code, { filename, generate: 'server' });
	assert.deepEqual(result.warnings, []);
	assert.match(result.js.code, /export const metadata/);
	assert.match(result.js.code, /테스트 문서/);
	assert.match(code, /context=(?:&quot;|")module(?:&quot;|")/);
});

test('영상에 글 제목을 제공하고 저자가 지정한 제목은 보존한다', async () => {
	const filename = 'video.md';
	const source = [
		'---', 'title: 기업 분석', '---', '',
		'<iframe src="https://www.youtube.com/embed/first"></iframe>', '',
		'<iframe src="https://www.youtube.com/embed/second" title="공시 읽기"></iframe>'
	].join('\n');
	const { code } = await preprocess(source, config.preprocess, { filename });
	assert.deepEqual(compile(code, { filename, generate: 'server' }).warnings, []);
	assert.match(code, /title=\{metadata\.title/);
	assert.match(code, /title="공시 읽기"/);
});
