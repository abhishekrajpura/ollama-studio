# Ollama Studio

A polished, desktop-style web app that is a complete interface for your **local
Ollama** installation. Chat with any installed model, attach images for vision
models, and turn your own PDFs / DOCX / notes into a searchable, cited knowledge
base with fully local RAG + OCR.

Everything runs on your machine. **No cloud services. No telemetry.**

---

## Features

- **Chat** — ChatGPT-style UI, streaming responses, stop / regenerate / copy /
  edit, multiple conversations, Markdown + syntax-highlighted code.
- **Model management** — auto-detects installed models; shows size, parameter
  count, context length, quantization, and vision capability; refresh & switch
  live.
- **Images** — drag & drop, paste screenshots, or upload multiple images;
  preview and remove before sending; forwarded to vision models automatically.
- **Documents** — upload PDF, DOCX, TXT, Markdown, CSV, JSON, and images. Text
  is extracted, intelligently chunked, embedded **locally via Ollama**, and
  stored in **ChromaDB**.
- **RAG** — relevant chunks are retrieved and injected into the prompt, with
  **source citations** (document + page).
- **OCR** — scanned PDFs and images are OCR'd with **Tesseract**; the extracted
  text is indexed for retrieval too.
- **Memory & search** — conversations, files, and embeddings persist locally
  (SQLite + ChromaDB); global search (⌘K) spans chats, messages, documents, and
  OCR text.
- **Settings** — temperature, top-p, top-k, max tokens, context window, system
  prompt, and RAG depth — all persisted.
- **Performance** — streamed responses, background indexing with progress bars,
  cancellable indexing, async processing, large-file support.

---

## Architecture

```
ollama-studio/
├── backend/                 FastAPI application
│   └── app/
│       ├── main.py          app factory, routers, CORS, startup
│       ├── config.py        env-driven settings
│       ├── database/        SQLAlchemy engine + ORM models (SQLite metadata)
│       ├── schemas/         Pydantic request/response models
│       ├── services/        Ollama client, RAG, OCR, embeddings, vector store,
│       │                    document processing, background indexer, search
│       └── api/             HTTP routers (chat, models, documents, …)
├── frontend/                React + Vite + Tailwind
│   └── src/
│       ├── api/client.js    fetch wrapper + SSE streaming
│       ├── store/           Zustand global state
│       └── components/      Sidebar, ChatPanel, FileManager, InfoPanel, …
└── scripts/dev.sh           one-command dev launcher
```

Data flow for RAG:

```
upload → extract (OCR fallback) → chunk → embed (Ollama) → ChromaDB
                                                              │
question → embed → similarity search → inject context + cite → Ollama → stream
```

**Tech:** FastAPI · SQLAlchemy · ChromaDB · PyMuPDF · python-docx · pytesseract ·
React 18 · Vite · Tailwind · Zustand · react-markdown.

---

## Prerequisites

1. **[Ollama](https://ollama.com)** installed and running (`ollama serve`).
2. **Python 3.11+** and **Node.js 18+**.
3. At least one chat model and the embedding model:

   ```bash
   ollama pull llama3.2            # any chat model
   ollama pull nomic-embed-text    # required for RAG embeddings
   ollama pull llama3.2-vision     # optional: for image understanding
   ```

4. **System binaries for OCR** (optional but recommended):

   | OS            | Install                                                        |
   | ------------- | ------------------------------------------------------------- |
   | macOS         | `brew install tesseract`                                      |
   | Debian/Ubuntu | `sudo apt-get install tesseract-ocr`                          |
   | Windows       | Install the UB-Mannheim Tesseract build; add to PATH          |

   Without Tesseract, everything works except OCR of scanned PDFs/images.

---

## Installation & running

### Quick start (macOS / Linux)

```bash
cd ollama-studio
./scripts/dev.sh
```

This creates a Python virtualenv, installs both stacks, and starts the backend
(`:8000`) and frontend (`:5173`). Open **http://localhost:5173**.

### Manual setup

**Backend**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # adjust if Ollama isn't on :11434
uvicorn app.main:app --reload --port 8000
```

**Frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` to the
backend, so no extra configuration is needed.

### Production build

```bash
cd frontend && npm run build       # outputs frontend/dist
```

Serve `frontend/dist` behind any static host and run the backend with
`uvicorn app.main:app --port 8000` (optionally add `--host 0.0.0.0`). Point the
static host / reverse proxy so `/api/*` reaches the backend.

---

## Configuration

Backend settings live in `backend/.env` (see `.env.example`):

| Variable          | Default                  | Purpose                              |
| ----------------- | ------------------------ | ------------------------------------ |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama server (use 127.0.0.1)  |
| `EMBEDDING_MODEL` | `nomic-embed-text`       | Model used for RAG embeddings        |
| `DATA_DIR`        | `./data`                 | SQLite db, Chroma store, uploads     |
| `CORS_ORIGINS`    | `http://localhost:5173`  | Allowed frontend origins. The API only answers to `localhost`, `127.0.0.1` and the host names listed here |
| `OCR_LANGUAGES`   | `eng`                    | Tesseract language(s), e.g. `eng+fra`|
| `CHUNK_SIZE`      | `1000`                   | Target characters per chunk          |
| `CHUNK_OVERLAP`   | `150`                    | Overlap between chunks               |

In-app **Settings** (⚙️) control generation parameters, the system prompt, and
RAG depth; they are stored in SQLite and applied to every request.

---

## API overview

| Method / path                                  | Description                       |
| ---------------------------------------------- | --------------------------------- |
| `GET /api/models`                              | List installed models + metadata  |
| `GET /api/models/health`                       | Ollama reachability               |
| `POST /api/chat`                               | Stream a chat completion (SSE)    |
| `GET/POST /api/conversations`                  | List / create conversations       |
| `GET/PATCH/DELETE /api/conversations/{id}`     | Read / rename / delete            |
| `PUT /api/conversations/{id}/messages/{mid}`   | Edit a prompt (truncates after)   |
| `POST /api/documents/upload`                   | Upload + background index files   |
| `POST /api/documents/{id}/cancel`              | Cancel indexing                   |
| `POST /api/documents/{id}/reindex`             | Re-index a document               |
| `DELETE /api/documents/{id}`                   | Delete document + vectors         |
| `GET /api/search?q=`                           | Global search                     |
| `GET/PUT /api/settings`                        | Read / update app settings        |

Interactive docs are available at **http://localhost:8000/docs** while the
backend runs.

---

## Testing

The backend ships with a full pytest suite (unit + integration) that mocks
Ollama, so **no running model or GPU is needed** to run it.

```bash
cd backend
source .venv/bin/activate                       # or your venv of choice
pip install -r requirements.txt -r requirements-dev.txt
pytest                                           # 90 tests
pytest --cov=app --cov-report=term-missing       # with coverage (~93%)
```

What's covered:

| Area                         | Tests                                                        |
| ---------------------------- | ----------------------------------------------------------- |
| Config & path handling       | CORS parsing, derived paths, dir creation                   |
| Document processing          | chunking, TXT/CSV/JSON/MD/DOCX/PDF extraction, type detect   |
| Ollama client                | vision detection, `/show` parsing, embed/chat/list (mocked) |
| Vector store (ChromaDB)      | add/query/scoped-query/delete/count                         |
| RAG                          | context building, citations, top-k, empty cases             |
| Indexer                      | full index, failure handling, cancellation                  |
| Search & settings services   | cross-entity search, persistence, corrupt-row fallback      |
| API (FastAPI TestClient)     | chat SSE stream, regenerate, edit/truncate, upload→index,   |
|                              | citations round-trip, image serialization, 404/503 paths     |

Tests use a disposable temp `DATA_DIR` and a real (temporary) SQLite + Chroma
store, and reset all state between tests — they never touch your real data.

## Troubleshooting

- **"Ollama offline"** — ensure `ollama serve` is running and `OLLAMA_BASE_URL`
  is correct. On macOS, use `127.0.0.1` rather than `localhost`: `localhost` can
  resolve to IPv6 `::1`, where Ollama isn't listening, causing timeouts.
- **RAG returns nothing / embedding errors** — pull the embedding model:
  `ollama pull nomic-embed-text`.
- **OCR unavailable** — install Tesseract as
  above; check the **Files** tab banner.
- **Images ignored** — the selected model isn't vision-capable; switch to a
  model showing the 👁 badge (e.g. `llama3.2-vision`, `llava`).

---

## License

MIT — use it, fork it, extend it. Adding a new model or tool is just a new entry
in the model list or a new service module.
