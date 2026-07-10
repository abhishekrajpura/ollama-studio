import { useState, useEffect, useRef } from 'react';
import { Search, X, MessageSquare, FileText, Hash, FolderOpen } from 'lucide-react';
import { useStore } from '../store/useStore';
import { api } from '../api/client';

const KIND_META = {
  conversation: { icon: MessageSquare, label: 'Chat' },
  message: { icon: MessageSquare, label: 'Message' },
  document: { icon: FolderOpen, label: 'Document' },
  chunk: { icon: Hash, label: 'Text' },
};

/** Global search overlay (⌘K) across chats, messages, documents, and OCR text. */
export default function SearchModal() {
  const closeSearch = useStore((s) => s.closeSearch);
  const selectConversation = useStore((s) => s.selectConversation);
  const setActiveTab = useStore((s) => s.setActiveTab);

  const [query, setQuery] = useState('');
  const [hits, setHits] = useState([]);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    inputRef.current?.focus();
    const onKey = (e) => e.key === 'Escape' && closeSearch();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [closeSearch]);

  // Debounced search as the user types.
  useEffect(() => {
    if (!query.trim()) {
      setHits([]);
      return;
    }
    setLoading(true);
    const t = setTimeout(async () => {
      try {
        const res = await api.search(query);
        setHits(res.hits);
      } catch {
        setHits([]);
      } finally {
        setLoading(false);
      }
    }, 200);
    return () => clearTimeout(t);
  }, [query]);

  function openHit(hit) {
    if (hit.conversation_id) {
      selectConversation(hit.conversation_id);
    } else if (hit.document_id) {
      setActiveTab('files');
    }
    closeSearch();
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 p-4 pt-24"
      onClick={closeSearch}
    >
      <div
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-border px-4">
          <Search size={18} className="text-neutral-500" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search chats, messages, documents…"
            className="flex-1 bg-transparent py-4 text-sm outline-none placeholder:text-neutral-600"
          />
          <button onClick={closeSearch} className="text-neutral-500 hover:text-neutral-200">
            <X size={18} />
          </button>
        </div>

        <div className="max-h-[50vh] overflow-y-auto p-2">
          {loading && <p className="p-4 text-sm text-neutral-500">Searching…</p>}
          {!loading && query && hits.length === 0 && (
            <p className="p-4 text-sm text-neutral-500">No results for “{query}”.</p>
          )}
          {!query && (
            <p className="p-4 text-sm text-neutral-600">
              Type to search across everything stored locally.
            </p>
          )}
          {hits.map((hit) => {
            const meta = KIND_META[hit.kind] || KIND_META.message;
            return (
              <button
                key={`${hit.kind}-${hit.id}`}
                onClick={() => openHit(hit)}
                className="flex w-full items-start gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-elevated"
              >
                <meta.icon size={16} className="mt-0.5 shrink-0 text-neutral-500" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-neutral-200">
                      {hit.title}
                    </span>
                    <span className="shrink-0 rounded bg-panel px-1.5 py-0.5 text-[10px] uppercase text-neutral-500">
                      {meta.label}
                    </span>
                    {hit.page != null && (
                      <span className="shrink-0 text-[10px] text-neutral-600">
                        p.{hit.page}
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 truncate text-xs text-neutral-500">{hit.snippet}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
