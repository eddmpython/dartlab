// 질문별 그래프의 좌표를 계산합니다. 모든 좌표는 그래프 영역의 가로와 세로를 100으로 본 값이므로 화면 폭이 달라져도 같은 모양입니다.
// 숫자는 비교하는 두 분기에만 표시합니다. 보고 있는 분기가 최신 분기이면 값을 오른쪽의 이름과 함께 표시합니다.
import { show, type Cell, type QuarterRow } from './quarters';

/** main: 질문이 묻는 값, ink: 비교하는 값, mid와 soft: 배경이 되는 값, paper: 경계 */
type Tone = 'main' | 'ink' | 'mid' | 'soft' | 'paper';
type Point = [x: number, y: number];
/** minor는 좁은 화면에서 생략하는 이름이고, lean은 이웃한 두 분기의 숫자가 겹치지 않게 정렬하는 방향입니다. on은 숫자의 배경색입니다. */
export interface Label { x: number; y: number; text: string; name?: string; side: 'up' | 'down' | 'middle' | 'end' | 'title' | 'start' | 'base'; tone?: Tone; minor?: boolean; lean?: 'left' | 'right'; on?: Tone }
export interface Drawing {
	fills: { d: string; tone: Tone }[];
	lines: { d: string; tone: Tone; dash?: boolean }[];
	bars: { x: number; y: number; w: number; h: number; tone: Tone; dash?: boolean }[];
	dots: { x: number; y: number; tone: Tone; size?: number; kind?: 'said' | 'kept' | 'plan' | 'loss' }[];
	labels: Label[];
	// 기준선과 눈금선의 세로 위치입니다.
	rules: number[];
	// 색으로 구분하는 원인이나 비교하는 수치의 이름입니다.
	legend?: [name: string, tone?: Tone][];
	// 시간축을 사용하지 않는 그래프는 전체 폭을 사용합니다.
	wide?: boolean;
	// 모든 분기에 변동이 없으면 그래프의 높이를 줄입니다.
	flat?: boolean;
}

const path = (points: Point[]) => points.map(([x, y], i) => `${i ? 'L' : 'M'}${+x.toFixed(2)} ${+y.toFixed(2)}`).join('');
/** 값의 범위를 세로 위치로 변환합니다. */
const scale = (low: number, high: number, top: number, bottom: number) => (value: number) => bottom - ((value - low) / (high - low || 1)) * (bottom - top);
/** 오른쪽 끝의 이름이 겹치지 않게 세로 간격을 확보합니다. */
function spread(labels: Label[], gap = 17) {
	const order = [...labels].sort((a, b) => a.y - b.y);
	order.forEach((label, i) => { label.y = Math.max(label.y, i ? order[i - 1].y + gap : gap / 2); });
	for (let i = order.length - 1, limit = 100 - gap / 2; i >= 0; limit = order[i].y - gap, i--) order[i].y = Math.min(order[i].y, limit);
	return labels;
}
/** 1, 2, 5의 배수 가운데 범위 안에 두 개 이상 표시할 수 있는 가장 큰 간격의 눈금입니다. */
function ticks(low: number, high: number) {
	if (low === high) return [low];
	for (let power = Math.floor(Math.log10(high - low)); ; power--) for (const unit of [5, 2, 1]) {
		const step = unit * 10 ** power;
		const list = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, i) => (Math.ceil(low / step) + i) * step);
		if (list.length > 1) return list;
	}
}
/** 첫 분기의 직전 분기 이름입니다. */
function before(period: string) {
	const [year, quarter] = [Number(period.slice(0, 4)), Number(period.slice(5))];
	return quarter > 1 ? `${year}년 ${quarter - 1}분기` : `${year - 1}년 말`;
}

/** at은 보고 있는 분기, from은 비교하는 분기의 순서입니다. 회사를 비교하는 그래프에는 from이 없습니다. */
export function draw(row: QuarterRow, cell: Cell, axis: string[], at: number, from = at): Drawing {
	const d: Drawing = { fills: [], lines: [], bars: [], dots: [], labels: [], rules: [] };
	const { series = [], unit = '', digits = 0, start = 0 } = row;
	const count = axis.length;
	const last = count - 1;
	const on = [...new Set([from, at])];
	const x = (i: number) => ((i + 0.5) / count) * 100;
	const say = (value: number) => show(value, unit, digits);
	const bar = (i: number, from: number, to: number, tone: Tone, dash?: boolean, half = 31) => {
		if (Math.abs(from - to) > 0.01) d.bars.push({ x: x(i) - half / count, w: (half * 2) / count, y: Math.min(from, to), h: Math.abs(from - to), tone, dash });
	};
	/** 막대 위의 숫자가 이웃한 막대와 겹치지 않는 값입니다. */
	const peak = (values: number[]) => values.map((value, i) => Math.max(value, ...[values[i - 1], values[i + 1]].filter((next) => next !== undefined)));
	const line = (values: number[], y: (value: number) => number, tone: Tone) => {
		d.lines.push({ d: path(values.map((value, i) => [x(i), y(value)])), tone });
		for (const i of on) d.dots.push({ x: x(i), y: y(values[i]), tone });
	};
	/** 비교하는 두 분기의 값입니다. 최신 분기의 값은 오른쪽 이름과, 기준값은 기준선과 함께 표시합니다. */
	const mark = (values: number[], y: (value: number) => number, side: (value: number) => 'up' | 'down', tone?: Tone, text = (i: number) => say(values[i])) => {
		for (const i of on) if (i !== last && values[i] !== start) d.labels.push({ x: x(i), y: y(values[i]), side: side(values[i]), text: text(i), tone });
	};
	/** 선 두 개의 값입니다. 분기마다 높은 값은 선의 위에, 낮은 값은 아래에 표시하고, 기울어진 선이 숫자를 지나면 간격을 늘립니다. */
	const points = (pair: number[][], y: (value: number) => number, tones: Tone[], below = y) => pair.forEach((values, s) => {
		const known = (i: number) => typeof values[i] === 'number';
		for (const i of on) if (i !== last && known(i) && values[i] !== start) {
			const up = s ? values[i] > pair[0][i] : values[i] >= pair[1][i];
			const slope = Math.max(0, ...[i - 1, i + 1].filter(known).map((j) => (y(values[i]) - y(values[j])) * (up ? 1 : -1)));
			const room = slope > 5 ? slope * 0.45 : 0;
			d.labels.push({ x: x(i), y: up ? Math.max(6, y(values[i]) - room) : Math.min(94, below(values[i]) + room), side: up ? 'up' : 'down', text: say(values[i]), tone: tones[s] });
		}
	});
	const ends: Label[] = [];
	const end = (name: string, text: string, y: number, tone?: Tone) => ends.push({ x: 100, y, side: 'end', name, text: at === last ? text : '', tone });
	const base = (y: number, text = '0', side: 'base' | 'start' = 'base') => { d.rules.push(y); d.labels.push({ x: 0, y, side, text }); };
	const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);

	if (row.figure === 'area') {
		const y = scale(0, 100, 0, 100);
		let floor = axis.map(() => 0);
		series.forEach(({ name, values }, s) => {
			// 반올림한 비율의 합이 100과 다를 수 있으므로 마지막 항목은 100까지 채웁니다.
			const roof = floor.map((value, i) => (s === series.length - 1 ? 100 : value + values[i]));
			const edge = (from: number[]): Point[] => [[0, y(from[0])], ...from.map((value, i): Point => [x(i), y(value)]), [100, y(from[last])]];
			const fill = s === series.length - 1 ? 'soft' : (['main', 'ink', 'mid'] as const)[s];
			d.fills.push({ d: `${path([...edge(roof), ...edge(floor).reverse()])}Z`, tone: fill });
			if (s) d.lines.push({ d: path(edge(floor)), tone: 'paper' });
			const middle = (i: number) => y((floor[i] + roof[i]) / 2);
			for (const i of on) if (i !== last) d.labels.push({ x: x(i), y: middle(i), side: 'middle', text: say(values[i]), on: fill });
			end(name, say(values[last]), middle(last), s ? undefined : 'main');
			floor = roof;
		});
	} else if (row.figure === 'pair') {
		const sizes = series.slice(0, row.stack ?? 1);
		const gains = series.slice(sizes.length);
		const total = axis.map((_, i) => sum(sizes.map(({ values }) => values[i])));
		const upper = scale(0, Math.max(...total), 8, 40);
		d.rules.push(40);
		total.forEach((_, i) => { let from = 0; sizes.forEach(({ values }, s) => { bar(i, upper(from), upper(from + values[i]), s ? 'main' : 'mid'); from += values[i]; }); });
		// 규모를 나누어 표시하면 금액 대신 전체에서 차지하는 비율을 표시합니다.
		const share = (values: number[], i: number) => `${((values[i] / total[i]) * 100).toFixed(1)}%`;
		if (sizes.length > 1) {
			const part = sizes.at(-1)!.values;
			mark(peak(total), upper, () => 'up', 'main', (i) => share(part, i));
			sizes.forEach(({ name, values }, s) => end(name, share(values, last), upper(s ? total[last] : total[last] / 2), s ? 'main' : undefined));
		} else {
			mark(peak(total), upper, () => 'up', undefined, (i) => say(total[i]));
			end(sizes[0].name, say(total[last]), upper(total[last]) + 6);
		}
		const all = gains.flatMap(({ values }) => values);
		const lower = scale(Math.min(0, ...all), Math.max(0, ...all), 57, 91);
		base(lower(0));
		// 이익이 둘이면 마지막 결과인 순이익을 강조합니다.
		const tones: Tone[] = gains.length > 1 ? ['ink', 'main'] : ['main'];
		gains.forEach(({ name, values }, s) => {
			const tone = tones[s];
			if (gains.length > 1) line(values, lower, tone);
			else { values.forEach((value, i) => bar(i, lower(value), lower(0), tone)); mark(values, lower, (value) => (value > 0 ? 'up' : 'down'), tone); }
			end(name, say(values[last]), lower(values[last]), tone);
		});
		if (gains.length > 1) points(gains.map(({ values }) => values), lower, tones);
	} else if (row.figure === 'gap') {
		// 값이 셋이면 첫 번째는 차이의 원인이며 위쪽에 막대로 표시합니다.
		const cause = series.length > 2 ? series[0] : undefined;
		const [over, under] = series.slice(-2);
		if (cause) {
			const upper = scale(0, Math.max(...cause.values), 8, 34);
			d.rules.push(34);
			cause.values.forEach((value, i) => bar(i, upper(value), 34, 'mid'));
			mark(peak(cause.values), upper, () => 'up', undefined, (i) => say(cause.values[i]));
			end(cause.name, say(cause.values[last]), upper(cause.values[last]) + 6);
		}
		const all = [...over.values, ...under.values, start];
		const y = scale(Math.min(...all), Math.max(...all), cause ? 49 : 12, cause ? 95 : 92);
		const edge = (values: number[]): Point[] => values.map((value, i) => [x(i), y(value)]);
		d.fills.push({ d: `${path([...edge(over.values), ...edge(under.values).reverse()])}Z`, tone: 'soft' });
		// 기준값에서 시작한 두 선이 모두 올라가면 기준값을 기준선 아래에 표시합니다.
		base(y(start), show(start), [over, under].every(({ values }) => values[0] === start && values[1] >= start) ? 'start' : 'base');
		line(over.values, y, 'ink'); line(under.values, y, 'main');
		// 기준선 바로 위의 값은 숫자가 기준선과 겹치지 않게 기준선 아래에 표시합니다.
		const below = (value: number) => { const gap = y(start) - y(value); return gap > 0 && gap < 9 ? y(start) : y(value); };
		points([over.values, under.values], y, ['ink', 'main'], below);
		end(over.name, say(over.values[last]), y(over.values[last]), 'ink');
		end(under.name, say(under.values[last]), y(under.values[last]), 'main');
	} else if (row.figure === 'duel') {
		// 두 회사의 차이가 보이도록 값의 범위만 표시하고 눈금으로 크기를 알려 줍니다. 단가와 현금 비율은 기준값인 100을 항상 표시합니다. 보고서에 값이 없는 분기에는 선이 없습니다.
		const known = series.map(({ values }) => axis.map((_, i) => i).filter((i) => values[i] !== null));
		const all = series.flatMap(({ values }, s) => known[s].map((i) => values[i]));
		const [low, high] = [Math.min(...all, start || Infinity), Math.max(...all, start)];
		const y = scale(low, high, 12, 88);
		for (const value of new Set([...(start ? [start] : []), ...ticks(low, high)])) base(y(value), show(value, unit));
		d.legend = [[row.level!]];
		series.forEach(({ name, values }, s) => {
			const tone = s ? 'ink' : 'main';
			d.lines.push({ d: path(known[s].map((i) => [x(i), y(values[i])])), tone });
			if (known[s].includes(at)) d.dots.push({ x: x(at), y: y(values[at]), tone });
			end(name, say(values[last]), y(values[last]), tone);
		});
		points(series.map(({ values }) => values), y, ['main', 'ink']);
	} else if (row.figure === 'climb') {
		const levels = axis.reduce<number[]>((all, _, i) => [...all, all[i] + sum(series.map(({ values }) => values[i]))], [start]);
		const y = scale(Math.min(...levels), Math.max(...levels), 12, 83);
		const half = 31 / count;
		axis.forEach((_, i) => {
			const level = levels[i + 1];
			let from = levels[i];
			series.forEach(({ values }, s) => { bar(i, y(from), y(from + values[i]), s ? 'ink' : 'main'); from += values[i]; });
			d.lines.push({ d: path([[i ? x(i - 1) + half : 0, y(levels[i])], [x(i) + (level === levels[i] ? half : -half), y(levels[i])]]), tone: 'ink' });
			if (on.includes(i) && i !== last) d.labels.push({ x: x(i), y: y(level), side: 'up', text: say(level), tone: 'ink', lean: levels[i + 2] > level ? 'left' : undefined });
		});
		d.lines.push({ d: path([[x(last) + half, y(levels[count])], [100, y(levels[count])]]), tone: 'ink' });
		d.flat = levels.every((level) => level === start);
		if (!d.flat) d.labels.push({ x: 0, y: y(start), side: 'start', text: say(start), name: before(axis[0]) });
		if (series.length > 1) d.legend = series.map(({ name }, s) => [name, s ? 'ink' : 'main']);
		end(row.level!, say(levels[count]), y(levels[count]), 'ink');
	} else if (row.figure === 'fill') {
		const [need, have, raised] = series;
		const y = scale(0, Math.max(...need.values, ...have.values), raised ? 24 : 8, 100);
		need.values.forEach((value, i) => {
			bar(i, y(value), 100, 'mid'); bar(i, y(have.values[i]), 100, 'main', false, 18);
			if (raised?.values[i]) d.labels.push({ x: x(i), y: 5, side: 'middle', text: show(raised.values[i]) });
		});
		mark(have.values, y, () => 'up', 'main');
		if (raised) d.labels.push({ x: 100, y: 5, side: 'end', name: raised.name, text: '' });
		// 현금이 더 많은 분기의 갚을 금액은 현금 막대와 겹치므로 오른쪽 이름에만 표시합니다.
		mark(peak(need.values).map((value, i) => (have.values[i] > need.values[i] ? start : value)), y, () => 'up', undefined, (i) => say(need.values[i]));
		end(need.name, say(need.values[last]), y(need.values[last]) + 6);
		end(have.name, say(have.values[last]), y(have.values[last]), 'main');
	} else if (row.figure === 'inout') {
		const [into, out] = series;
		const y = scale(Math.min(...out.values, row.plan ?? 0), Math.max(...into.values), 12, 86);
		const size = (value: number) => show(Math.abs(value), '', Math.abs(value) < 1 ? 1 : 0);
		d.rules.push(y(0));
		for (const [{ values }, tone] of [[into, 'mid'], [out, 'main']] as const) values.forEach((value, i) => {
			bar(i, y(value), y(0), tone);
			if (value) d.labels.push({ x: x(i), y: y(value), side: value > 0 ? 'up' : 'down', text: size(value), tone: value > 0 ? undefined : 'main' });
		});
		// 변동이 없는 분기를 선택하면 자료가 빠진 것과 구분할 수 있게 0을 표시합니다.
		for (const i of on) if (!into.values[i] && !out.values[i]) d.labels.push({ x: x(i), y: y(0), side: 'up', text: '0', tone: 'ink' });
		if (at === last) end(row.level!, say(start + sum([...into.values, ...out.values])), y(0) - 12);
		d.flat = ![...into.values, ...out.values].some(Boolean);
		if (row.plan) { bar(count, y(row.plan), y(0), 'main', true); d.labels.push({ x: x(count), y: y(row.plan), side: 'down', text: size(row.plan), name: `${out.name} 예정` }); }
		d.legend = [[into.name, 'mid'], [out.name, 'main']];
	} else if (row.figure === 'grid') {
		const top = Math.max(...series.flatMap(({ values }) => values.map(Math.abs)));
		series.forEach(({ name, values }, s) => {
			const y = ((s + 0.43) / series.length) * 100;
			values.forEach((value, i) => d.dots.push({ x: x(i), y, tone: 'main', size: Math.sqrt(Math.abs(value) / top), kind: value < 0 ? 'loss' : undefined }));
			for (const i of on) if (i !== last) d.labels.push({ x: x(i), y: y + 3 + Math.sqrt(Math.abs(values[i]) / top) * 9, side: 'down', text: say(values[i]) });
			end(name, say(values[last]), y);
		});
	} else if (row.figure === 'lane') {
		row.lanes!.forEach(({ name, done, events }, s) => {
			const y = ((s + 0.6) / row.lanes!.length) * 100;
			const where = (i: number) => (i / count) * 100;
			const kept = events.filter(([, kind]) => kind !== 'plan');
			const plan = events.find(([, kind]) => kind === 'plan');
			d.labels.push({ x: 0, y: ((s + 0.14) / row.lanes!.length) * 100, side: 'title', text: name, name: done });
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
		// 마지막 항목은 합계이므로 0에서 시작합니다.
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
	// 이웃한 두 분기에 모두 숫자가 있으면 서로 반대 방향으로 정렬합니다.
	if (!d.wide && !row.lanes && Math.abs(at - from) === 1 && Math.max(at, from) !== last) {
		for (const label of d.labels) if (['up', 'down'].includes(label.side) || label.on) label.lean = label.x === x(Math.min(from, at)) ? 'left' : label.x === x(Math.max(from, at)) ? 'right' : label.lean;
	}
	d.labels.push(...spread(ends));
	return d;
}
