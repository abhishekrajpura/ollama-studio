import { useState, useRef } from 'react';
import {
  UploadCloud,
  FileText,
  Trash2,
  XCircle,
  RotateCcw,
  ScanText,
  CheckCircle2,
  Loader2,
  AlertCircle,
} from 'lucide-react';
import { useStore } from '../store/useStore';
import { cn, formatBytes } from '../lib/cn';

const ACCEPT = '.pdf,.docx,.txt,.md,.markdown,.csv,.json,.png,.jpg,.jpeg,.webp,.bmp,.tiff';

/** Files tab: upload zone + document library with live indexing status. */
export default function FileManager() {
  const documents = useStore((s) => s.documents);
  const uploadFiles = useStore((s) => s.uploadFiles);
  const deleteDocument = useStore((s) => s.deleteDocument);
  const cancelIndexing = useStore((s) => s.cancelIndexing);
  const reindexDocument = useStore((s) => s.reindexDocument);
  const ocrAvailable = useStore((s) => s.ocrAvailable);

  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const fileInput = useRef(null);

  async function handleFiles(files) {
    if (!files?.length) return;
    setUploading(true);
    setUploadError('');
    try {
      await uploadFiles(files);
    } catch (err) {
      setUploadError(err.message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-panel">
      <div className="mx-auto w-full max-w-3xl px-6 py-8">
        <h1 className="text-xl font-semibold">Documents</h1>
        <p className="mt-1 text-sm text-neutral-500">
          Upload PDF, DOCX, TXT, Markdown, CSV, JSON, or images. Text is extracted,
          chunked, embedded, and indexed for retrieval.
          {!ocrAvailable && (
            <span className="text-amber-400">
              {' '}
              OCR is unavailable — scanned PDFs/images won&apos;t be readable until
              Tesseract is installed.
            </span>
          )}
        </p>

        {uploadError && (
          <p role="alert" className="mt-4 text-sm text-red-400">
            Upload failed: {uploadError}
          </p>
        )}

        {/* upload zone */}
        <div
          onClick={() => fileInput.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            handleFiles(e.dataTransfer.files);
          }}
          className={cn(
            'mt-5 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition',
            dragging
              ? 'border-accent bg-accent/5'
              : 'border-border bg-surface hover:border-neutral-600'
          )}
        >
          {uploading ? (
            <Loader2 className="animate-spin text-accent" size={28} />
          ) : (
            <UploadCloud className="text-neutral-500" size={28} />
          )}
          <p className="mt-3 text-sm font-medium text-neutral-200">
            Drag &amp; drop files here, or click to browse
          </p>
          <p className="mt-1 text-xs text-neutral-500">Up to 200 MB per file</p>
          <input
            ref={fileInput}
            type="file"
            accept={ACCEPT}
            multiple
            hidden
            onChange={(e) => {
              handleFiles(e.target.files);
              e.target.value = '';
            }}
          />
        </div>

        {/* document list */}
        <div className="mt-6 space-y-2">
          {documents.length === 0 && (
            <p className="py-6 text-center text-sm text-neutral-600">
              No documents uploaded yet.
            </p>
          )}
          {documents.map((doc) => (
            <DocumentRow
              key={doc.id}
              doc={doc}
              onDelete={() => deleteDocument(doc.id)}
              onCancel={() => cancelIndexing(doc.id)}
              onReindex={() => reindexDocument(doc.id)}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function DocumentRow({ doc, onDelete, onCancel, onReindex }) {
  const busy = ['pending', 'processing'].includes(doc.status);
  return (
    <div className="rounded-xl border border-border bg-surface p-3">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-elevated">
          {doc.used_ocr ? (
            <ScanText size={18} className="text-accent" />
          ) : (
            <FileText size={18} className="text-neutral-400" />
          )}
        </div>

        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-neutral-100">
            {doc.filename}
          </p>
          <p className="mt-0.5 text-xs text-neutral-500">
            {doc.file_type.toUpperCase()} · {formatBytes(doc.size_bytes)}
            {doc.status === 'indexed' && ` · ${doc.chunk_count} chunks`}
            {doc.used_ocr && ' · OCR'}
          </p>
        </div>

        <StatusBadge status={doc.status} />

        <div className="flex items-center gap-1">
          {busy && (
            <IconBtn onClick={onCancel} title="Cancel indexing">
              <XCircle size={16} />
            </IconBtn>
          )}
          {['failed', 'cancelled'].includes(doc.status) && (
            <IconBtn onClick={onReindex} title="Re-index">
              <RotateCcw size={16} />
            </IconBtn>
          )}
          <IconBtn onClick={onDelete} title="Delete" danger>
            <Trash2 size={16} />
          </IconBtn>
        </div>
      </div>

      {busy && (
        <div className="mt-2.5">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-elevated">
            <div
              className="h-full rounded-full bg-accent transition-all"
              style={{ width: `${doc.progress}%` }}
            />
          </div>
          <p className="mt-1 text-[11px] text-neutral-500">
            {doc.status === 'pending' ? 'Queued…' : `Indexing… ${Math.round(doc.progress)}%`}
          </p>
        </div>
      )}

      {doc.error && (
        <p className="mt-2 flex items-start gap-1.5 text-xs text-red-400">
          <AlertCircle size={13} className="mt-0.5 shrink-0" />
          {doc.error}
        </p>
      )}
    </div>
  );
}

function StatusBadge({ status }) {
  const map = {
    indexed: { icon: CheckCircle2, cls: 'text-accent', label: 'Indexed' },
    processing: { icon: Loader2, cls: 'text-blue-400 animate-spin', label: 'Indexing' },
    pending: { icon: Loader2, cls: 'text-neutral-400', label: 'Queued' },
    failed: { icon: AlertCircle, cls: 'text-red-400', label: 'Failed' },
    cancelled: { icon: XCircle, cls: 'text-neutral-500', label: 'Cancelled' },
  };
  const s = map[status] || map.pending;
  return (
    <span className={cn('flex items-center gap-1 text-xs', s.cls)}>
      <s.icon size={14} /> {s.label}
    </span>
  );
}

function IconBtn({ children, danger, ...props }) {
  return (
    <button
      className={cn(
        'rounded-lg p-1.5 text-neutral-400 hover:bg-elevated',
        danger ? 'hover:text-red-400' : 'hover:text-neutral-100'
      )}
      {...props}
    >
      {children}
    </button>
  );
}
