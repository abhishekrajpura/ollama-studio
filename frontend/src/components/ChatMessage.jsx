import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeHighlight from 'rehype-highlight';
import { Copy, Check, RefreshCw, Pencil, User, Bot, FileText } from 'lucide-react';
import { useStore } from '../store/useStore';
import { cn } from '../lib/cn';

/** A single chat bubble (user or assistant) with actions and citations. */
export default function ChatMessage({ message, isLast }) {
  const isUser = message.role === 'user';
  const isStreaming = useStore((s) => s.isStreaming);
  const streamingId = useStore((s) => s.streamingId);
  const regenerate = useStore((s) => s.regenerate);
  const editMessage = useStore((s) => s.editMessage);

  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);

  const streamingThis = isStreaming && streamingId === message.id;

  async function copy() {
    await navigator.clipboard.writeText(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  async function submitEdit() {
    setEditing(false);
    if (draft.trim() && draft !== message.content) {
      await editMessage(message.id, draft.trim());
    }
  }

  return (
    <div className="group animate-fade-in py-5">
      <div className="flex gap-4">
        {/* avatar */}
        <div
          className={cn(
            'flex h-8 w-8 shrink-0 items-center justify-center rounded-lg',
            isUser ? 'bg-elevated' : 'bg-accent/20 text-accent'
          )}
        >
          {isUser ? <User size={17} /> : <Bot size={17} />}
        </div>

        <div className="min-w-0 flex-1">
          <div className="mb-1 flex items-center gap-2 text-xs text-neutral-500">
            <span className="font-semibold text-neutral-300">
              {isUser ? 'You' : message.model || 'Assistant'}
            </span>
          </div>

          {/* attached images */}
          {message.images?.length > 0 && (
            <div className="mb-2 flex flex-wrap gap-2">
              {message.images.map((src, i) => (
                <img
                  key={i}
                  src={src}
                  alt={`attachment ${i + 1}`}
                  className="max-h-48 rounded-lg border border-border object-cover"
                />
              ))}
            </div>
          )}

          {/* body */}
          {editing ? (
            <div className="space-y-2">
              <textarea
                autoFocus
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={Math.min(10, draft.split('\n').length + 1)}
                className="w-full resize-y rounded-lg border border-border bg-surface p-3 text-sm outline-none focus:ring-1 focus:ring-accent"
              />
              <div className="flex gap-2">
                <button
                  onClick={submitEdit}
                  className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-hover"
                >
                  Save &amp; submit
                </button>
                <button
                  onClick={() => setEditing(false)}
                  className="rounded-md px-3 py-1.5 text-sm text-neutral-400 hover:text-neutral-100"
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : isUser ? (
            <p className="whitespace-pre-wrap text-[15px] leading-7 text-neutral-100">
              {message.content}
            </p>
          ) : (
            <div className="prose-chat">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeHighlight]}
              >
                {message.content || (streamingThis ? '' : '')}
              </ReactMarkdown>
              {streamingThis && (
                <span className="ml-0.5 inline-block h-4 w-2 animate-blink bg-accent align-middle" />
              )}
            </div>
          )}

          {/* citations */}
          {!isUser && message.citations?.length > 0 && (
            <Citations citations={message.citations} />
          )}

          {/* actions */}
          {!editing && !streamingThis && (
            <div className="mt-2 flex items-center gap-1 opacity-0 transition group-hover:opacity-100">
              {!isUser && (
                <ActionBtn onClick={copy} title="Copy">
                  {copied ? <Check size={14} /> : <Copy size={14} />}
                </ActionBtn>
              )}
              {!isUser && isLast && (
                <ActionBtn onClick={regenerate} title="Regenerate" disabled={isStreaming}>
                  <RefreshCw size={14} />
                </ActionBtn>
              )}
              {isUser && (
                <ActionBtn
                  onClick={() => {
                    setDraft(message.content);
                    setEditing(true);
                  }}
                  title="Edit"
                >
                  <Pencil size={14} />
                </ActionBtn>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ActionBtn({ children, ...props }) {
  return (
    <button
      className="flex items-center gap-1 rounded-md px-2 py-1 text-xs text-neutral-400 hover:bg-surface hover:text-neutral-100 disabled:opacity-40"
      {...props}
    >
      {children}
    </button>
  );
}

/** Collapsible source citations from RAG retrieval. */
function Citations({ citations }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-3 rounded-lg border border-border bg-surface/60">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-2 px-3 py-2 text-xs font-medium text-neutral-400 hover:text-neutral-100"
      >
        <FileText size={13} />
        {citations.length} source{citations.length === 1 ? '' : 's'}
        <span className="ml-auto text-neutral-600">{open ? 'Hide' : 'Show'}</span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-border p-3">
          {citations.map((c, i) => (
            <div key={i} className="text-xs">
              <div className="mb-0.5 flex items-center gap-1.5 font-medium text-neutral-300">
                <span className="rounded bg-accent/15 px-1.5 py-0.5 text-accent">
                  [{i + 1}]
                </span>
                {c.document}
                {c.page != null && (
                  <span className="text-neutral-500">· page {c.page}</span>
                )}
              </div>
              <p className="text-neutral-500">{c.snippet}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
