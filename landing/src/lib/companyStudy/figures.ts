// 질문별 그래프의 좌표를 계산합니다. 모든 좌표는 그래프 영역의 가로와 세로를 100으로 본 값이므로 화면 폭이 달라져도 같은 모양입니다.
import { show, type Cell, type QuarterRow } from './quarters';

/** main: 질문이 묻는 값, ink: 비교하는 값, mid와 soft: 배경이 되는 값, paper: 경계 */
type Tone = 'main' | 'ink' | 'mid' | 'soft' | 'paper';
type Point = [x: number, y: number];
export interface Label { x: number; y: number; text: string; name?: string; more?: string; side: 'up' | 'down' | 'right' | 'middle' | 'end' | 'title' | 'start' | 'base'; tone?: Tone; minor?: boolean; edge?: boolean }
export interface Drawing {
	fills: { d: string; tone: Tone }[];
	lines: { d: string; tone: Tone; dash?: boolean }[];
	bars: { x: number; y: number; w: number; h: number; tone: Tone; dash?: boolean }[];
	dots: { x: number; y: number; tone: Tone; size?: number; kind?: 'said' | 'kept' | 'plan' | 'loss' }[];
	labels: Label[];
	// 기준선의 세로 위치입니다.
	rules: number[];
	// 색으로 구분하는 원인의 이름입니다.
	legend?: [name: string, tone: Tone][];
	// 시간축을 사용하지 않는 그래프는 전체 폭을 사용합니다.
	wide?: boolean;
}

const path = (points: Point[]) => points.map(([x, y], i) => `${i ? 'L' : 'M'}${+x.toFixed(2)} ${+y.toFixed(2)}`).join('');
/** 값의 범위를 세로 위치로 변환합니다. */
const scale = (low: number, high: number, top: number, bottom: number) => (value: number) => bottom - ((value - low) / (high - low || 1)) * (bottom - top);
/** 오른쪽 끝의 이름이 겹치지 않게 세로 간격을 확보합니다. */
function spread(labels: Label[], gap = 15) {
	const order = [...labels].sort((a, b) => a.y - b.y);
	order.forEach((label, i) => { label.y = Math.max(label.y, i ? order[i - 1].y + gap : gap / 2); });
	for (let i = order.length - 1, limit = 100 - gap / 2; i >= 0; limit = order[i].y - gap, i--) order[i].y = Math.min(order[i].y, limit);
	return labels;
}
/** 첫 분기의 직전 분기 이름입니다. */
function before(period: string) {
	const [year, quarter] = [Number(period.slice(0, 4)), Number(period.slice(5))];
	return quarter > 1 ? `${year}년 ${quarter - 1}분기` : `${year - 1}년 4분기`;
}

/** at은 값을 표시할 분기의 순서입니다. */
export function draw(row: QuarterRow, cell: Cell, axis: string[], at: number): Drawing {
	const d: Drawing = { fills: [], lines: [], bars: [], dots: [], labels: [], rules: [] };
	const { series = [], unit = '', digits = 0, start = 0 } = row;
	const count = axis.length;
	const last = count - 1;
	const x = (i: number) => ((i + 0.5) / count) * 100;
	const say = (value: number) => show(value, unit, digits);
	const delta = (value: number) => (value > 0 ? '+' : '') + show(value, '', digits);
	const bar = (i: number, from: number, to: number, tone: Tone, dash?: boolean, half = 31) => {
		if (Math.abs(from - to) > 0.01) d.bars.push({ x: x(i) - half / count, w: (half * 2) / count, y: Math.min(from, to), h: Math.abs(from - to), tone, dash });
	};
	const line = (values: number[], y: (value: number) => number, tone: Tone) => {
		d.lines.push({ d: path(values.map((value, i) => [x(i), y(value)])), tone });
		d.dots.push({ x: x(at), y: y(values[at]), tone });
	};
	/** 첫 분기와 선택한 분기의 값입니다. 최신 분기의 값은 오른쪽 이름과, 기준값은 기준선과 함께 표시합니다. */
	const mark = (values: number[], y: (value: number) => number, side: (value: number) => 'up' | 'down', { tone, text = (i) => say(values[i]), also = 0, minor }: { tone?: Tone; text?: (i: number) => string; also?: number; minor?: boolean } = {}) => {
		for (const i of new Set([0, also, at])) if (i !== last && values[i] !== start) d.labels.push({ x: i && x(i), y: y(values[i]), side: side(values[i]), text: text(i), tone: i === at ? tone : undefined, minor: minor && i !== at, edge: !i });
	};
	const ends: Label[] = [];
	const end = (name: string, text: string, y: number, tone?: Tone, more?: string, minor?: boolean) => ends.push({ x: 100, y, side: 'end', name, text, tone, more, minor });
	const base = (y: number, text = '0', side: 'base' | 'start' = 'base') => { d.rules.push(y); d.labels.push({ x: 0, y, side, text }); };
	const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);

	if (row.figure === 'area') {
		const y = scale(0, 100, 0, 100);
		let floor = axis.map(() => 0);
		series.forEach(({ name, values }, s) => {
			// 반올림한 비율의 합이 100과 다를 수 있으므로 마지막 항목은 100까지 채웁니다.
			const roof = floor.map((value, i) => (s === series.length - 1 ? 100 : value + values[i]));
			const edge = (from: number[]): Point[] => [[0, y(from[0])], ...from.map((value, i): Point => [x(i), y(value)]), [100, y(from[last])]];
			d.fills.push({ d: `${path([...edge(roof), ...edge(floor).reverse()])}Z`, tone: (['main', 'ink', 'mid', 'soft'] as const)[s] });
			if (s) d.lines.push({ d: path(edge(floor)), tone: 'paper' });
			const middle = (i: number) => y((floor[i] + roof[i]) / 2);
			const tone = s < 2 ? 'paper' : undefined;
			if (at) d.labels.push({ x: 0, y: middle(0), side: 'right', text: say(values[0]), tone });
			if (at !== last) d.labels.push({ x: x(at), y: middle(at), side: 'middle', text: say(values[at]), tone });
			end(name, say(values[last]), middle(last), s ? undefined : 'main');
			floor = roof;
		});
	} else if (row.figure === 'pair') {
		const sizes = series.slice(0, row.stack ?? 1);
		const gains = series.slice(sizes.length);
		const total = axis.map((_, i) => sum(sizes.map(({ values }) => values[i])));
		const upper = scale(0, Math.max(...total), 8, 38);
		d.rules.push(38);
		total.forEach((_, i) => { let from = 0; sizes.forEach(({ values }, s) => { bar(i, upper(from), upper(from + values[i]), s ? 'main' : 'mid'); from += values[i]; }); });
		// 규모를 나누어 표시하면 금액 대신 전체에서 차지하는 비율을 표시합니다.
		const rate = (values: number[], i: number) => `${((values[i] / total[i]) * 100).toFixed(1)}%`;
		if (sizes.length > 1) {
			const part = sizes.at(-1)!.values;
			mark(total, upper, () => 'up', { tone: 'main', text: (i) => rate(part, i) });
			sizes.forEach(({ name, values }, s) => end(name, rate(values, last), upper(s ? total[last] : total[last] / 2), s ? 'main' : undefined));
		} else {
			mark(total, upper, () => 'up');
			end(sizes[0].name, say(total[last]), upper(total[last]) + 6);
		}
		const all = gains.flatMap(({ values }) => values);
		const lower = scale(Math.min(0, ...all), Math.max(0, ...all), 55, 91);
		base(lower(0));
		gains.forEach(({ name, values }, s) => {
			const tone = s ? 'ink' : 'main';
			if (gains.length > 1) line(values, lower, tone);
			else values.forEach((value, i) => bar(i, lower(value), lower(0), tone));
			const most = gains.length > 1 ? 0 : values.reduce((best, value, i) => (Math.abs(value) > Math.abs(values[best]) ? i : best), 0);
			mark(values, lower, (value) => ((gains.length > 1 ? !s : value > 0) ? 'up' : 'down'), { tone, also: most });
			end(name, say(values[last]), lower(values[last]), tone);
		});
	} else if (row.figure === 'gap') {
		// 값이 셋이면 첫 번째는 차이의 원인이며 위쪽에 막대로 표시합니다.
		const cause = series.length > 2 ? series[0] : undefined;
		const [over, under] = series.slice(-2);
		if (cause) {
			const upper = scale(0, Math.max(...cause.values), 8, 32);
			d.rules.push(32);
			cause.values.forEach((value, i) => bar(i, upper(value), 32, 'mid'));
			mark(cause.values, upper, () => 'up');
			end(cause.name, say(cause.values[last]), upper(cause.values[last]) + 6);
		}
		const all = [...over.values, ...under.values, start];
		const y = scale(Math.min(...all), Math.max(...all), cause ? 47 : 10, cause ? 95 : 92);
		const edge = (values: number[]): Point[] => values.map((value, i) => [x(i), y(value)]);
		d.fills.push({ d: `${path([...edge(over.values), ...edge(under.values).reverse()])}Z`, tone: 'soft' });
		// 기준값에서 시작한 두 선이 모두 올라가면 기준값을 기준선 아래에 표시합니다.
		base(y(start), show(start), [over, under].every(({ values }) => values[0] === start && values[1] >= start) ? 'start' : 'base');
		line(over.values, y, 'ink'); line(under.values, y, 'main');
		mark(over.values, y, () => 'up', { tone: 'ink', minor: true }); mark(under.values, y, () => 'down', { tone: 'main', minor: true });
		end(over.name, say(over.values[last]), y(over.values[last]), 'ink');
		if (unit) end('두 선의 차이', say(Math.abs(over.values[last] - under.values[last])), y((over.values[last] + under.values[last]) / 2), undefined, undefined, true);
		end(under.name, say(under.values[last]), y(under.values[last]), 'main');
	} else if (row.figure === 'climb') {
		const levels = axis.reduce<number[]>((from, _, i) => [...from, from[i] + sum(series.map(({ values }) => values[i]))], [start]);
		const y = scale(Math.min(...levels), Math.max(...levels), 12, 86);
		const half = 31 / count;
		axis.forEach((_, i) => {
			const level = levels[i + 1];
			let from = levels[i];
			series.forEach(({ values }, s) => { bar(i, y(from), y(from + values[i]), s ? 'ink' : 'main'); from += values[i]; });
			d.lines.push({ d: path([[i ? x(i - 1) + half : 0, y(levels[i])], [x(i) + (level === levels[i] ? half : -half), y(levels[i])]]), tone: 'ink' });
			if (level !== levels[i]) d.labels.push({ x: x(i), y: y(level), side: level > levels[i] ? 'up' : 'down', text: delta(level - levels[i]), tone: i === at ? 'ink' : undefined });
		});
		d.lines.push({ d: path([[x(last) + half, y(levels[count])], [100, y(levels[count])]]), tone: 'ink' });
		d.labels.push({ x: 0, y: y(start), side: 'start', text: say(start), name: before(axis[0]) });
		if (series.length > 1) d.legend = series.map(({ name }, s) => [name, s ? 'ink' : 'main']);
		end(row.level!, say(levels[count]), y(levels[count]), 'ink');
	} else if (row.figure === 'fill') {
		const [need, have, raised] = series;
		const y = scale(0, Math.max(...need.values, ...have.values), raised ? 22 : 8, 100);
		need.values.forEach((value, i) => {
			bar(i, y(value), 100, 'mid'); bar(i, y(have.values[i]), 100, 'main', false, 18);
			if (value) d.labels.push({ x: x(i), y: y(have.values[i]), side: 'up', text: `${Math.round((have.values[i] / value) * 100)}%`, tone: i === at ? 'main' : undefined, minor: i !== at });
			if (raised?.values[i]) d.labels.push({ x: i && x(i), y: 5, side: 'middle', text: show(raised.values[i]), edge: !i });
		});
		if (raised) d.labels.push({ x: 100, y: 5, side: 'end', name: raised.name, text: '' });
		mark(need.values, y, () => 'up');
		end(need.name, say(need.values[last]), y(need.values[last]) + 6);
		end(have.name, say(have.values[last]), y(have.values[last]), 'main');
	} else if (row.figure === 'inout') {
		const [into, out] = series;
		const y = scale(Math.min(...out.values, row.plan ?? 0), Math.max(...into.values), 12, 88);
		const size = (value: number) => show(Math.abs(value), '', Math.abs(value) < 1 ? 1 : 0);
		d.rules.push(y(0));
		for (const [{ values }, tone] of [[into, 'mid'], [out, 'main']] as const) values.forEach((value, i) => {
			bar(i, y(value), y(0), tone);
			if (value) d.labels.push({ x: x(i), y: y(value), side: value > 0 ? 'up' : 'down', text: size(value), tone: i === at ? (value > 0 ? 'ink' : 'main') : undefined });
		});
		// 변동이 없는 분기를 선택하면 자료가 빠진 것과 구분할 수 있게 0을 표시합니다.
		if (!into.values[at] && !out.values[at]) d.labels.push({ x: x(at), y: y(0), side: 'up', text: '0', tone: 'ink' });
		d.labels.push({ x: 0, y: y(0), side: 'start', text: say(start), name: `${before(axis[0])} 보유` });
		end(row.level!, say(start + sum([...into.values, ...out.values])), y(0) - 12);
		if (row.plan) { bar(count, y(row.plan), y(0), 'main', true); d.labels.push({ x: x(count), y: y(row.plan), side: 'down', text: size(row.plan), name: `${out.name} 예정` }); }
	} else if (row.figure === 'grid') {
		const top = Math.max(...series.flatMap(({ values }) => values.map(Math.abs)));
		series.forEach(({ name, values, more }, s) => {
			const y = ((s + 0.5) / series.length) * 100;
			values.forEach((value, i) => d.dots.push({ x: x(i), y, tone: 'main', size: Math.sqrt(Math.abs(value) / top), kind: value < 0 ? 'loss' : undefined }));
			if (at !== last) d.labels.push({ x: x(at), y: y + 3 + Math.sqrt(Math.abs(values[at]) / top) * 9, side: 'down', text: say(values[at]) });
			end(name, say(values[last]), y, undefined, more);
		});
	} else if (row.figure === 'lane') {
		const lanes = row.lanes!;
		lanes.forEach(({ name, done, events }, s) => {
			const y = ((s + 0.6) / lanes.length) * 100;
			const where = (i: number) => (i / count) * 100;
			const kept = events.filter(([, kind]) => kind !== 'plan');
			const plan = events.find(([, kind]) => kind === 'plan');
			d.labels.push({ x: 0, y: ((s + 0.14) / lanes.length) * 100, side: 'title', text: name, name: done });
			d.lines.push({ d: path([[where(kept[0][0]), y], [where(kept.at(-1)![0]), y]]), tone: 'main' });
			if (plan) d.lines.push({ d: path([[where(kept.at(-1)![0]), y], [where(plan[0]), y]]), tone: 'main', dash: true });
			for (const [i, kind, text] of events) {
				d.dots.push({ x: where(i), y, tone: 'main', kind });
				d.labels.push({ x: where(i), y: y + (kind === 'said' ? -4 : 4), side: kind === 'said' ? 'up' : 'down', text, minor: true });
			}
		});
	} else {
		const items = cell.items!;
		const wide = 100 / items.length;
		const end = items.length - 1;
		let level = 0;
		const steps = items.map(([, amount], i) => { const from = i === end ? 0 : level; level = from + amount; return [from, level]; });
		const y = scale(Math.min(0, ...steps.flat()), Math.max(0, ...steps.flat()), 17, 90);
		d.rules.push(y(0));
		items.forEach(([name, amount, text], i) => {
			const [from, to] = steps[i].map(y);
			const center = (i + 0.5) * wide;
			d.bars.push({ x: center - wide * 0.33, w: wide * 0.66, y: Math.min(from, to), h: Math.abs(from - to), tone: i === end ? 'ink' : amount < 0 ? 'main' : 'mid' });
			if (i < end - 1) d.lines.push({ d: path([[center + wide * 0.33, to], [center + wide * 0.67, to]]), tone: 'ink' });
			d.labels.push({ x: center, y: 0, side: 'down', text: '', name });
			d.labels.push({ x: center, y: amount < 0 ? to : Math.min(from, to), side: amount < 0 ? 'down' : 'up', text, tone: i === end ? 'ink' : amount < 0 ? 'main' : undefined });
		});
		d.wide = true;
	}
	d.labels.push(...spread(ends, row.figure === 'grid' ? 20 : 15));
	return d;
}
