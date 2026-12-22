# Inkwell

Inkwell is a personalized newspaper application with a React/Vite frontend and FastAPI backend. It collects RSS articles (and optional NewsAPI articles), extracts publisher text where accessible, ranks collected articles against saved preferences, translates editions through Google Cloud Translation, and returns a downloadable PDF.

The editorial React design is retained. The app does not contain bundled article fixtures: when the API is offline or feeds return no items, the UI shows an error or empty state instead of invented news.

## Windows Setup

Requirements: Python 3.13, Node.js 20.19+ or 22.12+, and a supported browser.

1. Copy `backend/.env.example` to `backend/.env`. Copy `.env.example` to `.env` for frontend proxy overrides if needed.
2. Create and install the backend environment from the project root:

```powershell
py -3.13 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

3. Start FastAPI in one terminal:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

4. Start the frontend in a second terminal at the project root:

```powershell
npm.cmd install
npm.cmd run dev
```

Open the Vite URL (normally `http://127.0.0.1:5173`). The Vite proxy forwards `/api` requests to `INKWELL_BACKEND_URL`, defaulting to the local FastAPI development server. Set `VITE_API_BASE_URL` when deploying the frontend separately.

## Translation And PDF Configuration

- English editions work without a translation key. Hindi and Kannada editions require a Google Cloud Translation API key with the Translation API enabled. Set `GOOGLE_TRANSLATE_API_KEY` in `backend/.env`; it is read only by the backend. Missing credentials and provider failures return errors instead of showing untranslated English under a translated label.
- Translations are cached by article ID, field, target language and SHA-256 content version. Changing an article field creates a new cache entry.
- RSS collection works without credentials. `NEWS_API_KEY` optionally enables the NewsAPI connector. Configure additional RSS feeds as `RSS_FEEDS=Publisher|https://publisher.example/rss|Category,...`.
- PDF export embeds the configured TTF font. The defaults look for Georgia and Nirmala UI in Windows Fonts. Set `PDF_FONT_PATH_EN`, `PDF_FONT_PATH_HI` and `PDF_FONT_PATH_KN` to suitable Unicode fonts if your installation differs. Hindi/Kannada shaping uses `uharfbuzz`.
- TF-IDF ranking and extractive summaries are the default. Optional sentence embeddings and pretrained FLAN-T5 prompt inference are installed separately with `backend/requirements-ml.txt`. Set `RANKER_MODE=semantic` or `RANKER_MODE=flan`; set `FLAN_T5_MODEL` to an available model. FLAN-T5 is not fine-tuned by this project, and the default does not download model weights.

## Database And Tests

Local development creates the configured schema on startup (`AUTO_CREATE_SCHEMA=true`). For deployment, set `AUTO_CREATE_SCHEMA=false`, configure `DATABASE_URL`, and run Alembic migrations from `backend`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Run backend tests from `backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Check the frontend production bundle from the project root:

```powershell
npm.cmd run build
```

Useful API routes: `/api/health`, `/api/preferences`, `/api/news`, `/api/news/collect`, `/api/articles/{id}`, `/api/edition/generate`, `/api/edition/latest`, `/api/editions/{id}/pdf`, and `/api/delivery`. Interactive API documentation is available at `/docs` while FastAPI is running.

## How The Pipeline Works

1. RSS and optional NewsAPI metadata are normalized and deduplicated into SQLite.
2. Trafilatura attempts full-text extraction. Failed or blocked extraction is stored as `unavailable`; an RSS description is never stored as full article text.
3. TF-IDF cosine similarity ranks title, description and available article text against explicit topics, locations and additional interests. Optional embedding or FLAN prompt rerankers can be configured.
4. Extractive summaries are selected from accessible article sentences; otherwise the API marks the publisher feed description as the summary source.
5. Google Translation translates article fields and recommendation explanations into the selected edition language. A translation failure prevents the edition from being saved.
6. The translated content snapshot is stored with its edition. PDF export uses that snapshot, so it matches the edition shown in the UI.

## Current Deployment Boundary

This is a connected, testable application foundation, not a claim of fully production-secure service. Profiles are currently identified by a random browser UUID, not authenticated accounts; add authentication and authorization before exposing personal data publicly. Email schedules are persisted but no email sender or scheduler is configured. Production deployment also needs TLS, secrets management, database backups, rate limits, monitoring, and provider/font configuration. Non-English translation and non-Latin PDF rendering must be tested with real credentials and installed fonts before release.