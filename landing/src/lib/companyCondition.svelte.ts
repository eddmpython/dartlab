import { untrack } from 'svelte';
import { goto } from '$app/navigation';
import { page } from '$app/state';
import { readCondition, type CompanyCondition } from './companyScreens';

export function useCompanyCondition(): { readonly current: CompanyCondition } {
	let current = $state<CompanyCondition>({ period: '', vs: [] });
	$effect(() => {
		current = readCondition(page.url.searchParams);
	});
	return {
		get current() {
			return current;
		}
	};
}

export function replaceParams(change: Record<string, string>): void {
	const url = new URL(untrack(() => page.url));
	const changed = Object.entries(change).filter(([key, value]) => (url.searchParams.get(key) ?? '') !== value);
	if (!changed.length) return;
	for (const [key, value] of changed) {
		if (value) url.searchParams.set(key, value);
		else url.searchParams.delete(key);
	}
	url.search = url.search.replaceAll('%2C', ',');
	void goto(url, { replaceState: true, keepFocus: true, noScroll: true });
}
