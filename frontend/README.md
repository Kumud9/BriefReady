# BriefReady Frontend

Editorial Paper frontend for **BriefReady**, built with React, Vite, Tailwind CSS, and Lucide React. It opens directly into the main workspace with no authentication layer.

## Setup

```bash
cd frontend
npm install
npm run dev
```

Build for production:

```bash
npm run build
npm run preview
```

## Sample Data & Backend Integration

All sample data lives in a single file:

- `src/data/mockBrief.js` — exports `EXAMPLE_REQUEST`, `MAX_REQUEST_LENGTH`, `REQUEST_TIMEOUT_MS`, and `MOCK_BRIEF` matching the backend JSON shape:
  - `items`: `{ id, category, label, value, summary, status: 'confirmed' | 'unclear' | 'missing', evidence: string | null, ambiguityFlag?: string, source?: 'ai' | 'user', userConfirmed?: boolean }[]`
  - `questions`: `{ id, priority: 'P1' | 'P2' | 'P3', topic, question, rationale }[]`
  - `checklist`: `{ id, kind: 'deliverable' | 'acceptance', text, category, statusLabel?: string, done }[]`

Components receive `{ items, questions, checklist }` strictly as props. The core trust rule (**No Evidence, No Confirmation.**) is enforced in `src/utils/highlightEvidence.js`: any AI-extracted item marked `confirmed` without a verbatim matching quote in the original message is automatically downgraded to `unclear` until verified.

To wire up the FastAPI `POST /api/analyze` endpoint:

1. Run the backend (the Vite dev proxy forwards `/api/*` to `http://localhost:8000`).
2. Create a `.env.local` file in `frontend/`:
   ```env
   VITE_USE_MOCK_API=false
   # Optional if not using the Vite proxy:
   # VITE_API_BASE_URL=http://localhost:8000
   ```
3. The API client in `src/services/briefApi.js` enforces a 30-second timeout (`REQUEST_TIMEOUT_MS`) and displays `response.error.message` inline for `422`, `502`, and `504` responses.
