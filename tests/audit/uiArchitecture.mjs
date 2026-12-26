// AI 역할: UI 패키지 의존 방향과 LikeC4의 화면 호출 대상을 실제 소스에서 대조한다.
// node tests/audit/uiArchitecture.mjs [--model <likec4.json>]
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { posix as path, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

// 기준 커밋 검사기는 저장소 밖에서도 현재 프로젝트에 설치한 컴파일러를 쓴다.
const root = process.cwd();
const require = createRequire(resolve(root, 'landing/package.json'));
const { parse } = require('svelte/compiler');
const ts = require('typescript');

const sourcePattern = /\.(?:[cm]?[jt]sx?|svelte)$/;
const manifestPattern = /^(?:landing|ui\/(?:apps|packages)\/[^/]+)\/package\.json$/;
const workspace = file => file.match(/^(landing|ui\/(?:apps|packages)\/[^/]+|ui\/shared)\//)?.[1];
const isApp = dir => dir === 'landing' || dir?.startsWith('ui/apps/');

function script(file, text) {
	if (!file.endsWith('.svelte')) return text;
	const { instance, module, fragment } = parse(text, { filename: file, modern: true });
	// 줄 번호를 유지하고 마크업에서는 실제 모듈 로딩 표현식만 가져온다.
	const parts = [instance, module].filter(Boolean).map(s => s.content);
	function markup(node) {
		if (!node || typeof node !== 'object') return;
		if (node.type === 'ImportExpression' || (node.type === 'CallExpression' && node.callee.name === 'require')) {
			parts.push(node);
		} else {
			for (const child of Object.values(node)) markup(child);
		}
	}
	markup(fragment);
	parts.sort((a, b) => a.start - b.start);
	let cursor = 0, result = '';
	for (const { start, end } of parts) {
		result += (cursor ? ';' : '') + text.slice(cursor, start).replace(/[^\r\n]/g, ' ') + text.slice(start, end);
		cursor = end;
	}
	return result;
}

function exported(manifest, subpath) {
	for (const [key, value] of Object.entries(manifest.exports ?? {})) {
		const [start, end] = key.split('*');
		if (end === undefined ? subpath !== key : !subpath.startsWith(start) || !subpath.endsWith(end)) continue;
		const entry = typeof value === 'string' ? value : value?.svelte ?? value?.import ?? value?.default;
		if (entry) return entry.replace('*', subpath.slice(start.length, subpath.length - (end?.length ?? 0)));
	}
}

function resolver(paths, manifests) {
	const names = new Map([...manifests].map(([dir, manifest]) => [manifest.name, dir]));
	return (file, specifier) => {
		const name = specifier.split(/[?#]/)[0];
		const pkg = name.split('/').slice(0, name.startsWith('@') ? 2 : 1).join('/');
		const dir = names.get(pkg);
		let dest;
		if (dir) {
			const entry = exported(manifests.get(dir), '.' + name.slice(pkg.length));
			if (!entry || workspace(path.join(dir, entry)) !== dir) return { dir, invalid: true };
			dest = path.join(dir, entry);
		} else if (name.startsWith('@dartlab/')) {
			return { invalid: true };
		} else if (name === './$types' || name === './$types.js') {
			return {}; // SvelteKit에서 생성하는 타입
		} else if (name.startsWith('.')) {
			dest = path.join(path.dirname(file), name);
		} else if (pkg === '$lib' || pkg === '$chart') {
			const app = workspace(file);
			const lib = isApp(app) ? app + '/src/lib' : 'landing/src/lib';
			dest = path.join(pkg === '$lib' ? lib : 'ui/shared/chart', name.slice(pkg.length));
		} else if (name.startsWith('/')) {
			dest = path.normalize(name.slice(1));
		} else {
			return {}; // 외부 모듈, $skills와 같은 자료 별칭
		}
		const candidates = [dest, dest.replace(/\.js$/, '.ts'), ...['.ts', '.js', '.tsx', '.jsx', '.svelte'].flatMap(
			ext => [dest + ext, dest + '/index' + ext]
		)];
		const target = candidates.find(candidate => paths.has(candidate));
		const code = !path.extname(dest) || sourcePattern.test(dest);
		return { dir: workspace(dest), target, dest, invalid: code && !target, direct: !dir };
	};
}

// CDN 주소 등 상수 선언을 따라가되 프로젝트 코드는 실행하지 않는다.
function literal(node, checker, seen = new Set()) {
	if (!node || seen.has(node)) return;
	if (ts.isStringLiteralLike(node)) return node.text;
	if (ts.isIdentifier(node)) {
		let symbol = checker.getSymbolAtLocation(node);
		if (symbol?.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
		const decl = symbol?.valueDeclaration;
		if (decl && ts.isVariableDeclaration(decl) && decl.parent.flags & ts.NodeFlags.Const) {
			return literal(decl.initializer, checker, new Set(seen).add(node));
		}
	}
	if (ts.isTemplateExpression(node)) {
		let result = node.head.text;
		for (const part of node.templateSpans) {
			if (/^https?:\/\/[^/]+\//.test(result)) return result;
			const value = literal(part.expression, checker, seen);
			if (value === undefined) return;
			result += value + part.literal.text;
		}
		return result;
	}
	if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.PlusToken) {
		const left = literal(node.left, checker, seen), right = literal(node.right, checker, seen);
		if (left !== undefined && right !== undefined) return left + right;
	}
}

function checkBindings(elements, files, checker, report) {
	for (const [key, { metadata: meta }] of Object.entries(elements)) {
		if (!meta?.targetOwner) continue;
		const file = meta.code ?? elements[meta.implementedBy]?.metadata?.code;
		if (!file || !sourcePattern.test(file)) continue;
		const owner = elements[meta.targetOwner]?.metadata;
		const target = owner?.code, entry = meta.targetEntry ?? owner?.entry;
		const source = files.get(file);
		let line = 0;
		function visit(node) {
			if (ts.isCallExpression(node)) {
				let symbol = checker.getSymbolAtLocation(node.expression);
				if (ts.isPropertyAccessExpression(node.expression)) {
					const namespace = checker.getSymbolAtLocation(node.expression.expression);
					if (namespace?.flags & ts.SymbolFlags.Alias && checker.getTypeOnlyAliasDeclaration(namespace)) {
						symbol = undefined;
					}
				}
				if (symbol?.flags & ts.SymbolFlags.Alias) {
					symbol = checker.getTypeOnlyAliasDeclaration(symbol) ? undefined : checker.getAliasedSymbol(symbol);
				}
				const fn = symbol?.valueDeclaration;
				if (fn && ts.isFunctionDeclaration(fn) && fn.name?.text === entry &&
					fn.getSourceFile().fileName === target && fn.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword)) {
					line = source.getLineAndCharacterOfPosition(node.getStart()).line + 1;
				}
			}
			if (!line) ts.forEachChild(node, visit);
		}
		if (source) visit(source);
		const evidence = { key, path: file, target, entry, line };
		if (line) report.bindings.push(evidence);
		else report.violations.push({ ...evidence, reason: 'target-not-called' });
	}
}

export function inspectUi(paths, model = { elements: {} }) {
	const report = { files: 0, imports: 0, edges: [], bindings: [], violations: [], unknowns: [] };
	const manifests = new Map(), files = new Map(), edges = new Map();
	for (const [file, text] of paths) {
		if (manifestPattern.test(file)) manifests.set(path.dirname(file), JSON.parse(text));
		if (!sourcePattern.test(file)) continue;
		report.files++;
		try {
			const kind = file.endsWith('.svelte') ? ts.ScriptKind.TS : undefined;
			files.set(file, ts.createSourceFile(file, script(file, text), ts.ScriptTarget.Latest, true, kind));
		} catch (error) {
			report.unknowns.push({ path: file, line: error.start?.line ?? 1, reason: error.message });
		}
	}
	const locate = resolver(paths, manifests);
	// 빌드 산출물이나 node_modules 링크 대신 검사한 소스만으로 참조를 연결한다.
	const options = { allowJs: true, allowNonTsExtensions: true, noLib: true, noEmit: true, types: [] };
	const program = ts.createProgram([...files.keys()], options, {
		...ts.createCompilerHost(options),
		getCurrentDirectory: () => '',
		getSourceFile: file => files.get(file),
		fileExists: file => files.has(file),
		readFile: file => files.get(file)?.text,
		resolveModuleNames: (names, file) => names.map(name => {
			const { target } = locate(file, name);
			if (files.has(target)) return { resolvedFileName: target, extension: ts.Extension.Ts };
		})
	});
	const checker = program.getTypeChecker();
	for (const [file, source] of files) {
		const from = workspace(file), manifest = manifests.get(from);
		const position = pos => ({ path: file, line: source.getLineAndCharacterOfPosition(pos).line + 1 });
		for (const diag of program.getSyntacticDiagnostics(source)) {
			report.unknowns.push({ ...position(diag.start), reason: 'TS' + diag.code });
		}
		function inspect(node, arg, glob = false) {
			report.imports++;
			const at = position(node.getStart());
			const specifier = literal(arg, checker);
			if (specifier === undefined) {
				report.unknowns.push({ ...at, reason: 'dynamic-import', expression: arg?.getText() });
				return;
			}
			const location = locate(file, specifier);
			if (glob && location.dest) {
				const matches = [...paths.keys()].filter(name => path.matchesGlob(name, location.dest));
				if (matches.length) {
					for (const target of matches) check({ target, dir: workspace(target), direct: true }, at, specifier);
					return;
				}
			}
			check(location, at, specifier);
		}
		function check({ dir: to, target, invalid, direct }, at, specifier) {
			const issue = reason => report.violations.push({ ...at, specifier, reason, target });
			if (to && to !== from) {
				const key = from + '>' + to;
				if (!edges.has(key)) edges.set(key, { from, to, count: 0, ...at });
				edges.get(key).count++;
				const dependency = manifests.get(to)?.name;
				if (isApp(to)) return issue('app-import');
				if (to !== 'ui/shared') {
					if (direct) return issue('private-path');
					if (![manifest?.dependencies, manifest?.peerDependencies, manifest?.devDependencies,
						manifest?.optionalDependencies].some(deps => deps && Object.hasOwn(deps, dependency))) {
						return issue('undeclared-dependency');
					}
				}
			}
			if (invalid) issue('unresolved-import');
		}
		function visit(node) {
			if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node) && node.moduleSpecifier) {
				inspect(node, node.moduleSpecifier);
			} else if (ts.isExternalModuleReference(node)) {
				inspect(node, node.expression);
			} else if (ts.isImportTypeNode(node)) {
				inspect(node, node.argument.literal);
			} else if (ts.isCallExpression(node) && (node.expression.kind === ts.SyntaxKind.ImportKeyword ||
				ts.isIdentifier(node.expression) && node.expression.text === 'require')) {
				inspect(node, node.arguments[0]);
			} else if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression) &&
				node.expression.name.text === 'glob' && ts.isMetaProperty(node.expression.expression) &&
				node.expression.expression.keywordToken === ts.SyntaxKind.ImportKeyword) {
				const arg = node.arguments[0];
				for (const part of arg && ts.isArrayLiteralExpression(arg) ? arg.elements : [arg]) inspect(node, part, true);
			}
			ts.forEachChild(node, visit);
		}
		visit(source);
	}
	report.edges = [...edges.values()];
	checkBindings(model.elements, files, checker, report);
	return report;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	const { values } = parseArgs({ options: { model: { type: 'string' } } });
	const paths = execFileSync('git', ['ls-files', '--cached', '--others', '--exclude-standard', '-z',
		'--', 'ui', 'landing/src', 'landing/package.json'],
		{ cwd: root, encoding: 'utf8' }).split('\0').filter(Boolean);
	const files = new Map(paths.map(file => [file, sourcePattern.test(file) || manifestPattern.test(file)
		? readFileSync(resolve(root, file), 'utf8') : null]));
	const report = inspectUi(files, values.model ? JSON.parse(readFileSync(values.model, 'utf8')) : undefined);
	console.log(JSON.stringify(report));
	if (!report.files || report.violations.length || report.unknowns.length) process.exitCode = 1;
}
