# Iris — semantic search + GPT-4o practice assistant

Iris has a React chat interface and a Python FastAPI backend. GPT-4o can answer general questions conversationally. For fictional kiosk troubleshooting and engineering concepts, Iris also searches **synthetic records only** in `backend/kb.json` and answers using relevant records and their IDs. The backend creates embeddings, compares them with a question embedding using cosine similarity, and gives the three closest records to GPT-4o. No vector database is required for this small collection of 30 records.

## Run it locally

You need Python, `uv`, Node.js/npm, an OpenAI API key with API credits, and two terminals.

First, create `iris-starter/backend/.env` by copying `backend/.env.example`. Replace the example value with **your own active** key. Keep `.env` out of Git; never put a key in the React frontend. Iris uses the key in this file even if an older `OPENAI_API_KEY` is set in your terminal. Restart the backend after editing the file. Only synthetic questions and records should be used in this practice build.

Open two terminals in VS Code:

**Terminal 1 — Python backend**

```powershell
cd iris-starter/backend
uv sync
uv run uvicorn main:app --reload
```

**Terminal 2 — React frontend**

```powershell
cd iris-starter/frontend
npm install
npm run dev
```

Open the local URL printed by Vite (usually `http://127.0.0.1:5173`).

On the **first question**, Iris embeds the 30 records and stores the vectors in `backend/embeddings-cache.json`. Later questions reuse those vectors. Editing `kb.json` automatically triggers a rebuild on the next question. Each question, including a greeting, currently makes a query embedding call and a GPT-4o call, so API usage costs money.

## Read the code in this order

1. `backend/kb.json`: fictional records with IDs, titles, and text. These are the source of the labels shown in the chat.
2. `backend/rag.py`: `load_records()` reads JSON; `record_vectors()` embeds and caches records; `search()` compares embeddings; `answer_question()` asks GPT-4o for a structured general, record-based, or insufficient answer and checks source IDs.
3. `backend/main.py`: `/api/chat` receives the question, checks for an API key, and returns the answer fields from `answer_question()`.
4. `frontend/src/App.jsx`: `sendQuestion()` sends the question to Python and displays a direct answer. Supported checks or explanation steps appear as points only when useful; a follow-up question is optional. Source IDs remain available through "View practice sources" while you evaluate the practice records.
5. `frontend/src/styles.css`: the visual layout.

The flower logo lives in `frontend/public/iris-logo.png`. `frontend/src/App.jsx` displays it in the sidebar and assistant replies; `frontend/src/overrides.css` contains its image sizing and small visual refinements. Chats do not have individual titles in this version.

The browser tab uses the original `iris-logo.png` in light mode and `iris-favicon.png`, a transparent flower with a white outline, in dark mode. The browser chooses from the visitor's `prefers-color-scheme` setting.

## Limits of this learning version

- Nearest neighbours are *candidates*, not proof that a record answers the question. GPT-4o is told to decline unsupported questions, but this should be evaluated with test questions; it is not a guarantee against hallucinations.
- A general answer comes from GPT-4o's general knowledge and has no practice source. It should not be treated as an approved FaceAI fact or procedure. The current synthetic records cannot answer real company-specific questions.
- The interface keeps source IDs in a collapsed "View practice sources" section after checking they belong to retrieved records. You should still verify that the answer's claims are supported by those records.
- Record-based replies may use a short paragraph, a list of distinct supported checks, or a brief follow-up. Optional AI suggestions are general possibilities, not verified causes or company procedures. Follow-up questions appear only when they can distinguish the next step.
- Up to sixteen recent chat messages are sent for follow-up context. Short questions such as "What if it still happens?" also use a prior user question when searching. Chat history exists only in the current React session; there are no saved chats or user accounts.
- It is a local prototype. Do not add company documents, participant or health data, proprietary details, or internal fault cases without explicit company approval.
