from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db, init_db
from .models import Article, DeliveryPreference, Edition, PreferenceProfile
from .schemas import (
    ArticleOut,
    CollectOut,
    DeliveryInput,
    DeliveryOut,
    EditionOut,
    EditionRequest,
    LanguageCode,
    NewsOut,
    PreferenceInput,
    PreferenceOut,
)
from .services.flan import flan_prompt_rerank
from .services.news import collect_feeds, extract_article, extractive_summary, normalize_headline
from .services.pdf import EditionPdfError, render_edition_pdf
from .services.ranking import rank_articles, remove_semantic_near_duplicates, semantic_rerank
from .services.translation import (
    GoogleTranslationService,
    TranslationNotConfigured,
    TranslationServiceError,
)
from .settings import AUTO_CREATE_SCHEMA, CORS_ORIGINS, FLAN_T5_MODEL, RANKER_MODE, SENTENCE_TRANSFORMER_MODEL

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("inkwell.api")

app = FastAPI(title="Inkwell API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-Profile-ID"],
)


@app.on_event("startup")
def startup() -> None:
    if AUTO_CREATE_SCHEMA:
        init_db()


def _profile_id(raw_id: str) -> str:
    try:
        return str(UUID(raw_id))
    except ValueError as error:
        raise HTTPException(status_code=400, detail="X-Profile-ID must be a UUID.") from error


def _get_or_create_profile(db: Session, profile_id: str) -> PreferenceProfile:
    profile = db.get(PreferenceProfile, profile_id)
    if profile is None:
        profile = PreferenceProfile(id=profile_id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _profile(
    db: Session = Depends(get_db),
    x_profile_id: Annotated[str, Header(alias="X-Profile-ID")] = "",
) -> PreferenceProfile:
    return _get_or_create_profile(db, _profile_id(x_profile_id))


def _preference_input(profile: PreferenceProfile) -> PreferenceInput:
    return PreferenceInput(
        name=profile.name,
        topics=profile.topics,
        locations=profile.locations,
        language=profile.language,
        preferred_sources=profile.preferred_sources,
        excluded_topics=profile.excluded_topics,
        additional_interests=profile.additional_interests,
    )


def _translate_payload(
    db: Session,
    article: Article,
    language: str,
    explanation: str = "",
) -> dict[str, str]:
    service = GoogleTranslationService()
    try:
        return service.translate_article(db, article, language, {"explanation": explanation})
    finally:
        service.close()


def _article_out(
    db: Session,
    article: Article,
    language: str,
    score: float = 0,
    explanation: str = "",
) -> ArticleOut:
    try:
        translated = _translate_payload(db, article, language, explanation)
    except TranslationNotConfigured as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except TranslationServiceError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return ArticleOut(
        id=article.id,
        url=article.url,
        title=translated["title"],
        description=translated["description"],
        body=translated["body"],
        source=article.source,
        category=translated["category"],
        published_at=article.published_at,
        article_language=article.article_language,
        extraction_status=article.extraction_status,
        summary=translated["summary"],
        summary_source=article.summary_source,
        relevance_score=score,
        recommendation_explanation=translated.get("explanation", ""),
    )


def _ranked_articles(
    db: Session,
    profile: PreferenceProfile,
    language: str,
    limit: int,
    time_range: str,
) -> tuple[list[ArticleOut], str, list[str]]:
    preferences = _preference_input(profile)
    cutoff = datetime.now(timezone.utc) - {"24h": timedelta(hours=24), "3d": timedelta(days=3), "7d": timedelta(days=7)}[time_range]
    articles = list(
        db.scalars(
            select(Article)
            .where((Article.published_at.is_(None)) | (Article.published_at >= cutoff))
            .order_by(Article.published_at.desc().nullslast(), Article.created_at.desc())
            .limit(100)
        ).all()
    )
    if preferences.preferred_sources:
        preferred = {source.casefold() for source in preferences.preferred_sources}
        articles = [article for article in articles if article.source.casefold() in preferred]
    excluded = {topic.casefold() for topic in preferences.excluded_topics}
    articles = [article for article in articles if article.category.casefold() not in excluded]

    headline_seen: set[str] = set()
    unique_articles: list[Article] = []
    for article in articles:
        headline_key = normalize_headline(article.title)
        if not headline_key or headline_key in headline_seen:
            continue
        headline_seen.add(headline_key)
        unique_articles.append(article)

    extraction_errors: list[str] = []
    for article in unique_articles[: min(limit * 2, 20)]:
        if article.extraction_status == "pending":
            extracted = extract_article(article)
            if not extracted:
                extraction_errors.append(f"Full text unavailable: {article.url}")
            else:
                article.summary, article.summary_source = extractive_summary(article)
    db.commit()

    ranked, method = rank_articles(unique_articles, preferences)
    if RANKER_MODE == "semantic":
        ranked, method = semantic_rerank(ranked, preferences, SENTENCE_TRANSFORMER_MODEL)
        if method == "sentence-transformers":
            ranked = remove_semantic_near_duplicates(ranked)
            method += "+near-duplicate-filter"
    elif RANKER_MODE == "flan" and FLAN_T5_MODEL:
        ranked, method = flan_prompt_rerank(ranked, preferences, FLAN_T5_MODEL)

    result = []
    for item in ranked[:limit]:
        result.append(_article_out(db, item.article, language, item.score, item.explanation))
    db.commit()
    return result, method, extraction_errors


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "inkwell-api"}


@app.get("/api/preferences", response_model=PreferenceOut)
def get_preferences(
    db: Session = Depends(get_db),
    x_profile_id: Annotated[str, Header(alias="X-Profile-ID")] = "",
) -> PreferenceOut:
    profile = _get_or_create_profile(db, _profile_id(x_profile_id))
    return PreferenceOut.model_validate(_preference_input(profile))


@app.put("/api/preferences", response_model=PreferenceOut)
def save_preferences(
    payload: PreferenceInput,
    db: Session = Depends(get_db),
    x_profile_id: Annotated[str, Header(alias="X-Profile-ID")] = "",
) -> PreferenceOut:
    profile = _get_or_create_profile(db, _profile_id(x_profile_id))
    for field, value in payload.model_dump().items():
        setattr(profile, field, value)
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return PreferenceOut.model_validate(_preference_input(profile))


@app.post("/api/news/collect", response_model=CollectOut)
def collect_news(db: Session = Depends(get_db)) -> CollectOut:
    collected, errors = collect_feeds(db)
    return CollectOut(collected=collected, feed_errors=errors)


@app.get("/api/news", response_model=NewsOut)
def list_news(
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
    limit: int = Query(default=30, ge=1, le=100),
) -> NewsOut:
    articles = list(db.scalars(select(Article).order_by(Article.published_at.desc().nullslast(), Article.created_at.desc()).limit(limit)).all())
    language = profile.language
    try:
        return NewsOut(articles=[_article_out(db, item, language) for item in articles])
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not render news list")
        raise HTTPException(status_code=500, detail="Could not prepare the news list.") from error


@app.get("/api/articles/{article_id}", response_model=ArticleOut)
def article_detail(
    article_id: int,
    language: LanguageCode | None = None,
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> ArticleOut:
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found.")
    if article.extraction_status == "pending":
        extract_article(article)
        if article.extraction_status == "extracted":
            article.summary, article.summary_source = extractive_summary(article)
        db.commit()
    explanation = "Matches your selected interest in " + ", ".join(profile.topics[:3]) + "." if profile.topics else "Collected from your selected news feeds."
    return _article_out(db, article, language or profile.language, explanation=explanation)


@app.post("/api/edition/generate", response_model=EditionOut)
def generate_edition(
    request: EditionRequest,
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> EditionOut:
    language = request.language or profile.language
    if language != "en":
        from .settings import GOOGLE_TRANSLATE_API_KEY

        if not GOOGLE_TRANSLATE_API_KEY:
            raise HTTPException(
                status_code=503,
                detail="Hindi and Kannada editions require GOOGLE_TRANSLATE_API_KEY in backend/.env. Configure it and restart the API.",
            )
    feed_count, feed_errors = collect_feeds(db)
    logger.info("Collected %s new RSS articles for profile %s", feed_count, profile.id)
    try:
        articles, method, extraction_errors = _ranked_articles(db, profile, language, request.story_count, request.time_range)
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Edition generation failed")
        raise HTTPException(status_code=502, detail="The edition could not be generated from collected news.") from error
    if not articles:
        detail = "No articles are available in the selected time range. Check RSS feed connectivity or widen the time range."
        if feed_errors:
            detail += " Feed errors: " + "; ".join(feed_errors[:3])
        raise HTTPException(status_code=503, detail=detail)

    published_at = request.publication_date or datetime.now(timezone.utc)
    snapshot = [item.model_dump(mode="json") for item in articles]
    edition = Edition(
        profile_id=profile.id,
        language=language,
        published_at=published_at,
        article_ids=[item.id for item in articles],
        content_snapshot=snapshot,
        ranking_method=method,
    )
    db.add(edition)
    db.commit()
    db.refresh(edition)
    return EditionOut(
        edition_id=edition.id,
        language=language,
        published_at=edition.published_at,
        ranking_method=method,
        articles=articles,
        feed_errors=feed_errors + extraction_errors,
    )


@app.get("/api/editions/{edition_id}", response_model=EditionOut)
def get_edition(
    edition_id: int,
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> EditionOut:
    edition = db.scalar(select(Edition).where(Edition.id == edition_id, Edition.profile_id == profile.id))
    if edition is None:
        raise HTTPException(status_code=404, detail="Edition not found.")
    articles = [ArticleOut.model_validate(item) for item in edition.content_snapshot]
    return EditionOut(
        edition_id=edition.id,
        language=edition.language,
        published_at=edition.published_at,
        ranking_method=edition.ranking_method,
        articles=articles,
    )


@app.get("/api/edition/latest", response_model=EditionOut)
def get_latest_edition(
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> EditionOut:
    edition = db.scalar(
        select(Edition)
        .where(Edition.profile_id == profile.id)
        .order_by(Edition.published_at.desc(), Edition.id.desc())
        .limit(1)
    )
    if edition is None:
        raise HTTPException(status_code=404, detail="No edition has been generated for this profile yet.")
    articles = [ArticleOut.model_validate(item) for item in edition.content_snapshot]
    return EditionOut(
        edition_id=edition.id,
        language=edition.language,
        published_at=edition.published_at,
        ranking_method=edition.ranking_method,
        articles=articles,
    )


@app.get("/api/editions/{edition_id}/pdf")
def download_edition_pdf(
    edition_id: int,
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> Response:
    edition = db.scalar(select(Edition).where(Edition.id == edition_id, Edition.profile_id == profile.id))
    if edition is None:
        raise HTTPException(status_code=404, detail="Edition not found.")
    try:
        pdf_bytes = render_edition_pdf(edition)
    except EditionPdfError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    filename = f"inkwell-edition-{edition.id}-{edition.language}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/delivery", response_model=DeliveryOut)
def get_delivery(
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> DeliveryOut:
    delivery = db.get(DeliveryPreference, profile.id)
    if delivery is None:
        delivery = DeliveryPreference(profile_id=profile.id)
        db.add(delivery)
        db.commit()
        db.refresh(delivery)
    return DeliveryOut.model_validate(delivery)


@app.put("/api/delivery", response_model=DeliveryOut)
def save_delivery(
    payload: DeliveryInput,
    db: Session = Depends(get_db),
    profile: PreferenceProfile = Depends(_profile),
) -> DeliveryOut:
    delivery = db.get(DeliveryPreference, profile.id)
    if delivery is None:
        delivery = DeliveryPreference(profile_id=profile.id)
        db.add(delivery)
    for field, value in payload.model_dump().items():
        setattr(delivery, field, value)
    db.commit()
    db.refresh(delivery)
    return DeliveryOut.model_validate(delivery)