import { useState } from 'react';
import { X } from 'lucide-react';
import { useStore } from '../store/useStore';

/** Modal for generation + RAG settings, persisted to the backend. */
export default function SettingsDialog() {
  const settings = useStore((s) => s.settings);
  const saveSettings = useStore((s) => s.saveSettings);
  const closeSettings = useStore((s) => s.closeSettings);
  const models = useStore((s) => s.models);

  const [local, setLocal] = useState(settings);

  function set(key, value) {
    setLocal((prev) => ({ ...prev, [key]: value }));
  }
  async function save() {
    await saveSettings(local);
    closeSettings();
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={closeSettings}
    >
      <div
        className="max-h-[85vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-border bg-surface shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sticky top-0 flex items-center justify-between border-b border-border bg-surface px-5 py-4">
          <h2 className="text-base font-semibold">Settings</h2>
          <button
            onClick={closeSettings}
            className="rounded-lg p-1.5 text-neutral-400 hover:bg-elevated hover:text-neutral-100"
          >
            <X size={18} />
          </button>
        </div>

        <div className="space-y-5 p-5">
          <Field label="Default model">
            <select
              value={local.default_model || ''}
              onChange={(e) => set('default_model', e.target.value || null)}
              className="w-full rounded-lg border border-border bg-panel px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-accent"
            >
              <option value="">— none —</option>
              {models
                .filter((m) => !m.is_embedding)
                .map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name}
                  </option>
                ))}
            </select>
          </Field>

          <Field label="System prompt">
            <textarea
              value={local.system_prompt}
              onChange={(e) => set('system_prompt', e.target.value)}
              rows={3}
              placeholder="You are a helpful assistant…"
              className="w-full resize-y rounded-lg border border-border bg-panel px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-accent"
            />
          </Field>

          <Slider label="Temperature" value={local.temperature} min={0} max={2} step={0.05}
            onChange={(v) => set('temperature', v)} />
          <Slider label="Top P" value={local.top_p} min={0} max={1} step={0.05}
            onChange={(v) => set('top_p', v)} />
          <Slider label="Top K" value={local.top_k} min={0} max={100} step={1}
            onChange={(v) => set('top_k', v)} />

          <div className="grid grid-cols-2 gap-4">
            <Field label="Max tokens (-1 = ∞)">
              <NumberInput value={local.num_predict} onChange={(v) => set('num_predict', v)} min={-1} />
            </Field>
            <Field label="Context window">
              <NumberInput value={local.num_ctx} onChange={(v) => set('num_ctx', v)} min={512} />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Toggle label="Streaming" checked={local.stream}
              onChange={(v) => set('stream', v)} />
            <Toggle label="Use RAG" checked={local.use_rag}
              onChange={(v) => set('use_rag', v)} />
          </div>

          <Field label={`Retrieved chunks (RAG top-k): ${local.rag_top_k}`}>
            <input
              type="range" min={1} max={12} step={1} value={local.rag_top_k}
              onChange={(e) => set('rag_top_k', Number(e.target.value))}
              className="w-full accent-accent"
            />
          </Field>
        </div>

        <div className="sticky bottom-0 flex justify-end gap-2 border-t border-border bg-surface px-5 py-4">
          <button
            onClick={closeSettings}
            className="rounded-lg px-4 py-2 text-sm text-neutral-400 hover:text-neutral-100"
          >
            Cancel
          </button>
          <button
            onClick={save}
            className="rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent-hover"
          >
            Save
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }) {
  return (
    <div>
      <label className="mb-1.5 block text-sm font-medium text-neutral-300">{label}</label>
      {children}
    </div>
  );
}

function Slider({ label, value, min, max, step, onChange }) {
  return (
    <Field label={`${label}: ${value}`}>
      <input
        type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-accent"
      />
    </Field>
  );
}

function NumberInput({ value, onChange, min }) {
  return (
    <input
      type="number" value={value} min={min}
      onChange={(e) => onChange(Number(e.target.value))}
      className="w-full rounded-lg border border-border bg-panel px-3 py-2 text-sm outline-none focus:ring-1 focus:ring-accent"
    />
  );
}

function Toggle({ label, checked, onChange }) {
  return (
    <label className="flex cursor-pointer items-center justify-between rounded-lg border border-border bg-panel px-3 py-2">
      <span className="text-sm text-neutral-300">{label}</span>
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={`relative h-5 w-9 rounded-full transition ${checked ? 'bg-accent' : 'bg-neutral-600'}`}
      >
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all ${checked ? 'left-4' : 'left-0.5'}`}
        />
      </button>
    </label>
  );
}
