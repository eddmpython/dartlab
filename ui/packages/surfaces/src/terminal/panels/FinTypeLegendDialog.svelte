<script lang="ts">
	import { modal } from '../../modal';
	// 재무 유형 라벨 범례 · "이 유형 칩은 무슨 뜻인가". 좌측 레일 스크리너 TYPE 컬럼(유형 ⓘ)에서 연다.
	// 라벨이 실제 보이는 곳(좌측 레일) 옆에 범례를 두는 게 직관적 · 옛 위치(데이터 출처 모달)에서 분리해 옮김.
	// ★신규 능력 0: 기준은 전부 finType SSOT(FIN_TYPES)에서 라이브 렌더 · 손코딩 문안·이름 목록 금지(드리프트 0).
	//   모달 크롬은 전역 .scrimWrap/.scrModal/.scrHead/.scrClose 재사용(GradeExplainDialog 와 동일 패턴).
	import type { Lang } from '../lib/types';
	import { FIN_TYPES } from '../lib/finType';

	interface Props {
		lang: Lang;
		onClose: () => void;
	}
	let { lang, onClose }: Props = $props();
	const T = (kr: string, en: string) => (lang === 'en' ? en : kr);
</script>

<dialog class="scrimWrap dlModal" aria-label={T('재무 유형 라벨 기준', 'Financial type label criteria')} {@attach modal(() => onClose())}>
	<div class="scrModal ftModal">
		<div class="scrHead">
			<span class="scrTitle">{T('재무 유형 라벨 · 기준', 'FINANCIAL TYPE LABELS · CRITERIA')}</span>
			<button class="scrClose" onclick={onClose} aria-label="close">✕</button>
		</div>
		<div class="ftBody">
			<p class="ftIntro">
				{T(
					'좌측 스크리너 유형 칩은 DART 공시 기반 dartlab scan 지표(손익은 최근 12개월, 잔액은 최신 분기말, 연결 우선. 순현금만 최근 사업연도 재무제표) 위에서 아래 고정 임계값을 기계 판정한 결정론 파생 라벨입니다. 추정·예측·점수화가 아니며 아래 기준식이 전부입니다. 여러 라벨을 동시에 만족하면 아래 표시 순서(위 > 아래)가 우선순위이며, 스크리너는 음(주의)축·양축 각 1개씩 표시합니다. 기준에 필요한 값이 결측이면 그 라벨은 부여하지 않습니다 · 무라벨은 해당 없음(중립)이지 부정 신호가 아닙니다. 금융업 등 일부 업종은 영업이익률·유동성 지표가 구조적으로 산출되지 않아 라벨이 제한적입니다. 본 라벨은 정보 제공 목적이며 투자 권유가 아닙니다.',
					'The type chips in the left screener are deterministic, fixed-threshold labels over dartlab scan metrics from DART filings (income for the latest 12 months, balances at the latest quarter-end, consolidated first; only net cash uses the latest annual statements) · not estimates, predictions, or scores. The criteria below are exhaustive. When several match, the display order below (top > bottom) is the priority, and the screener shows one negative (caution) and one positive label. Missing inputs mean the label is not assigned · no label is "not applicable" (neutral), not a negative signal. Some sectors (e.g. financials) produce operating-margin / liquidity metrics only partially, so labels are limited there. Informational only · not investment advice.'
				)}
			</p>
			<div class="ftRows">
				{#each FIN_TYPES as t (t.name)}
					<div class="ftRow">
						<b class={'ft-' + t.tone}>{t.name}</b>
						<span>{T(t.criteriaKr, t.criteriaEn)}</span>
					</div>
				{/each}
			</div>
		</div>
	</div>
</dialog>

<style>
	.ftModal {
		width: min(640px, 96vw);
	}
	.ftBody {
		padding: 12px 14px 14px;
		max-height: min(70vh, 620px);
		overflow-y: auto;
	}
	.ftIntro {
		margin: 0 0 10px;
		font-size: 10.5px;
		line-height: 1.55;
		color: var(--dl-ink-mute, #8a93a3);
	}
	.ftRows {
		display: flex;
		flex-direction: column;
		gap: 5px;
	}
	.ftRow {
		display: flex;
		gap: 9px;
		font-size: 11px;
		line-height: 1.45;
		align-items: baseline;
	}
	.ftRow b {
		flex: 0 0 52px;
		font-weight: 700;
	}
	.ftRow span {
		color: var(--dl-ink-mute, #8a93a3);
		min-width: 0;
	}
	/* 톤 색 · 터미널 라벨 칩과 동일 팔레트(신규 색 금지) */
	.ftRow .ft-down {
		color: var(--tl-down, #f0616f);
	}
	.ftRow .ft-warn {
		color: var(--tl-warn, #fbbf24);
	}
	.ftRow .ft-up {
		color: var(--tl-up, #34d399);
	}
	.ftRow .ft-good {
		color: var(--tl-blue, #60a5fa);
	}
	.ftRow .ft-neutral {
		color: var(--tl-ink2, #cbd5e1);
	}
</style>
