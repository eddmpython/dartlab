// AI 역할: 정상 의존과 잘못된 의존을 실제 파서와 메모리 파일로 대조한다.
// node --test tests/audit/uiArchitecture.test.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import { inspectUi } from './uiArchitecture.mjs';

const owner = 'ui/packages/surfaces/src/map/supplyConcentration.ts';
const barrel = 'ui/packages/surfaces/src/map/index.ts';
const card = 'ui/packages/surfaces/src/map/components/CompanyCard.svelte';
const compare = 'landing/src/routes/compare/+page.svelte';
const model = { elements: {
	display: { metadata: { code: owner, entry: 'supplyConcentration' } },
	card: { metadata: { code: card, targetOwner: 'display' } },
	comparison: { metadata: { code: compare, targetOwner: 'display' } }
} };

function fixture() {
	return new Map([
		['landing/package.json', JSON.stringify({ name: 'dartlab-landing', dependencies: { '@dartlab/ui-surfaces': '*' } })],
		['ui/apps/local/package.json', JSON.stringify({ name: '@dartlab/ui-local' })],
		['ui/packages/surfaces/package.json', JSON.stringify({
			name: '@dartlab/ui-surfaces',
			exports: { './map': { svelte: './src/map/index.ts' } }
		})],
		[owner, 'export function supplyConcentration() {}'],
		[barrel, 'export { supplyConcentration } from "./supplyConcentration";'],
		[card, `<script lang="ts">
			import { supplyConcentration as draw } from '../supplyConcentration';
			let value = $derived(draw());
		</script>`],
		[compare, `<script>
			import { supplyConcentration } from '@dartlab/ui-surfaces/map';
			supplyConcentration();
		</script>`]
	]);
}

test('상대경로 별칭과 package exports 재수출이 같은 함수 선언까지 이어진다', () => {
	const report = inspectUi(fixture(), model);
	assert.deepEqual(report.violations, []);
	assert.deepEqual(report.unknowns, []);
	assert.deepEqual(report.bindings.map(b => [b.path, b.target, b.line]), [[card, owner, 3], [compare, owner, 3]]);
	assert.deepEqual(report.edges, [{ from: 'landing', to: 'ui/packages/surfaces', count: 1, path: compare, line: 2 }]);
});

test('이름이 같은 다른 모듈로 재수출 대상을 바꾸면 비교 화면만 실패한다', () => {
	const paths = fixture();
	paths.set('ui/packages/surfaces/src/map/fake.ts', paths.get(owner));
	paths.set(barrel, 'export { supplyConcentration } from "./fake";');
	const report = inspectUi(paths, model);
	assert.deepEqual(report.bindings.map(b => b.path), [card]);
	assert.deepEqual(report.violations.map(v => [v.path, v.reason]), [[compare, 'target-not-called']]);
});

test('Svelte에서 TS로 옮겨도 실제 네임스페이스 호출을 검사한다', () => {
	const file = 'landing/src/lib/comparison.ts';
	const moved = structuredClone(model);
	moved.elements.comparison.metadata.code = file;
	const paths = fixture();
	const code = "import * as map from '@dartlab/ui-surfaces/map'; map.supplyConcentration();";
	paths.set(file, code);
	assert.deepEqual(inspectUi(paths, moved).bindings.map(b => b.path), [card, file]);
	paths.set(file, code.replace('import *', 'import type *'));
	assert.equal(inspectUi(paths, moved).violations[0]?.path, file);
});

test('사용하지 않는 import, 주석, 같은 이름의 매개변수와 타입 전용 참조는 실행 근거가 아니다', () => {
	for (const body of ['// draw()\nconst text = "draw()";', 'function render(draw: any) { draw(); }']) {
		const paths = fixture();
		paths.set(card, paths.get(card).replace('let value = $derived(draw());', body));
		assert.equal(inspectUi(paths, model).violations[0]?.path, card);
	}
	const paths = fixture();
	paths.set(card, paths.get(card).replace('import {', 'import type {'));
	assert.equal(inspectUi(paths, model).violations[0]?.path, card);
});

test('공용 모듈에서 앱으로 가는 재수출, require, 동적 import와 Svelte 마크업을 차단한다', () => {
	const paths = fixture();
	paths.set('landing/src/lib/private.ts', 'export const x = 0;');
	paths.set('ui/shared/example.js', `
		export { x } from '../../landing/src/lib/private';
		const location = '@dartlab/' + 'ui-local';
		import(location);
		require('$lib/private');
		import.meta.glob('../../landing/src/**/*.ts');
		// import('dartlab-landing');
	`);
	paths.set(card, paths.get(card) + '<button onclick={() => import("dartlab-landing")}>x</button>');
	const report = inspectUi(paths);
	assert.deepEqual(report.violations.map(v => v.reason), Array(5).fill('app-import'));
	assert.deepEqual(report.unknowns, []);
});

test('패키지 선언 누락, 공개하지 않은 경로, 상대경로로 다른 패키지에 직접 접근하는 변경을 구분한다', () => {
	const paths = fixture();
	paths.set('ui/apps/local/src/index.ts', "import '@dartlab/ui-surfaces/map';");
	paths.set('landing/src/illegal.ts', `
		import '@dartlab/ui-surfaces/private';
		import '../../ui/packages/surfaces/src/map/index';
	`);
	const report = inspectUi(paths);
	assert.deepEqual(report.violations.map(v => v.reason), ['undeclared-dependency', 'unresolved-import', 'private-path']);
});

test('각 앱의 $lib과 외부 CDN 상수는 허용하고 계산할 수 없는 동적 경로와 파싱 실패는 보고한다', () => {
	const paths = fixture();
	paths.set('ui/apps/local/src/lib/client.ts', 'export const base = "https://example.org/";');
	paths.set('ui/apps/local/src/index.ts', `
		import { base } from '$lib/client';
		import(base + 'client.js');
		import(getModuleName());
	`);
	paths.set('ui/shared/bad.svelte', '<script>import {</script>');
	paths.set('ui/shared/bad.ts', 'const x = ;');
	const report = inspectUi(paths);
	assert.deepEqual(report.violations, []);
	assert.deepEqual(report.unknowns.map(u => u.path).sort(), ['ui/apps/local/src/index.ts', 'ui/shared/bad.svelte', 'ui/shared/bad.ts']);
	assert.equal(report.unknowns.find(u => u.reason === 'dynamic-import')?.line, 4);
});
