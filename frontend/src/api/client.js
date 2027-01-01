/**
 * Typed-ish API client for the Ollama Studio backend.
 *
 * All calls are same-origin relative URLs; Vite proxies `/api` to FastAPI in
 * dev, and in production both are served behind the same origin.
 */

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      /* ignore non-JSON error bodies */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  // --- health / models ---
  health: () => request('/api/health'),
  ollamaHealth: () => request('/api/models/health'),
  listModels: () => request('/api/models'),
  modelMetadata: (name) => request(`/api/models/${encodeURIComponent(name)}/metadata`),

  // --- conversations ---
  listConversations: () => request('/api/conversations'),
  createConversation: (body) =>
    request('/api/conversations', { method: 'POST', body: JSON.stringify(body || {}) }),
  getConversation: (id) => request(`/api/conversations/${id}`),
  updateConversation: (id, body) =>
    request(`/api/conversations/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteConversation: (id) =>
    request(`/api/conversations/${id}`, { method: 'DELETE' }),
  editMessage: (convId, msgId, content) =>
    request(`/api/conversations/${convId}/messages/${msgId}`, {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),

  // --- documents ---
  listDocuments: () => request('/api/documents'),
  ocrStatus: () => request('/api/documents/ocr-status'),
  uploadDocuments: (formData) =>
    fetch('/api/documents/upload', { method: 'POST', body: formData }).then(async (r) => {
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        throw new Error(typeof body.detail === 'string' ? body.detail : 'Upload failed');
      }
      return r.json();
    }),
  cancelIndexing: (id) =>
    request(`/api/documents/${id}/cancel`, { method: 'POST' }),
  reindexDocument: (id) =>
    request(`/api/documents/${id}/reindex`, { method: 'POST' }),
  deleteDocument: (id) =>
    request(`/api/documents/${id}`, { method: 'DELETE' }),

  // --- search / settings ---
  search: (q) => request(`/api/search?q=${encodeURIComponent(q)}`),
  getSettings: () => request('/api/settings'),
  updateSettings: (body) =>
    request('/api/settings', { method: 'PUT', body: JSON.stringify(body) }),
};

/**
 * Stream a chat completion over SSE.
 *
 * @param {object} body        ChatRequest payload.
 * @param {object} handlers    { onMeta, onToken, onDone, onError }.
 * @param {AbortSignal} signal Used by the "Stop" button to abort generation.
 */
export async function streamChat(body, handlers, signal) {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });

  if (!res.ok || !res.body) {
    let detail = 'Chat request failed';
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      /* ignore */
    }
    handlers.onError?.(detail);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // SSE frames are separated by a blank line.
      const frames = buffer.split('\n\n');
      buffer = frames.pop() || '';

      for (const frame of frames) {
        const line = frame.split('\n').find((l) => l.startsWith('data:'));
        if (!line) continue;
        const json = line.slice(5).trim();
        if (!json) continue;
        const event = JSON.parse(json);
        switch (event.type) {
          case 'meta':
            handlers.onMeta?.(event);
            break;
          case 'token':
            handlers.onToken?.(event.content);
            break;
          case 'done':
            handlers.onDone?.();
            break;
          case 'error':
            handlers.onError?.(event.detail);
            break;
          default:
            break;
        }
      }
    }
  } catch (err) {
    if (err.name !== 'AbortError') handlers.onError?.(err.message);
  }
}
