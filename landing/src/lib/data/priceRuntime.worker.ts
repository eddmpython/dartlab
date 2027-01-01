import { loadPriceTrend } from './priceRuntime';

self.onmessage = async () => {
	try {
		postMessage({ type: 'priceTrend', trends: await loadPriceTrend() });
	} catch (err) {
		postMessage({ type: 'priceTrend-error', error: err instanceof Error ? err.message : String(err) });
	}
};
