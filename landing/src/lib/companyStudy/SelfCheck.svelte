<script lang="ts">
	import { onMount } from 'svelte';
	import { number, type Report, type Study } from './study';

	let { study, report, id, jump }: { study: Study; report: Report; id: string; jump: (id: string) => void } = $props();
	let fields = $state<Record<string, string>>({});
	let failed = $state(false);
	const key = $derived('dartlab.study.' + report.code + '.' + report.period + '.' + id);
	const next = $derived(study.questions.find((q) => q.id === fields.question));
	const note = $derived(fields.note?.replace(/\s+/g, '') ?? '');
	const sales = $derived((report.stats.sales[0] / report.stats.sales[1] - 1) * 100);
	const cash = $derived(report.stats.cash[0]);
	const probes = $derived([
		['제품', report.products.names.find((word) => note.includes(word)), report.products.names.join(', ') + ' 등의 제품명이 공시에 기재됐습니다.', report.products.section],
		['구매자', note.match(/가정|가구|계약자|고객|소비자|구매자|개인|유통사|마트|특약점|대리점|편의점|기업|이용자|법인|사용자|가족|소매점/)?.[0], report.answers['7'][1].replace(report.payment, ''), 'sale'],
		['지급 방식', note.match(/렌탈|렌털|대여료|구독|월납|일시불|카드|현금|계좌|지로|어음|자동이체|이체|할부|매달|매월|결제|후불|선불|납부|외상/)?.[0], report.payment, 'sale']
	]);

	onMount(() => {
		try {
			const saved = JSON.parse(localStorage.getItem(key) || '{}');
			for (const [name, value] of Object.entries(saved)) {
				if (typeof value === 'string') fields[name] = value;
			}
		} catch { failed = true; }
	});

	function save(name: string, value: string) {
		fields[name] = value;
		try {
			localStorage.setItem(key, JSON.stringify(fields));
			failed = false;
		} catch { failed = true; }
	}
</script>

{#if id === '1'}
	<label>관심 제품
		<select value={fields.product || ''} onchange={(e) => save('product', e.currentTarget.value)}>
			<option value="">미선택</option>
			{#each report.products.names as name}<option>{name}</option>{/each}
		</select>
	</label>
	<label>다음에 확인할 질문
		<select value={fields.question || ''} onchange={(e) => save('question', e.currentTarget.value)}>
			<option value="">미선택</option>
			{#each study.questions.filter((q) => q.area !== '자기 점검') as q}<option value={q.id}>{q.id} · {q.title}</option>{/each}
		</select>
	</label>
	<label>조사 시간
		<select value={fields.time || ''} onchange={(e) => save('time', e.currentTarget.value)}>
			<option value="">미선택</option>
			{#each [5, 15, 30, 60] as minutes}<option value={String(minutes)}>{minutes}분</option>{/each}
		</select>
	</label>
	{#if fields.product}
		<a href={study.sources[report.id + '/' + report.products.section][2]} target="_blank" rel="noopener noreferrer">{fields.product} 공시 원문</a>
	{/if}
	{#if next}
		<button onclick={() => jump(next!.id)}>{next.title}</button>
		<p>{fields.time ? fields.time + '분 동안 ' : ''}확인할 자료　{next.source}</p>
	{/if}
{:else if id === '2'}
	<label>우선 과제
		<select value={fields.task || ''} onchange={(e) => save('task', e.currentTarget.value)}>
			<option value="">미선택</option>
			<option value="collect">대금 회수</option><option value="expand">생산설비 확충</option><option value="client">고객 유지</option>
		</select>
	</label>
	{#if fields.task}
		<div class="decision">
			<p><button onclick={() => jump('55')}>매출 변화</button> 전년 동기보다 {number(Math.abs(sales), 1)}% {sales > 0 ? '증가' : '감소'}했습니다.</p>
			<p><button onclick={() => jump('54')}>생산 여력</button> {report.answers['54'][1]}</p>
			<p><button onclick={() => jump('8')}>고객 의존도</button> {report.answers['8'][1]}</p>
			<p><button onclick={() => jump('31')}>영업활동 현금흐름</button> {number(Math.abs(cash) / 1e8)}억 원 {cash < 0 ? '순유출' : '순유입'}입니다.</p>
			<b>결정 전에 확인할 사항</b>
			<p>{fields.task === 'client' ? report.answers['10'][3] :
				fields.task === 'expand' ? '해당 제품의 주문량과 생산능력을 비교하고 증설에 필요한 자금 조달 조건을 확인합니다.' :
				'매출채권 회수 기한과 다른 운전자본 항목의 변동을 구분해 확인합니다.'}</p>
		</div>
	{/if}
	<label>판단 근거와 결정을 변경할 조건<textarea maxlength="700" rows="2" value={fields.memo || ''} oninput={(e) => save('memo', e.currentTarget.value)}></textarea></label>
{:else}
	<label>고객과 제품, 결제 방식을 한 문장으로 정리합니다.<textarea maxlength="700" rows="2" value={fields.note || ''} oninput={(e) => save('note', e.currentTarget.value)}></textarea></label>
	{#if note}
		{#each probes as [field, word, text, part]}
			<div class="decision"><a href={study.sources[report.id + '/' + part][2]} target="_blank" rel="noopener noreferrer">{field}</a>
				{word ? '“' + word + '”' : '표현 미확인'}<p>{text}</p>
			</div>
		{/each}
		<p>입력한 단어와 공시 내용을 대조합니다. 설명의 정확성은 직접 판단합니다.</p>
	{/if}
{/if}
{#if failed}<p role="alert">브라우저가 이 기기의 저장을 제한합니다.</p>{/if}

<style>
	label { margin: 12px 0; display: grid; gap: 6px; font-size: .9rem; color: var(--dl-ink-mute); }
	select, textarea { min-width: 0; width: 100%; min-height: 44px; padding: 10px; border: 1px solid var(--dl-line-strong); border-radius: 9px; background: var(--dl-mkt-card); color: var(--dl-ink); font-size: 1rem; }
	.decision { padding: 12px 16px; margin: 8px 0; background: var(--dl-mkt-bg); border-radius: 10px; }
	button, a { display: inline-flex; align-items: center; min-height: 44px; cursor: pointer; color: var(--dl-accent); margin-right: 6px; font-weight: 620; text-align: left; }
</style>
