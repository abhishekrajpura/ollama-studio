import { Sparkles, FileText, ImageIcon, Search } from 'lucide-react';
import { useStore } from '../store/useStore';

/** Friendly first-run / empty-conversation state with quick capability hints. */
export default function EmptyState() {
  const selectedModel = useStore((s) => s.selectedModel);

  const hints = [
    { icon: Sparkles, title: 'Chat with any model', text: 'Switch models anytime from the top bar.' },
    { icon: ImageIcon, title: 'See images', text: 'Drag, paste, or upload images for vision models.' },
    { icon: FileText, title: 'Ask your documents', text: 'Upload PDFs, DOCX, CSVs — answers cite sources.' },
    { icon: Search, title: 'Search everything', text: 'Press ⌘K to search chats and documents.' },
  ];

  return (
    <div className="flex h-full flex-col items-center justify-center px-6 text-center">
      <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/15">
        <Sparkles className="text-accent" size={26} />
      </div>
      <h1 className="text-2xl font-semibold">Ollama Studio</h1>
      <p className="mt-1 text-sm text-neutral-400">
        {selectedModel ? (
          <>
            Ready with <span className="text-neutral-200">{selectedModel}</span>. Ask
            anything, or upload a document.
          </>
        ) : (
          'Pull a model with `ollama pull llama3.2` to get started.'
        )}
      </p>

      <div className="mt-8 grid w-full max-w-2xl grid-cols-1 gap-3 sm:grid-cols-2">
        {hints.map((h) => (
          <div
            key={h.title}
            className="flex items-start gap-3 rounded-xl border border-border bg-surface p-4 text-left"
          >
            <h.icon size={18} className="mt-0.5 shrink-0 text-accent" />
            <div>
              <p className="text-sm font-medium">{h.title}</p>
              <p className="mt-0.5 text-xs text-neutral-500">{h.text}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
