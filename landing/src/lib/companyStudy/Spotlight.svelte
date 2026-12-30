<script lang="ts">
	import { FileText } from 'lucide-svelte';
	import ProductArt from './ProductArt.svelte';
	import { number, ownership, type Report, type Study } from './study';

	let { study, report, jump }: { study: Study; report: Report; jump: (id: string) => void } = $props();
	const profile = $derived(study.profile);
	const main = $derived(report.mix[0]);
	const millions = (value: number) => number(value / 100) + '억 원';
	const shares = $derived(report.charts && 'held' in report.charts ? report.charts : null);
	const change = $derived(shares && ownership(shares.held, shares.total));
	const plan = $derived(report.charts && 'before' in report.charts ? report.charts : null);

	const story = $derived.by(() => {
		const refs = (id: string) => report.answers[id][2];
		const ref = (key: string) => report.id + '/' + key;
		if (shares && change) {
			const added = shares.held[1] - shares.held[0];
			const removed = shares.total[0] - shares.total[1];
			return {
				label: '최대주주 지분과 자기주식', ids: ['K1', 'K6'],
				title: added ? '넷마블의 코웨이 지분율은 왜 상승했습니까?' : '보유 주식 수가 동일한데 지분율은 왜 상승했습니까?',
				intro: (added ? '넷마블의 보유 주식은 ' + number(added) + '주 증가했고, ' : '넷마블의 보유 수량은 동일했습니다. ') +
					'코웨이는 자기주식 ' + number(removed) + '주를 소각했습니다.',
				points: [
					['기초', number(change.first, 2) + '%', number(shares.held[0]) + '주'],
					['보유 수량 반영', number(change.interim, 2) + '%', (added ? '+' : '') + number(added) + '주'],
					['소각 반영 · 9월 말', number(change.last, 2) + '%', number(shares.held[1]) + '주']
				],
				note: '기초 발행주식 ' + number(shares.total[0]) + '주에 기말 보유량을 먼저 적용한 후, 발행주식 수를 ' +
					number(shares.total[1]) + '주로 조정했습니다. 가운데 값은 계산상 가정입니다.',
				links: [[refs('K1')[0], '주주에 관한 사항'], [refs('K6')[0], '자기주식 주석']]
			};
		}
		if (plan) return {
			label: '해외 투자 계획과 이행', ids: ['40', '50'],
			title: '삼양식품은 중국 공장 투자 계획을 어떻게 변경했습니까?',
			intro: '중국 자싱 공장의 생산라인을 ' + plan.before + '개에서 ' + plan.after + '개로 변경했습니다. 예상 투자액은 약 ' + number(plan.amount - plan.former) + '억 원 증가했습니다.',
			points: [
				['최초 계획', plan.before + '개', '약 ' + number(plan.former) + '억 원'],
				['정정 계획', plan.after + '개', '약 ' + number(plan.amount) + '억 원'],
				['목표 기한', '2027년 1월', '진행 중']
			],
			note: '2025년 11월 19일 정정한 계획입니다. 생산라인 완공과 매출 기여는 확인되지 않았습니다.',
			links: [[refs('40')[0], '최초 계획'], [refs('40')[1], '정정 계획']]
		};
		if (profile.appliance) {
			const rent = report.mix.find(([key]) => key === '렌탈')!;
			return {
				label: '일시불 매출과 현금 회수', ids: ['28', '31'],
				title: '일시불 매출 ' + number(main[2], 2) + '%, 대금도 한 번에 회수했습니까?',
				intro: '쿠쿠홈시스는 금융리스로 제공한 제품의 매출도 일시불로 분류합니다. 일시불 비중으로 현금 회수 시점을 판단하기 어렵습니다.',
				points: [
					[main[0], millions(main[1]), number(main[2], 2) + '%'],
					[rent[0], millions(rent[1]), number(rent[2], 2) + '%'],
					['영업활동 현금흐름', number(report.stats.cash[0] / 1e8) + '억 원', '1~9월 누적']
				],
				note: '일시불과 렌탈 외에 기타 매출이 있습니다. 영업활동 현금흐름은 회사 전체 기준입니다.',
				links: [[ref('mix'), '주요 제품 및 서비스'], [ref('notes'), '수익 분류 주석'], [ref('cf'), '현금흐름표']]
			};
		}
		const [exports, local] = report.split!;
		const ramen = profile.code === '004370';
		const difference = Math.round(exports[1] / 100) + Math.round(local[1] / 100) - Math.round(main[1] / 100);
		return {
			label: '판매 지역과 매출', ids: ['6', '22'],
			title: ramen ? '라면 수출 비중으로 해외 매출을 판단할 수 있습니까?' : '면스낵 수출 비중은 불닭볶음면만의 실적입니까?',
			intro: report.answers['6'][1],
			points: [...[local, exports].map(([label, value]) => [label, millions(value), number(value * 100 / main[1], 1) + '%']),
				['합계', millions(main[1]), main[0]]],
			note: (ramen ? '농심의 미국과 중국 현지 생산분은 수출만으로 파악하기 어렵습니다.' : '면스낵은 여러 제품의 합계입니다. 불닭볶음면 단일 제품의 수출 비중은 미확인입니다.') +
				(difference ? ' 반올림으로 합계와 ' + Math.abs(difference) + '억 원 차이가 발생합니다.' : ''),
			links: [[ref('sale'), '매출 및 수주상황'], [ref('intro'), '사업의 개요']]
		};
	});
</script>

<section class="spotlight" aria-label={profile.name + ' 기업 한눈에'}>
	<div class="profile">
		<div class="art"><ProductArt appliance={profile.appliance} /></div>
		<a class="business" href={study.sources[report.id + '/intro'][2]} target="_blank" rel="noopener noreferrer">{profile.business}</a>
		<a class="measure" href={study.sources[report.id + '/mix'][2]} target="_blank" rel="noopener noreferrer">
			{main[0]} 비중 <b>{number(main[2], profile.code === '284740' ? 2 : 1)}%</b>
		</a>
		<div class="track"><i style:width={main[2] + '%'}></i></div>
		<div class="amount">
			<a href={study.sources[report.id + '/mix'][2]} target="_blank" rel="noopener noreferrer">{millions(main[1])}</a>
			/ <a href={study.sources[report.id + '/isheet'][2]} target="_blank" rel="noopener noreferrer">전체 {millions(report.total)}</a>
		</div>
		<small>{profile.note}</small>
	</div>
	<div class="story">
		<div class="eyebrow">{story.label}
			<div>{#each story.ids as id}<button onclick={() => jump(id)} aria-label={id + '번 질문으로 이동'}>{id}</button>{/each}</div>
		</div>
		<h2>{story.title}</h2>
		<p>{story.intro}</p>
		<div class="points">
			{#each story.points as [label, value, hint]}
				<div><span>{label}</span><b>{value}</b><span>{hint}</span></div>
			{/each}
		</div>
		{#if change}
			<div class="track split"><i style:width={100 * change.holding / (change.last - change.first) + '%'}></i></div>
			<div class="delta"><span>보유 수량 변화 {change.holding ? '+' : ''}{number(change.holding, 2)}%p</span><span>소각 효과 +{number(change.cancellation, 2)}%p</span></div>
		{/if}
		<p class="note">{story.note}</p>
		<div class="proof">
			{#each story.links as [key, label]}
				{const source = $derived(study.sources[key])}
				<a href={source[2]} title={source[0] + ' · ' + source[1]} target="_blank" rel="noopener noreferrer"><FileText size={14} />{label}</a>
			{/each}
			<button onclick={() => jump(story.ids[0])}>관련 질문으로 이동</button>
		</div>
	</div>
</section>

<style>
	.spotlight { display: grid; grid-template-columns: 29% minmax(0, 1fr); background: var(--dl-mkt-card); border: 1px solid var(--dl-line); border-radius: 18px; overflow: hidden; }
	.profile { background: var(--dl-paper); padding: 24px 28px; border-right: 1px solid var(--dl-line); }
	.art { height: 145px; margin: 0 -24px 12px; background: radial-gradient(var(--dl-line) .8px, transparent 1px) 0 0 / 15px 15px; }
	.business { font-weight: 700; font-size: 1.125rem; line-height: 1.5; display: block; }
	.measure, .eyebrow, .delta { display: flex; align-items: center; justify-content: space-between; font-size: .875rem; font-weight: 650; }
	.measure { margin: 14px 0 6px; }
	.measure b { font-size: 1.55rem; letter-spacing: -.035em; }
	.track { background: var(--dl-accent-soft); height: 7px; border-radius: 4px; overflow: hidden; }
	i { display: block; background: var(--dl-accent); height: 100%; box-shadow: 2px 0 var(--dl-mkt-card); }
	.amount { display: flex; align-items: center; flex-wrap: wrap; gap: 0 7px; margin: 9px 0 4px; color: var(--dl-ink-mute); font-size: .92rem; }
	.amount a:first-child { color: var(--dl-ink); font-weight: 650; }
	small, .note { color: var(--dl-ink-mute); font-size: .875rem; }
	.story { padding: 16px 34px 14px; min-width: 0; }
	.eyebrow { color: var(--dl-ink-mute); }
	.eyebrow button { width: 44px; height: 44px; text-decoration: underline; text-underline-offset: 4px; font-size: 1rem; }
	button, .proof a { cursor: pointer; color: var(--dl-accent); font-weight: 660; }
	button:hover, a:hover { text-decoration: underline; text-underline-offset: 3px; }
	h2 { font-size: clamp(1.4rem,2.08vw,1.875rem); letter-spacing: -.048em; line-height: 1.3; margin-bottom: 8px; font-weight: 760; text-wrap: balance; }
	p { color: var(--dl-ink-mute); line-height: 1.6; }
	.points { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); margin: 21px 0 15px; }
	.points div { display: grid; align-content: start; gap: 3px; padding-inline: 20px 6px; border-left: 1px solid var(--dl-line); color: var(--dl-ink-mute); font-size: .9rem; }
	.points div:first-child { border: 0; padding-left: 0; }
	.points b { color: var(--dl-ink); font-weight: 720; font-size: clamp(1.25rem,2vw,1.9rem); letter-spacing: -.04em; }
	.points div:last-child b { color: var(--dl-accent); }
	.split { height: 10px; background: var(--dl-red-deep); }
	.delta { color: var(--dl-red-deep); margin: 7px 0 13px; }
	.delta span:first-child { color: var(--dl-accent); }
	.proof { border-top: 1px solid var(--dl-line); display: flex; flex-wrap: wrap; align-items: center; gap: 0 16px; margin-top: 12px; padding-top: 5px; font-size: .875rem; }
	.proof a, .proof button { min-height: 44px; display: inline-flex; align-items: center; gap: 5px; }
	.proof button { margin-left: auto; }
	@media (max-width: 1000px) {
		.profile, .story { padding-inline: 18px; }
		.points div { padding-left: 10px; }
		.points b { font-size: 1.2rem; }
	}
	@media (max-width: 760px) {
		.spotlight { grid-template-columns: minmax(0,1fr); border-radius: 15px; }
		.profile { display: grid; grid-template-columns: minmax(0,1fr) 28%; column-gap: 12px; padding: 14px 16px; border: 0; border-bottom: 1px solid var(--dl-line); }
		.art { grid-column: 2; grid-row: 1 / span 4; margin: 0; height: 100px; }
		.business { font-size: 1rem; line-height: 1.42; }
		.measure { margin: 6px 0 4px; font-size: .81rem; }
		.measure b { font-size: 1.25rem; }
		.amount { gap: 0 5px; margin: 8px 0 4px; font-size: .81rem; }
		small { grid-column: 1 / -1; font-size: .8125rem; }
		.story { padding: 4px 16px 7px; }
		.eyebrow { font-size: .81rem; }
		.eyebrow div { margin-right: -10px; }
		h2 { font-size: 1.4rem; }
		p { font-size: .94rem; }
		.points { margin: 12px -6px 10px; }
		.delta { margin: 5px 0 9px; }
		.note { line-height: 1.48; }
		.points div { padding: 0 3px; text-align: center; font-size: .77rem; }
		.points div:first-child { padding: 0 3px; }
		.points b { font-size: clamp(.92rem,4.85vw,1.2rem); line-height: 1.35; }
		.delta, .proof, .note { font-size: .81rem; }
		.proof { justify-content: space-between; gap: 0 10px; margin-top: 9px; padding-top: 0; }
		.proof button { margin-left: 0; }
		.proof :global(svg) { display: none; }
	}
	@media (max-width: 370px) {
		.profile, .story { padding-inline: 11px; }
		.art { height: 94px; }
		.points div, .amount, .proof { font-size: .74rem; }
	}
</style>
