// scan surface 승격(단계-8 Phase2) · financeLiteRuntime 은 surface 로 이동, 본 worker 는 라우트가 생성(URL 상대경로)
// 하므로 landing 잔류. worker 번들은 svelte 컴포넌트를 파싱 못 하므로 배럴(.svelte 재export) 대신
// 순수 TS runtime sub-export(@dartlab/ui-surfaces/scan/runtime)만 import 한다(단계-8 worker 회귀 가드).
import { loadFinanceLiteRuntime } from '@dartlab/ui-surfaces/scan/runtime';
import { loadJson, setStaticBase } from '@dartlab/ui-runtime/data/dartlabData';

type BootMessage = {
	type: 'boot';
	basePath: string;
};

type FinanceMessage = {
	type: 'finance5y';
};

type WorkerMessage = BootMessage | FinanceMessage;

type RuntimeContext = {
	basePath: string;
};

type PriceSnapshotFile = {
	builtAt?: string;
	data?: Record<string, Record<string, unknown>>;
};

type NodeRow = Record<string, unknown> & {
	id: string;
	industry?: string;
	industryName?: string;
	color?: string;
};

let context: RuntimeContext | null = null;

self.onmessage = (event: MessageEvent<WorkerMessage>) => {
	const msg = event.data;
	if (msg.type === 'boot') {
		context = { basePath: msg.basePath };
		setStaticBase(msg.basePath);
		void boot(context);
		return;
	}
	if (msg.type === 'finance5y') {
		void loadFinance5y();
	}
};

async function boot(ctx: RuntimeContext) {
	try {
		setStaticBase(ctx.basePath);
		const ecosystem = await loadJson<any>('map/ecosystem.json', { fetchFn: fetch, required: true });
		const nodes = ((ecosystem?.nodes ?? []) as NodeRow[]).map(normalizeNode);
		postMessage({ type: 'ecosystem', nodes, industries: buildIndustries(nodes) });

		const [prices, meta] = await Promise.all([
			loadJson<PriceSnapshotFile>('map/prices-snapshot.json', { fetchFn: fetch }),
			loadJson<any>('map/meta.json', { fetchFn: fetch })
		]);
		const mergedNodes = mergePriceSnapshot(nodes, prices);
		postMessage({
			type: 'sidecars',
			nodes: mergedNodes,
			meta,
			industries: buildIndustries(mergedNodes)
		});
	} catch (err) {
		postMessage({ type: 'error', error: err instanceof Error ? err.message : String(err) });
	}
}

async function loadFinance5y() {
	try {
		const ctx = context;
		if (!ctx) throw new Error('scan runtime context 없음');
		const result = await loadFinanceLiteRuntime(fetch);
		postMessage({ type: 'finance5y', rows: result.rows, years: result.years });
	} catch (err) {
		postMessage({ type: 'finance5y-error', error: err instanceof Error ? err.message : String(err) });
	}
}

function normalizeNode(node: NodeRow): NodeRow {
	return node;
}

function buildIndustries(nodes: NodeRow[]) {
	const groups = new Map<string, { id: string; name: string; color: string; count: number }>();
	for (const node of nodes) {
		const id = String(node.industry || node.market || 'KRX');
		const item = groups.get(id) ?? {
			id,
			name: String(node.industryName || id),
			color: String(node.color || '#94a3b8'),
			count: 0
		};
		item.count += 1;
		groups.set(id, item);
	}
	return Array.from(groups.values());
}

function mergePriceSnapshot(nodes: NodeRow[], snapshot: PriceSnapshotFile | null): NodeRow[] {
	return nodes.map((node) => ({ ...node, ...snapshot?.data?.[node.id] }));
}
