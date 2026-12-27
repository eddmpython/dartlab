import type { Attachment } from 'svelte/attachments';
import './modal.css';

/** Open on the top layer so the browser owns focus traversal and makes the page inert. */
export function modal(dismiss: (reason: 'cancel' | 'backdrop') => void): Attachment<HTMLDialogElement> {
	return (dialog) => {
		const opener = document.activeElement;
		function cancel(event: Event) {
			// Routes such as the industry map can consume Escape without closing.
			event.preventDefault();
			dismiss('cancel');
		}
		function click(event: MouseEvent) {
			if (event.target === dialog) dismiss('backdrop');
		}
		function keydown(event: KeyboardEvent) {
			// Keep Escape out of the enclosing terminal's fullscreen shortcuts.
			if (event.key === 'Escape') event.stopPropagation();
		}

		dialog.addEventListener('cancel', cancel);
		dialog.addEventListener('click', click);
		dialog.addEventListener('keydown', keydown);
		dialog.showModal();
		return () => {
			dialog.removeEventListener('cancel', cancel);
			dialog.removeEventListener('click', click);
			dialog.removeEventListener('keydown', keydown);
			dialog.close();
			// Svelte may have detached the node before native focus restoration.
			if (document.activeElement === document.body && opener instanceof HTMLElement && opener.isConnected) {
				opener.focus({ preventScroll: true });
			}
		};
	};
}
