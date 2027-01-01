/**
 * Global application store (Zustand).
 *
 * Centralises models, conversations, messages, streaming lifecycle, documents,
 * and settings so components stay thin. All backend access goes through
 * `src/api/client.js`.
 */

import { create } from 'zustand';
import { api, streamChat } from '../api/client';

const DEFAULT_SETTINGS = {
  temperature: 0.7,
  top_p: 0.9,
  top_k: 40,
  num_predict: -1,
  num_ctx: 4096,
  system_prompt: '',
  stream: true,
  default_model: null,
  use_rag: true,
  rag_top_k: 4,
};

let abortController = null;

export const useStore = create((set, get) => ({
  // ---------------- connection ----------------
  ollamaOnline: true,

  // ---------------- models ----------------
  models: [],
  selectedModel: null,

  // ---------------- conversations ----------------
  conversations: [],
  currentId: null,
  messages: [],

  // ---------------- streaming ----------------
  isStreaming: false,
  streamingId: null,

  // ---------------- documents ----------------
  documents: [],
  ocrAvailable: false,

  // ---------------- settings & ui ----------------
  settings: DEFAULT_SETTINGS,
  sidebarOpen: true,
  infoPanelOpen: true,
  settingsOpen: false,
  searchOpen: false,
  activeTab: 'chat', // 'chat' | 'files'

  // ============================================================= bootstrap
  async init() {
    await Promise.all([
      get().refreshModels(),
      get().loadSettings(),
      get().refreshConversations(),
      get().refreshDocuments(),
    ]);
    // Poll indexing progress every 2s while any doc is processing.
    setInterval(() => {
      const busy = get().documents.some((d) =>
        ['pending', 'processing'].includes(d.status)
      );
      if (busy) get().refreshDocuments();
    }, 2000);
  },

  // ============================================================= models
  async refreshModels() {
    try {
      const { models } = await api.listModels();
      set({ models, ollamaOnline: true });
      const { selectedModel, settings } = get();
      // Embedding-only models (e.g. nomic-embed-text) can't chat — never
      // auto-select one, and correct the selection if one is somehow active.
      const chatModels = models.filter((m) => !m.is_embedding);
      const current = models.find((m) => m.name === selectedModel);
      const needsPick = !selectedModel || !current || current.is_embedding;
      if (needsPick && chatModels.length) {
        const preferred =
          chatModels.find((m) => m.name === settings.default_model) || chatModels[0];
        set({ selectedModel: preferred.name });
      }
    } catch {
      set({ ollamaOnline: false });
    }
  },
  setSelectedModel(name) {
    set({ selectedModel: name });
  },
  currentModel() {
    return get().models.find((m) => m.name === get().selectedModel) || null;
  },

  // ============================================================= settings
  async loadSettings() {
    try {
      const settings = await api.getSettings();
      set({ settings: { ...DEFAULT_SETTINGS, ...settings } });
    } catch {
      /* keep defaults */
    }
  },
  async saveSettings(patch) {
    const next = { ...get().settings, ...patch };
    set({ settings: next });
    try {
      await api.updateSettings(next);
    } catch {
      /* non-fatal */
    }
  },

  // ============================================================= conversations
  async refreshConversations() {
    try {
      const conversations = await api.listConversations();
      set({ conversations });
    } catch {
      /* ignore */
    }
  },
  async selectConversation(id) {
    set({ currentId: id, activeTab: 'chat' });
    try {
      const conv = await api.getConversation(id);
      set({ messages: conv.messages, selectedModel: conv.model || get().selectedModel });
    } catch {
      set({ messages: [] });
    }
  },
  newConversation() {
    set({ currentId: null, messages: [], activeTab: 'chat' });
  },
  async deleteConversation(id) {
    await api.deleteConversation(id);
    if (get().currentId === id) get().newConversation();
    get().refreshConversations();
  },
  async renameConversation(id, title) {
    await api.updateConversation(id, { title });
    get().refreshConversations();
  },

  // ============================================================= chat
  /**
   * Send a user message (with optional images) and stream the reply.
   * @param {string} content
   * @param {Array<{data_base64:string, mime_type:string}>} images
   */
  async sendMessage(content, images = []) {
    const { selectedModel, settings, currentId } = get();
    if (!selectedModel || get().isStreaming) return;

    // Optimistically render the user's message + an empty assistant bubble.
    const tempUser = {
      id: `tmp-user-${Date.now()}`,
      role: 'user',
      content,
      images: images.map((i) => `data:${i.mime_type};base64,${i.data_base64}`),
      citations: [],
    };
    const tempAssistant = {
      id: `tmp-asst-${Date.now()}`,
      role: 'assistant',
      content: '',
      model: selectedModel,
      citations: [],
      images: [],
    };
    set({
      messages: [...get().messages, tempUser, tempAssistant],
      isStreaming: true,
      streamingId: tempAssistant.id,
    });

    await get()._runStream({
      conversation_id: currentId,
      model: selectedModel,
      content,
      images,
      options: settings,
      use_rag: settings.use_rag,
      rag_top_k: settings.rag_top_k,
    });
  },

  /** Regenerate the last assistant reply. */
  async regenerate() {
    const { messages, selectedModel, settings, currentId, isStreaming } = get();
    if (isStreaming || !currentId) return;
    const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant');
    if (!lastAssistant) return;

    // Reset that bubble to empty and stream into it again.
    set({
      messages: messages.map((m) =>
        m.id === lastAssistant.id ? { ...m, content: '', citations: [] } : m
      ),
      isStreaming: true,
      streamingId: lastAssistant.id,
    });

    await get()._runStream({
      conversation_id: currentId,
      model: selectedModel,
      options: settings,
      use_rag: settings.use_rag,
      rag_top_k: settings.rag_top_k,
      regenerate_message_id: lastAssistant.id,
    });
  },

  /** Edit a previous user prompt, then re-run from that point. */
  async editMessage(messageId, newContent) {
    const { currentId, isStreaming } = get();
    if (isStreaming || !currentId || !get().selectedModel) return;
    await api.editMessage(currentId, messageId, newContent);
    // Reload the shortened history, then answer the edited prompt in place, so
    // it is stored once and keeps its images.
    const conv = await api.getConversation(currentId);
    const { selectedModel, settings } = get();
    const tempAssistant = {
      id: `tmp-asst-${Date.now()}`,
      role: 'assistant',
      content: '',
      model: selectedModel,
      citations: [],
      images: [],
    };
    set({
      messages: [...conv.messages, tempAssistant],
      isStreaming: true,
      streamingId: tempAssistant.id,
    });
    await get()._runStream({
      conversation_id: currentId,
      model: selectedModel,
      options: settings,
      use_rag: settings.use_rag,
      rag_top_k: settings.rag_top_k,
      regenerate_message_id: messageId,
    });
  },

  /** Shared streaming runner used by send / regenerate. */
  async _runStream(body) {
    abortController = new AbortController();
    const streamingId = get().streamingId;

    await streamChat(
      body,
      {
        onMeta: (event) => {
          // Swap the temp ids for the real ones and attach citations.
          const { messages, streamingId, currentId } = get();
          const at = messages.findIndex((m) => m.id === streamingId);
          set({
            messages: messages.map((m, i) => {
              if (i === at) {
                return { ...m, id: event.message_id, citations: event.citations || [] };
              }
              if (i === at - 1 && event.user_message_id) {
                return { ...m, id: event.user_message_id };
              }
              return m;
            }),
            streamingId: event.message_id,
            // at === -1: the user has moved to another chat, so leave them there.
            currentId: at === -1 ? currentId : event.conversation_id,
          });
        },
        onToken: (token) => {
          set({
            messages: get().messages.map((m) =>
              m.id === get().streamingId
                ? { ...m, content: m.content + token }
                : m
            ),
          });
        },
        onDone: () => get()._finishStream(),
        onError: (detail) => {
          set({
            messages: get().messages.map((m) =>
              m.id === get().streamingId
                ? { ...m, content: m.content || `⚠️ ${detail}` }
                : m
            ),
          });
          get()._finishStream();
        },
      },
      abortController.signal
    );

    // If the stream ended without onDone/onError (e.g. abort), finish anyway.
    if (get().isStreaming && get().streamingId === streamingId) {
      get()._finishStream();
    }
  },

  _finishStream() {
    set({ isStreaming: false, streamingId: null });
    abortController = null;
    // Sync sidebar (title/order).
    get().refreshConversations();
    // Stopped before the server sent the new chat's id: adopt the newest one.
    // An empty screen means "New chat" was clicked, so there is nothing to adopt.
    const needsId = () => !get().currentId && get().messages.length > 0;
    if (needsId()) {
      api.listConversations().then((convs) => {
        if (convs.length && needsId()) set({ currentId: convs[0].id });
      });
    }
  },

  /** Stop button — abort the in-flight generation (partial text is saved). */
  stopGeneration() {
    if (abortController) abortController.abort();
    get()._finishStream();
  },

  // ============================================================= documents
  async refreshDocuments() {
    try {
      const documents = await api.listDocuments();
      set({ documents });
    } catch {
      /* ignore */
    }
  },
  async loadOcrStatus() {
    try {
      const { available } = await api.ocrStatus();
      set({ ocrAvailable: available });
    } catch {
      set({ ocrAvailable: false });
    }
  },
  async uploadFiles(fileList) {
    const form = new FormData();
    for (const file of fileList) form.append('files', file);
    await api.uploadDocuments(form);
    await get().refreshDocuments();
  },
  async deleteDocument(id) {
    await api.deleteDocument(id);
    get().refreshDocuments();
  },
  async cancelIndexing(id) {
    await api.cancelIndexing(id);
    get().refreshDocuments();
  },
  async reindexDocument(id) {
    await api.reindexDocument(id);
    get().refreshDocuments();
  },

  // ============================================================= ui toggles
  toggleSidebar: () => set({ sidebarOpen: !get().sidebarOpen }),
  toggleInfoPanel: () => set({ infoPanelOpen: !get().infoPanelOpen }),
  openSettings: () => set({ settingsOpen: true }),
  closeSettings: () => set({ settingsOpen: false }),
  openSearch: () => set({ searchOpen: true }),
  closeSearch: () => set({ searchOpen: false }),
  setActiveTab: (tab) => set({ activeTab: tab }),
}));
