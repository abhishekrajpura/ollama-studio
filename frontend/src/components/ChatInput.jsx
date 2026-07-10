import { useState, useRef, useCallback } from 'react';
import { Send, Square, ImagePlus, X, Database, Eye, AlertTriangle } from 'lucide-react';
import { useStore } from '../store/useStore';
import { cn } from '../lib/cn';

/** Read a File into { data_base64, mime_type } (base64 without the data-URI prefix). */
function fileToImagePayload(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result; // data:<mime>;base64,<data>
      const base64 = String(result).split(',')[1];
      resolve({ data_base64: base64, mime_type: file.type || 'image/png' });
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

/** Bottom composer: text, image attachments, RAG toggle, send/stop. */
export default function ChatInput() {
  const [text, setText] = useState('');
  const [images, setImages] = useState([]); // { data_base64, mime_type }
  const [dragging, setDragging] = useState(false);

  const isStreaming = useStore((s) => s.isStreaming);
  const sendMessage = useStore((s) => s.sendMessage);
  const stopGeneration = useStore((s) => s.stopGeneration);
  const settings = useStore((s) => s.settings);
  const saveSettings = useStore((s) => s.saveSettings);
  const currentModel = useStore((s) => s.currentModel());
  const fileInput = useRef(null);

  const visionSupported = currentModel?.supports_vision;

  const addFiles = useCallback(async (files) => {
    const imgs = [...files].filter((f) => f.type.startsWith('image/'));
    const payloads = await Promise.all(imgs.map(fileToImagePayload));
    setImages((prev) => [...prev, ...payloads]);
  }, []);

  function handlePaste(e) {
    const files = [...e.clipboardData.items]
      .filter((i) => i.type.startsWith('image/'))
      .map((i) => i.getAsFile())
      .filter(Boolean);
    if (files.length) {
      e.preventDefault();
      addFiles(files);
    }
  }

  function handleDrop(e) {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.length) addFiles(e.dataTransfer.files);
  }

  async function submit() {
    const trimmed = text.trim();
    if ((!trimmed && images.length === 0) || isStreaming) return;
    const payloadImages = images;
    setText('');
    setImages([]);
    await sendMessage(trimmed, payloadImages);
  }

  function onKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <div className="border-t border-border bg-panel px-4 py-3">
      <div
        className={cn(
          'mx-auto w-full max-w-3xl rounded-2xl border bg-surface p-2 transition',
          dragging ? 'border-accent ring-2 ring-accent/40' : 'border-border'
        )}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        {/* image previews */}
        {images.length > 0 && (
          <div className="mb-2 flex flex-wrap gap-2 px-1 pt-1">
            {images.map((img, i) => (
              <div key={i} className="relative">
                <img
                  src={`data:${img.mime_type};base64,${img.data_base64}`}
                  alt={`preview ${i + 1}`}
                  className="h-16 w-16 rounded-lg border border-border object-cover"
                />
                <button
                  onClick={() => setImages((prev) => prev.filter((_, j) => j !== i))}
                  className="absolute -right-1.5 -top-1.5 rounded-full bg-neutral-800 p-0.5 text-neutral-300 hover:text-white"
                >
                  <X size={13} />
                </button>
              </div>
            ))}
          </div>
        )}

        {images.length > 0 && !visionSupported && (
          <div className="mb-2 flex items-center gap-1.5 px-2 text-xs text-amber-400">
            <AlertTriangle size={13} />
            {currentModel?.name || 'This model'} has no vision support — images
            will be ignored.
          </div>
        )}

        <div className="flex items-end gap-2">
          <button
            onClick={() => fileInput.current?.click()}
            className="rounded-lg p-2 text-neutral-400 hover:bg-elevated hover:text-neutral-100"
            title="Attach images"
          >
            <ImagePlus size={19} />
          </button>
          <input
            ref={fileInput}
            type="file"
            accept="image/*"
            multiple
            hidden
            onChange={(e) => {
              addFiles(e.target.files);
              e.target.value = '';
            }}
          />

          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            onPaste={handlePaste}
            rows={1}
            placeholder="Message… (Enter to send, Shift+Enter for newline, paste or drop images)"
            className="max-h-48 min-h-[24px] flex-1 resize-none bg-transparent py-2 text-[15px] leading-6 outline-none placeholder:text-neutral-600"
            style={{ height: 'auto' }}
            onInput={(e) => {
              e.target.style.height = 'auto';
              e.target.style.height = `${Math.min(e.target.scrollHeight, 192)}px`;
            }}
          />

          {isStreaming ? (
            <button
              onClick={stopGeneration}
              className="flex items-center gap-1.5 rounded-lg bg-red-500/90 px-3 py-2 text-sm font-medium text-white hover:bg-red-500"
              title="Stop generating"
            >
              <Square size={15} className="fill-current" /> Stop
            </button>
          ) : (
            <button
              onClick={submit}
              disabled={!text.trim() && images.length === 0}
              className="rounded-lg bg-accent p-2.5 text-white transition hover:bg-accent-hover disabled:opacity-40"
              title="Send"
            >
              <Send size={18} />
            </button>
          )}
        </div>

        {/* footer toggles */}
        <div className="flex items-center gap-3 px-2 pt-2 text-xs text-neutral-500">
          <button
            onClick={() => saveSettings({ use_rag: !settings.use_rag })}
            className={cn(
              'flex items-center gap-1.5 rounded-md px-2 py-1 transition',
              settings.use_rag
                ? 'bg-accent/15 text-accent'
                : 'hover:bg-elevated hover:text-neutral-300'
            )}
            title="Toggle document retrieval (RAG)"
          >
            <Database size={13} />
            RAG {settings.use_rag ? 'on' : 'off'}
          </button>
          {visionSupported && (
            <span className="flex items-center gap-1 text-accent">
              <Eye size={13} /> vision ready
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
