from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Article
from app.schemas import PreferenceInput
from app.services import news
from app.services.news import collect_feeds, extract_article, extractive_summary, normalize_headline, normalize_url
from app.services.ranking import RankedArticle, rank_articles, remove_semantic_near_duplicates
from app.services.pdf import EditionPdfError, _font_path, render_edition_pdf
from app.services.translation import GoogleTranslationService, TranslationServiceError
from app.models import Edition


@pytest.fixture
def db_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_normalize_url_removes_tracking_and_fragment() -> None:
    assert normalize_url("HTTPS://Example.com/story/?utm_source=feed&id=8#section") == "https://example.com/story?id=8"


def test_normalize_headline_collapses_punctuation() -> None:
    assert normalize_headline("India's New Space-Science Plan!") == "india s new space science plan"


def test_feed_description_is_not_promoted_to_full_article_text() -> None:
    article = Article(
        url="https://example.test/story",
        title="A long headline about public research work",
        description="Publisher feed description only.",
        body="",
        source="Example",
        category="Science",
        extraction_status="unavailable",
        summary="Publisher feed description only.",
        summary_source="feed_description",
    )
    summary, source = extractive_summary(article)
    assert article.body == ""
    assert summary == article.description
    assert source == "feed_description"


def test_rss_collection_normalizes_and_persists_feed_item(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    xml = b"""<?xml version='1.0'?><rss version='2.0'><channel><title>Test</title>
      <item><title>Research teams publish a climate study</title>
      <link>https://news.example.test/story?utm_source=rss</link>
      <description>A publisher feed description.</description>
      <pubDate>Fri, 04 Dec 2026 08:00:00 GMT</pubDate></item></channel></rss>"""

    class FakeResponse:
        content = xml

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            return FakeResponse()

    monkeypatch.setattr(news, "rss_feeds", lambda: [("Example Feed", "https://feed.example.test/rss", "Science")])
    monkeypatch.setattr(news.httpx, "Client", FakeClient)
    count, errors = collect_feeds(db_session)
    article = db_session.query(Article).one()
    assert count == 1
    assert errors == []
    assert article.url == "https://news.example.test/story"
    assert article.body == ""
    assert article.extraction_status == "pending"
    assert article.summary_source == "feed_description"


def test_blocked_article_records_unavailable_status(monkeypatch: pytest.MonkeyPatch) -> None:
    article = Article(
        url="https://blocked.example.test/story",
        title="Publisher headline",
        description="Publisher description only.",
        body="",
        source="Example",
        category="News",
        extraction_status="pending",
    )

    def blocked_request(*args, **kwargs):
        raise httpx.ConnectError("publisher blocked request")

    monkeypatch.setattr(news.httpx, "get", blocked_request)
    assert extract_article(article) is False
    assert article.extraction_status == "unavailable"
    assert article.body == ""


def test_tfidf_ranks_explicit_interest_and_explains_match() -> None:
    now = datetime.now(timezone.utc)
    articles = [
        Article(id=1, url="https://example.test/sports", title="Local football final", description="A sports report", source="Desk", category="Sports", published_at=now),
        Article(id=2, url="https://example.test/security", title="Cybersecurity teams disclose a new network vulnerability", description="Security researchers investigate the issue", source="Desk", category="Technology", published_at=now),
    ]
    ranked, method = rank_articles(articles, PreferenceInput(topics=["Cybersecurity"]))
    assert method == "tfidf"
    assert ranked[0].article.id == 2
    assert "Cybersecurity" in ranked[0].explanation


def test_semantic_duplicate_filter_keeps_distinct_coverage() -> None:
    first = Article(id=1, url="https://example.test/a", title="City research team reports satellite image results", semantic_embedding=[1.0, 0.0])
    duplicate = Article(id=2, url="https://example.test/b", title="City research team reports satellite image results", semantic_embedding=[0.999, 0.01])
    different = Article(id=3, url="https://example.test/c", title="A new climate model studies coastal flooding", semantic_embedding=[0.999, 0.01])
    ranked = [RankedArticle(first, 0.9, "first"), RankedArticle(duplicate, 0.8, "duplicate"), RankedArticle(different, 0.7, "different")]
    unique = remove_semantic_near_duplicates(ranked)
    assert [item.article.id for item in unique] == [1, 3]


def test_translation_response_is_cached_by_content_version(db_session: Session) -> None:
    article = Article(
        url="https://example.test/article",
        title="A report about regional science",
        description="Scientists reported new observations.",
        body="",
        source="Example",
        category="Science",
        extraction_status="unavailable",
        summary="Scientists reported new observations.",
        summary_source="feed_description",
    )
    db_session.add(article)
    db_session.commit()
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        import json

        payload = json.loads(request.content)
        return httpx.Response(
            200,
            json={"data": {"translations": [
                {"translatedText": f"hi:{text}", "detectedSourceLanguage": "en"}
                for text in payload["q"]
            ]}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = GoogleTranslationService(api_key="test-only", client=client)
    first = service.translate_article(db_session, article, "hi")
    call_count = len(calls)
    second = service.translate_article(db_session, article, "hi")
    assert first["title"].startswith("hi:")
    assert second == first
    assert len(calls) == call_count
    client.close()


def test_translation_provider_failure_does_not_return_source_as_translation(db_session: Session) -> None:
    article = Article(
        id=1,
        url="https://example.test/article",
        title="English headline",
        description="",
        body="",
        source="Example",
        category="News",
        extraction_status="unavailable",
        summary="",
        summary_source="unavailable",
    )
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    service = GoogleTranslationService(api_key="test-only", client=client)
    with pytest.raises(TranslationServiceError):
        service.translate_article(db_session, article, "kn")
    client.close()


def test_kannada_source_can_be_translated_back_to_english(db_session: Session) -> None:
    article = Article(
        id=2,
        url="https://example.test/kannada-article",
        title="ಕನ್ನಡ ಸುದ್ದಿಯ ಶೀರ್ಷಿಕೆ",
        description="",
        body="",
        source="Example",
        category="ಸುದ್ದಿ",
        article_language="kn",
        extraction_status="unavailable",
        summary="",
        summary_source="unavailable",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        values = json.loads(request.content)["q"]
        return httpx.Response(200, json={"data": {"translations": [{"translatedText": f"English: {value}"} for value in values]}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = GoogleTranslationService(api_key="test-only", client=client)
    translated = service.translate_article(db_session, article, "en")
    assert translated["title"].startswith("English:")
    client.close()


def test_pdf_contains_selected_edition_when_unicode_font_is_available() -> None:
    try:
        _font_path("en")
    except EditionPdfError:
        pytest.skip("Set PDF_FONT_PATH_EN to an installed TTF font to test PDF generation.")
    edition = Edition(
        id=1,
        profile_id="99999999-9999-4999-8999-999999999999",
        language="en",
        published_at=datetime.now(timezone.utc),
        article_ids=[1],
        content_snapshot=[{
            "title": "A real selected article headline",
            "category": "Science",
            "summary": "The article summary stored in the edition snapshot.",
            "source": "Example publisher",
            "url": "https://example.test/article",
            "recommendation_explanation": "Matches your selected interest in science.",
        }],
        ranking_method="tfidf",
    )
    result = render_edition_pdf(edition)
    assert result.startswith(b"%PDF")
    assert len(result) > 500
