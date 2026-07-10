import { useState, useRef, useEffect } from 'react';
import { ChevronDown, RefreshCw, Eye, Check } from 'lucide-react';
import { useStore } from '../store/useStore';
import { cn, formatBytes } from '../lib/cn';

/** Dropdown to pick the active Ollama model, with size + vision badges. */
export default function ModelSelector() {
  const models = useStore((s) => s.models);
  const selectedModel = useStore((s) => s.selectedModel);
  const setSelectedModel = useStore((s) => s.setSelectedModel);
  const refreshModels = useStore((s) => s.refreshModels);
  const [open, setOpen] = useState(false);
  const [spinning, setSpinning] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    const onClick = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  const current = models.find((m) => m.name === selectedModel);
  // Embedding-only models can't chat, so they're not offered as chat models.
  const chatModels = models.filter((m) => !m.is_embedding);

  async function handleRefresh(e) {
    e.stopPropagation();
    setSpinning(true);
    await refreshModels();
    setTimeout(() => setSpinning(false), 400);
  }

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5 text-sm hover:bg-elevated"
      >
        <span className="max-w-[180px] truncate font-medium">
          {selectedModel || 'No model'}
        </span>
        {current?.supports_vision && <Eye size={14} className="text-accent" />}
        <ChevronDown size={15} className="text-neutral-400" />
      </button>

      {open && (
        <div className="absolute z-30 mt-2 max-h-[70vh] w-80 overflow-y-auto rounded-xl border border-border bg-elevated p-1.5 shadow-2xl">
          <div className="flex items-center justify-between px-2 py-1.5">
            <span className="text-xs font-semibold uppercase tracking-wide text-neutral-500">
              {chatModels.length} chat model{chatModels.length === 1 ? '' : 's'}
            </span>
            <button
              onClick={handleRefresh}
              className="flex items-center gap-1 rounded-md px-2 py-1 text-xs text-neutral-400 hover:bg-surface hover:text-neutral-100"
            >
              <RefreshCw size={13} className={cn(spinning && 'animate-spin')} />
              Refresh
            </button>
          </div>

          {chatModels.length === 0 && (
            <p className="px-3 py-4 text-sm text-neutral-500">
              No chat models found. Pull one with{' '}
              <code className="text-accent">ollama pull llama3.2</code>.
              {models.length > 0 && ' (Embedding models can’t chat.)'}
            </p>
          )}

          {chatModels.map((m) => (
            <button
              key={m.name}
              onClick={() => {
                setSelectedModel(m.name);
                setOpen(false);
              }}
              className={cn(
                'flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left hover:bg-surface',
                m.name === selectedModel && 'bg-surface'
              )}
            >
              <Check
                size={16}
                className={cn(
                  'mt-0.5 shrink-0',
                  m.name === selectedModel ? 'text-accent' : 'text-transparent'
                )}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-sm font-medium">{m.name}</span>
                  {m.supports_vision && (
                    <span className="flex items-center gap-0.5 rounded bg-accent/15 px-1 py-0.5 text-[10px] text-accent">
                      <Eye size={10} /> vision
                    </span>
                  )}
                </div>
                <div className="mt-0.5 flex flex-wrap gap-x-2 text-[11px] text-neutral-500">
                  <span>{formatBytes(m.size)}</span>
                  {m.parameter_size && <span>· {m.parameter_size}</span>}
                  {m.context_length && (
                    <span>· ctx {Intl.NumberFormat().format(m.context_length)}</span>
                  )}
                  {m.quantization && <span>· {m.quantization}</span>}
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
