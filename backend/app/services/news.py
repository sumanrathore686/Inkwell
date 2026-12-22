from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime, timezone
from time import struct_time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx
import trafilatura
from langdetect import DetectorFactory, LangDetectException, detect
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Article
from ..settings import API_TIMEOUT_SECONDS, NEWS_API_KEY, NEWS_API_URL, rss_feeds

logger = logging.getLogger(__name__)
DetectorFactory.seed = 0


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(key, value) for key, value in parse_qsl(parts.query) if not key.lower().startswith("utm_")]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(query), ""))


def normalize_headline(title: str) -> str:
    normalized = unicodedata.normalize("NFKD", title).casefold()
    return re.sub(r"[^\w]+", " ", normalized, flags=re.UNICODE).strip()


def _published_date(value: struct_time | None) -> datetime | None:
    if not value:
        return None
    return datetime(*value[:6], tzinfo=timezone.utc)


def detect_language(text: str) -> str:
    if not text.strip():
        return "und"
    try:
        return detect(text)
    except LangDetectException:
        return "und"


def collect_feeds(db: Session) -> tuple[int, list[str]]:
    collected = 0
    errors: list[str] = []
    known_urls = set(db.scalars(select(Article.url)).all())
    known_headlines = {
        normalize_headline(item)
        for item in db.scalars(select(Article.title)).all()
        if item.strip()
    }
    headers = {"User-Agent": "InkwellNewsReader/1.0 (+RSS aggregator)"}

    with httpx.Client(timeout=API_TIMEOUT_SECONDS, headers=headers, follow_redirects=True) as client:
        for source, feed_url, category in rss_feeds():
            try:
                response = client.get(feed_url)
                response.raise_for_status()
                parsed = feedparser.parse(response.content)
                if parsed.bozo and not parsed.entries:
                    raise ValueError("The feed returned invalid RSS/Atom data.")
                for entry in parsed.entries:
                    link = entry.get("link", "").strip()
                    title = entry.get("title", "").strip()
                    if not link or not title:
                        continue
                    canonical_url = normalize_url(link)
                    headline_key = normalize_headline(title)
                    if canonical_url in known_urls or headline_key in known_headlines:
                        continue
                    description = entry.get("summary", entry.get("description", ""))
                    description = re.sub(r"<[^>]+>", " ", description).strip()
                    article = Article(
                        url=canonical_url,
                        title=title[:1000],
                        description=description,
                        body="",
                        source=source,
                        category=category,
                        published_at=_published_date(entry.get("published_parsed") or entry.get("updated_parsed")),
                        article_language=detect_language(f"{title} {description}"),
                        extraction_status="pending",
                        summary=description,
                        summary_source="feed_description" if description else "unavailable",
                    )
                    db.add(article)
                    known_urls.add(canonical_url)
                    known_headlines.add(headline_key)
                    collected += 1
            except (httpx.HTTPError, ValueError, UnicodeError) as error:
                logger.warning("Could not collect %s feed: %s", source, error)
                errors.append(f"{source}: {error}")
        if NEWS_API_KEY:
            try:
                response = client.get(
                    NEWS_API_URL,
                    params={"country": "in", "pageSize": 100},
                    headers={"X-Api-Key": NEWS_API_KEY},
                )
                response.raise_for_status()
                for item in response.json().get("articles", []):
                    link = (item.get("url") or "").strip()
                    title = (item.get("title") or "").strip()
                    if not link or not title:
                        continue
                    canonical_url = normalize_url(link)
                    headline_key = normalize_headline(title)
                    if canonical_url in known_urls or headline_key in known_headlines:
                        continue
                    published = item.get("publishedAt")
                    try:
                        published_at = datetime.fromisoformat(published.replace("Z", "+00:00")) if published else None
                    except ValueError:
                        published_at = None
                    source = (item.get("source") or {}).get("name") or "NewsAPI publisher"
                    description = item.get("description") or ""
                    db.add(Article(
                        url=canonical_url,
                        title=title[:1000],
                        description=description,
                        body="",
                        source=source,
                        category="News",
                        published_at=published_at,
                        article_language=detect_language(f"{title} {description}"),
                        extraction_status="pending",
                        summary=description,
                        summary_source="feed_description" if description else "unavailable",
                    ))
                    known_urls.add(canonical_url)
                    known_headlines.add(headline_key)
                    collected += 1
            except (httpx.HTTPError, ValueError, UnicodeError) as error:
                logger.warning("NewsAPI collection failed: %s", error)
                errors.append(f"NewsAPI: {error}")
    db.commit()
    return collected, errors


def extract_article(article: Article) -> bool:
    """Fetch publisher text. Feed descriptions remain metadata, never full article body."""
    try:
        response = httpx.get(
            article.url,
            timeout=API_TIMEOUT_SECONDS,
            follow_redirects=True,
            headers={"User-Agent": "InkwellNewsReader/1.0 (+article text extraction)"},
        )
        response.raise_for_status()
        extracted = trafilatura.extract(
            response.text,
            url=str(response.url),
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
        if not extracted or len(extracted.strip()) < 200:
            article.extraction_status = "unavailable"
            return False
        article.body = extracted.strip()
        article.extraction_status = "extracted"
        article.article_language = detect_language(f"{article.title} {article.body[:3000]}")
        article.keywords = _keywords(article.body)
        article.summary = ""
        article.summary_source = "pending"
        return True
    except (httpx.HTTPError, ValueError, UnicodeError) as error:
        logger.info("Article extraction unavailable for %s: %s", article.url, error)
        article.extraction_status = "unavailable"
        return False


def _keywords(text: str, limit: int = 12) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z'-]{3,}", text.lower())
    stop = {"about", "after", "also", "because", "being", "could", "first", "from", "have", "into", "more", "other", "said", "than", "that", "their", "there", "these", "they", "this", "those", "were", "what", "when", "where", "which", "while", "with", "would"}
    counts: dict[str, int] = {}
    for word in words:
        if word not in stop:
            counts[word] = counts.get(word, 0) + 1
    return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def extractive_summary(article: Article, max_sentences: int = 3) -> tuple[str, str]:
    if not article.body:
        if article.description:
            return article.description, "feed_description"
        return "", "unavailable"
    sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+", article.body) if len(item.strip()) > 35]
    if not sentences:
        return article.body[:600], "article_excerpt"
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(stop_words="english", max_features=6000)
        matrix = vectorizer.fit_transform([article.title, *sentences])
        scores = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
        selected = sorted(range(len(sentences)), key=lambda index: (-float(scores[index]), index))[:max_sentences]
        selected.sort()
        return " ".join(sentences[index] for index in selected), "extractive"
    except (ValueError, ImportError):
        return " ".join(sentences[:max_sentences]), "extractive"