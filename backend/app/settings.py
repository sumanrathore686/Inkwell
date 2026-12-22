from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./inkwell.db")
GOOGLE_TRANSLATE_API_KEY = os.getenv("GOOGLE_TRANSLATE_API_KEY", "").strip()
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "").strip()
NEWS_API_URL = os.getenv("NEWS_API_URL", "https://newsapi.org/v2/top-headlines").strip()
CORS_ORIGINS = env_list("CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
RANKER_MODE = os.getenv("RANKER_MODE", "tfidf").strip().lower()
SENTENCE_TRANSFORMER_MODEL = os.getenv(
    "SENTENCE_TRANSFORMER_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
).strip()
FLAN_T5_MODEL = os.getenv("FLAN_T5_MODEL", "").strip()
API_TIMEOUT_SECONDS = float(os.getenv("API_TIMEOUT_SECONDS", "15"))
AUTO_CREATE_SCHEMA = os.getenv("AUTO_CREATE_SCHEMA", "true").strip().lower() in {"1", "true", "yes"}

DEFAULT_RSS_FEEDS = [
    ("BBC News", "https://feeds.bbci.co.uk/news/world/rss.xml", "World"),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "Technology"),
    ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "Science"),
    ("The Guardian", "https://www.theguardian.com/world/rss", "World"),
    ("The Guardian Technology", "https://www.theguardian.com/technology/rss", "Technology"),
    ("NASA", "https://www.nasa.gov/news-release/feed/", "Science"),
]


def rss_feeds() -> list[tuple[str, str, str]]:
    configured = env_list("RSS_FEEDS")
    if not configured:
        return DEFAULT_RSS_FEEDS
    feeds = []
    for item in configured:
        parts = item.split("|", 2)
        if len(parts) == 3 and parts[0].strip() and parts[1].strip():
            feeds.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
    return feeds