import { useEffect } from 'react';
import { useStore } from './store/useStore';
import Sidebar from './components/Sidebar';
import ChatPanel from './components/ChatPanel';
import FileManager from './components/FileManager';
import InfoPanel from './components/InfoPanel';
import TopBar from './components/TopBar';
import SettingsDialog from './components/SettingsDialog';
import SearchModal from './components/SearchModal';

/**
 * Root layout: [ Sidebar | (TopBar + Chat/Files) | InfoPanel ] with modal
 * overlays for settings and global search.
 */
export default function App() {
  const init = useStore((s) => s.init);
  const loadOcrStatus = useStore((s) => s.loadOcrStatus);
  const sidebarOpen = useStore((s) => s.sidebarOpen);
  const infoPanelOpen = useStore((s) => s.infoPanelOpen);
  const activeTab = useStore((s) => s.activeTab);
  const settingsOpen = useStore((s) => s.settingsOpen);
  const searchOpen = useStore((s) => s.searchOpen);
  const openSearch = useStore((s) => s.openSearch);

  useEffect(() => {
    init();
    loadOcrStatus();
  }, [init, loadOcrStatus]);

  // Global Cmd/Ctrl+K opens search.
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openSearch();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [openSearch]);

  return (
    <div className="flex h-full w-full overflow-hidden bg-panel text-neutral-100">
      {sidebarOpen && <Sidebar />}

      <main className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <div className="flex min-h-0 flex-1">
          <div className="flex min-w-0 flex-1 flex-col">
            {activeTab === 'chat' ? <ChatPanel /> : <FileManager />}
          </div>
          {infoPanelOpen && <InfoPanel />}
        </div>
      </main>

      {settingsOpen && <SettingsDialog />}
      {searchOpen && <SearchModal />}
    </div>
  );
}
