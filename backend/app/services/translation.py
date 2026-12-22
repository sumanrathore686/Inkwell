from __future__ import annotations

import hashlib
import html
import logging
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Article, TranslationCache
from ..settings import API_TIMEOUT_SECONDS, GOOGLE_TRANSLATE_API_KEY

logger = logging.getLogger(__name__)
GOOGLE_TRANSLATE_URL = "https://translation.googleapis.com/language/translate/v2"
SUPPORTED_LANGUAGES = {"en", "hi", "kn"}


class TranslationNotConfigured(RuntimeError):
    pass


class TranslationServiceError(RuntimeError):
    pass


def _chunks(text: str, limit: int = 4000) -> list[str]:
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        split_at = remaining.rfind(" ", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


class GoogleTranslationService:
    """Google Cloud Translation v2 adapter with database-backed field caching."""

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self.api_key = api_key if api_key is not None else GOOGLE_TRANSLATE_API_KEY
        self.client = client or httpx.Client(timeout=API_TIMEOUT_SECONDS)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def translate_article(
        self,
        db: Session,
        article: Article,
        target: str,
        extra_fields: dict[str, str] | None = None,
    ) -> dict[str, str]:
        if target not in SUPPORTED_LANGUAGES:
            raise TranslationServiceError(f"Unsupported language '{target}'. Choose en, hi or kn.")

        fields = {
            "title": article.title,
            "description": article.description,
            "body": article.body,
            "summary": article.summary,
            "category": article.category,
        }
        fields.update(extra_fields or {})
        if target == article.article_language or (target == "en" and article.article_language not in {"hi", "kn"}):
            return fields
        if not self.api_key:
            raise TranslationNotConfigured(
                "Hindi and Kannada editions require GOOGLE_TRANSLATE_API_KEY in backend/.env."
            )

        result: dict[str, str] = {}
        missing: dict[str, tuple[str, str]] = {}
        for field_name, original in fields.items():
            if not original:
                result[field_name] = ""
                continue
            digest = hashlib.sha256(original.encode("utf-8")).hexdigest()
            cached = db.scalar(
                select(TranslationCache).where(
                    TranslationCache.article_id == article.id,
                    TranslationCache.target_language == target,
                    TranslationCache.field_name == field_name,
                    TranslationCache.content_hash == digest,
                )
            )
            if cached:
                result[field_name] = cached.translated_text
            else:
                missing[field_name] = (original, digest)

        if missing:
            for field_name, (original, digest) in missing.items():
                translated, detected = self._translate_text(original, target)
                result[field_name] = translated
                db.add(
                    TranslationCache(
                        article_id=article.id,
                        target_language=target,
                        field_name=field_name,
                        content_hash=digest,
                        translated_text=translated,
                        detected_source_language=detected,
                    )
                )
            db.flush()
        return result

    def _translate_text(self, text: str, target: str) -> tuple[str, str | None]:
        translated_chunks: list[str] = []
        detected: str | None = None
        chunks = _chunks(text)
        try:
            for offset in range(0, len(chunks), 100):
                batch = chunks[offset : offset + 100]
                response = None
                for attempt in range(3):
                    response = self.client.post(
                        GOOGLE_TRANSLATE_URL,
                        params={"key": self.api_key},
                        json={"q": batch, "target": target, "format": "text"},
                    )
                    if response.status_code not in {429, 500, 502, 503, 504}:
                        break
                    if attempt < 2:
                        time.sleep(0.25 * (2**attempt))
                response.raise_for_status()
                translations = response.json().get("data", {}).get("translations", [])
                if len(translations) != len(batch):
                    raise TranslationServiceError("Translation provider returned an incomplete response.")
                for item in translations:
                    translated_chunks.append(html.unescape(item.get("translatedText", "")))
                    detected = item.get("detectedSourceLanguage", detected)
        except (httpx.HTTPError, ValueError, KeyError) as error:
            logger.warning("Translation request failed: %s", error)
            raise TranslationServiceError(
                "The translation provider could not translate this article. No translated edition was created."
            ) from error

        if not all(translated_chunks):
            raise TranslationServiceError("Translation provider returned empty translated content.")
        return " ".join(translated_chunks), detected