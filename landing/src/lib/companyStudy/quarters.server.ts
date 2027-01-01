import type { QuarterStudyData } from './quarters';

const files = import.meta.glob<QuarterStudyData>('./quarters/*.json', { eager: true, import: 'default' });
export const quarterCodes = Object.keys(files).map((path) => path.match(/(\w+)\.json$/)![1]);
export const quarterStudy = (code: string): QuarterStudyData | undefined => files[`./quarters/${code}.json`];
