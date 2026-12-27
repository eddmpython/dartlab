import { resolve } from '$app/paths';

// 두 앱은 URL을 조립할 때 끝에 슬래시가 없는 배포 경로를 사용한다.
export const base = resolve('/').replace(/\/$/, '');
