import {
  PanelLeft,
  PanelRight,
  Search,
  Settings,
  MessageSquare,
  FolderOpen,
  Circle,
} from 'lucide-react';
import { useStore } from '../store/useStore';
import { cn } from '../lib/cn';
import ModelSelector from './ModelSelector';

/** Top navigation bar: panel toggles, tabs, model selector, status, search. */
export default function TopBar() {
  const toggleSidebar = useStore((s) => s.toggleSidebar);
  const toggleInfoPanel = useStore((s) => s.toggleInfoPanel);
  const openSettings = useStore((s) => s.openSettings);
  const openSearch = useStore((s) => s.openSearch);
  const ollamaOnline = useStore((s) => s.ollamaOnline);
  const activeTab = useStore((s) => s.activeTab);
  const setActiveTab = useStore((s) => s.setActiveTab);

  return (
    <header className="flex h-14 items-center gap-2 border-b border-border bg-panel px-3">
      <IconButton onClick={toggleSidebar} title="Toggle sidebar">
        <PanelLeft size={18} />
      </IconButton>

      <div className="flex items-center gap-1 rounded-lg bg-surface p-1">
        <Tab active={activeTab === 'chat'} onClick={() => setActiveTab('chat')}>
          <MessageSquare size={15} /> Chat
        </Tab>
        <Tab active={activeTab === 'files'} onClick={() => setActiveTab('files')}>
          <FolderOpen size={15} /> Files
        </Tab>
      </div>

      <div className="mx-2 hidden sm:block">
        <ModelSelector />
      </div>

      <div className="flex-1" />

      <div
        className="hidden items-center gap-1.5 rounded-full bg-surface px-3 py-1 text-xs text-neutral-400 md:flex"
        title={ollamaOnline ? 'Ollama is reachable' : 'Ollama is offline'}
      >
        <Circle
          size={8}
          className={cn(
            'fill-current',
            ollamaOnline ? 'text-accent' : 'text-red-500'
          )}
        />
        {ollamaOnline ? 'Ollama online' : 'Ollama offline'}
      </div>

      <IconButton onClick={openSearch} title="Search (⌘K)">
        <Search size={18} />
      </IconButton>
      <IconButton onClick={openSettings} title="Settings">
        <Settings size={18} />
      </IconButton>
      <IconButton onClick={toggleInfoPanel} title="Toggle info panel">
        <PanelRight size={18} />
      </IconButton>
    </header>
  );
}

function IconButton({ children, ...props }) {
  return (
    <button
      className="rounded-lg p-2 text-neutral-400 transition hover:bg-surface hover:text-neutral-100"
      {...props}
    >
      {children}
    </button>
  );
}

function Tab({ active, children, ...props }) {
  return (
    <button
      className={cn(
        'flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition',
        active
          ? 'bg-elevated text-neutral-100 shadow'
          : 'text-neutral-400 hover:text-neutral-100'
      )}
      {...props}
    >
      {children}
    </button>
  );
}
