import type { Figure, QuarterFile, QuarterStudyData } from './quarters';
import questions from './questions.json';

const files = import.meta.glob<QuarterFile>('./quarters/*.json', { eager: true, import: 'default' });
export const quarterCodes = Object.keys(files).map((path) => path.match(/(\w+)\.json$/)![1]);

/** 회사별 답변에 질문의 제목과 그래프 종류를 결합합니다. */
function asked<T extends { id: string }>(item: T) {
	const { title, topic = title, figure } = questions.find(({ id }) => id === item.id)!;
	return { ...item, title, topic, figure: figure as Figure };
}

export function quarterStudy(code: string): QuarterStudyData | undefined {
	const file = files[`./quarters/${code}.json`];
	return file && { ...file, rows: file.rows.map(asked), open: file.open.map(asked) };
}
