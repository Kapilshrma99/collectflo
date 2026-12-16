import { apiBlob, type RequestOptions } from './api';

/** Downloads need the auth header, so a plain link would not work. */
export async function download(path: string, fallbackName: string, query?: RequestOptions['query']) {
  const { blob, filename } = await apiBlob(path, query);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename ?? fallbackName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
