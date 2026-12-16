// Receipt / document preview: authenticated fetch -> Blob URL (never a direct link).

import { api, downloadBlob } from './api.js';
import { h } from './dom.js';
import { openModal, toast } from './overlay.js';

export async function openFilePreview(relPath, title = 'پیش‌نمایش سند') {
  let blob;
  try {
    blob = await api.fileBlob(relPath);
  } catch (err) {
    toast(err.message || 'بارگذاری فایل ممکن نشد', 'bad');
    return;
  }

  const url = URL.createObjectURL(blob);
  const fileName = String(relPath).split('/').pop() || 'file';
  let preview;
  if (blob.type.startsWith('image/')) {
    preview = h('img', { class: 'preview-img', alt: title, src: url });
  } else if (blob.type === 'application/pdf') {
    preview = h('iframe', { class: 'preview-frame', title, src: url });
  } else {
    preview = h('p', { class: 'muted', text: 'پیش‌نمایش این نوع فایل ممکن نیست؛ آن را دانلود کنید.' });
  }

  return openModal({
    title,
    size: 'wide',
    content: [
      preview,
      h('div', { class: 'form-actions' },
        h('button', { class: 'btn', type: 'button', onClick: () => downloadBlob(blob, fileName) }, 'دانلود فایل')),
    ],
    onClose: () => URL.revokeObjectURL(url),
  });
}
