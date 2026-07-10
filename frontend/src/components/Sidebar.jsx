import { useState } from 'react';
import { Plus, MessageSquare, Trash2, Pencil, Check, X } from 'lucide-react';
import { useStore } from '../store/useStore';
import { cn } from '../lib/cn';

/** Left sidebar: new chat button + searchable conversation history. */
export default function Sidebar() {
  const conversations = useStore((s) => s.conversations);
  const currentId = useStore((s) => s.currentId);
  const selectConversation = useStore((s) => s.selectConversation);
  const newConversation = useStore((s) => s.newConversation);
  const deleteConversation = useStore((s) => s.deleteConversation);
  const renameConversation = useStore((s) => s.renameConversation);

  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState('');

  function startEdit(conv, e) {
    e.stopPropagation();
    setEditingId(conv.id);
    setDraft(conv.title);
  }
  async function commitEdit(id) {
    if (draft.trim()) await renameConversation(id, draft.trim());
    setEditingId(null);
  }

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-border bg-surface">
      <div className="p-3">
        <button
          onClick={newConversation}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-3 py-2.5 text-sm font-semibold text-white transition hover:bg-accent-hover"
        >
          <Plus size={17} /> New chat
        </button>
      </div>

      <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
        <p className="px-2 py-1.5 text-xs font-semibold uppercase tracking-wide text-neutral-500">
          History
        </p>
        {conversations.length === 0 && (
          <p className="px-2 py-3 text-sm text-neutral-600">No conversations yet.</p>
        )}
        {conversations.map((conv) => (
          <div
            key={conv.id}
            onClick={() => selectConversation(conv.id)}
            className={cn(
              'group flex cursor-pointer items-center gap-2 rounded-lg px-2 py-2 text-sm',
              conv.id === currentId
                ? 'bg-elevated text-neutral-100'
                : 'text-neutral-300 hover:bg-elevated/60'
            )}
          >
            <MessageSquare size={15} className="shrink-0 text-neutral-500" />
            {editingId === conv.id ? (
              <div className="flex flex-1 items-center gap-1" onClick={(e) => e.stopPropagation()}>
                <input
                  autoFocus
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') commitEdit(conv.id);
                    if (e.key === 'Escape') setEditingId(null);
                  }}
                  className="min-w-0 flex-1 rounded bg-panel px-1.5 py-0.5 text-sm outline-none ring-1 ring-accent"
                />
                <button onClick={() => commitEdit(conv.id)} className="text-accent">
                  <Check size={15} />
                </button>
                <button onClick={() => setEditingId(null)} className="text-neutral-500">
                  <X size={15} />
                </button>
              </div>
            ) : (
              <>
                <span className="flex-1 truncate">{conv.title}</span>
                <div className="hidden shrink-0 items-center gap-1 group-hover:flex">
                  <button
                    onClick={(e) => startEdit(conv, e)}
                    className="text-neutral-500 hover:text-neutral-100"
                    title="Rename"
                  >
                    <Pencil size={14} />
                  </button>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      if (confirm('Delete this conversation?')) deleteConversation(conv.id);
                    }}
                    className="text-neutral-500 hover:text-red-400"
                    title="Delete"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </>
            )}
          </div>
        ))}
      </div>

      <div className="border-t border-border p-3 text-xs text-neutral-500">
        Ollama Studio · runs 100% locally
      </div>
    </aside>
  );
}
