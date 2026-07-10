import { Eye, Database, HardDrive, Cpu, FileText, ScanText } from 'lucide-react';
import { useStore } from '../store/useStore';
import { formatBytes } from '../lib/cn';

/** Right-hand context panel: active model details + knowledge-base summary. */
export default function InfoPanel() {
  const model = useStore((s) => s.currentModel());
  const documents = useStore((s) => s.documents);
  const ocrAvailable = useStore((s) => s.ocrAvailable);
  const setActiveTab = useStore((s) => s.setActiveTab);

  const indexed = documents.filter((d) => d.status === 'indexed');
  const totalChunks = indexed.reduce((sum, d) => sum + (d.chunk_count || 0), 0);
  const ocrDocs = indexed.filter((d) => d.used_ocr).length;

  return (
    <aside className="hidden w-72 shrink-0 flex-col overflow-y-auto border-l border-border bg-surface lg:flex">
      <div className="border-b border-border p-4">
        <h2 className="text-sm font-semibold text-neutral-200">Active model</h2>
        {model ? (
          <div className="mt-3 space-y-2 text-sm">
            <p className="font-medium text-neutral-100">{model.name}</p>
            <InfoRow icon={HardDrive} label="Size" value={formatBytes(model.size)} />
            {model.parameter_size && (
              <InfoRow icon={Cpu} label="Params" value={model.parameter_size} />
            )}
            {model.context_length && (
              <InfoRow
                icon={FileText}
                label="Context"
                value={Intl.NumberFormat().format(model.context_length)}
              />
            )}
            {model.quantization && (
              <InfoRow icon={Database} label="Quant" value={model.quantization} />
            )}
            <InfoRow
              icon={Eye}
              label="Vision"
              value={model.supports_vision ? 'Supported' : 'No'}
              highlight={model.supports_vision}
            />
          </div>
        ) : (
          <p className="mt-2 text-sm text-neutral-500">No model selected.</p>
        )}
      </div>

      <div className="border-b border-border p-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-neutral-200">Knowledge base</h2>
          <button
            onClick={() => setActiveTab('files')}
            className="text-xs text-accent hover:underline"
          >
            Manage
          </button>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Stat label="Documents" value={indexed.length} />
          <Stat label="Chunks" value={totalChunks} />
          <Stat label="OCR'd" value={ocrDocs} />
          <Stat label="OCR engine" value={ocrAvailable ? 'Ready' : 'Off'} />
        </div>
      </div>

      <div className="p-4">
        <h2 className="mb-2 text-sm font-semibold text-neutral-200">Recent files</h2>
        {indexed.length === 0 ? (
          <p className="text-xs text-neutral-500">
            No documents indexed yet. Upload files in the Files tab to enable
            retrieval.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {indexed.slice(0, 6).map((d) => (
              <li
                key={d.id}
                className="flex items-center gap-2 rounded-lg bg-elevated px-2.5 py-2 text-xs"
              >
                {d.used_ocr ? (
                  <ScanText size={14} className="shrink-0 text-accent" />
                ) : (
                  <FileText size={14} className="shrink-0 text-neutral-500" />
                )}
                <span className="flex-1 truncate text-neutral-300">{d.filename}</span>
                <span className="text-neutral-600">{d.chunk_count}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}

function InfoRow({ icon: Icon, label, value, highlight }) {
  return (
    <div className="flex items-center gap-2 text-neutral-400">
      <Icon size={14} className={highlight ? 'text-accent' : 'text-neutral-500'} />
      <span className="text-neutral-500">{label}</span>
      <span className={`ml-auto ${highlight ? 'text-accent' : 'text-neutral-200'}`}>
        {value}
      </span>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="rounded-lg bg-elevated p-2.5">
      <p className="text-lg font-semibold text-neutral-100">{value}</p>
      <p className="text-[11px] text-neutral-500">{label}</p>
    </div>
  );
}
