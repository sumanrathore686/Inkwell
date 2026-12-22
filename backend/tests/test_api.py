from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import main, settings
from app.db import Base, get_db
from app.models import Article


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with test_sessions() as session:
            yield session

    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setattr(main, "collect_feeds", lambda db: (0, []))
    main.app.dependency_overrides[get_db] = override_db
    with TestClient(main.app) as client:
        client.profile_id = str(uuid4())
        client.db_factory = test_sessions
        yield client
    main.app.dependency_overrides.clear()
    engine.dispose()


def headers(client: TestClient) -> dict[str, str]:
    return {"X-Profile-ID": client.profile_id}


def test_profile_preferences_are_persisted(api_client: TestClient) -> None:
    response = api_client.put(
        "/api/preferences",
        headers=headers(api_client),
        json={
            "name": "Asha",
            "topics": ["Science"],
            "locations": ["Karnataka"],
            "language": "en",
            "preferred_sources": ["BBC News"],
            "excluded_topics": ["Celebrity news"],
            "additional_interests": "Space missions",
        },
    )
    assert response.status_code == 200
    saved = api_client.get("/api/preferences", headers=headers(api_client))
    assert saved.status_code == 200
    assert saved.json()["name"] == "Asha"
    assert saved.json()["topics"] == ["Science"]


def test_generate_edition_uses_persisted_article(api_client: TestClient) -> None:
    saved = api_client.put(
        "/api/preferences",
        headers=headers(api_client),
        json={"name": "Asha", "topics": ["Technology"], "language": "en"},
    )
    assert saved.status_code == 200
    with api_client.db_factory() as session:
        session.add(Article(
            url="https://example.test/technology-story",
            title="Technology researchers publish a new device security study",
            description="The study reviews security practices for connected devices.",
            body="The full article body is available for this integration test.",
            source="Example News",
            category="Technology",
            published_at=datetime.now(timezone.utc),
            article_language="en",
            extraction_status="extracted",
            summary="Researchers review security practices for connected devices.",
            summary_source="extractive",
        ))
        session.commit()
    result = api_client.post(
        "/api/edition/generate",
        headers=headers(api_client),
        json={"language": "en", "story_count": 6, "time_range": "24h"},
    )
    assert result.status_code == 200, result.text
    assert result.json()["articles"][0]["title"].startswith("Technology researchers")
    assert result.json()["ranking_method"] == "tfidf"
    latest = api_client.get("/api/edition/latest", headers=headers(api_client))
    assert latest.status_code == 200
    assert latest.json()["edition_id"] == result.json()["edition_id"]


def test_regional_translation_requires_configured_provider(api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "GOOGLE_TRANSLATE_API_KEY", "")
    response = api_client.post(
        "/api/edition/generate",
        headers=headers(api_client),
        json={"language": "hi", "story_count": 6, "time_range": "24h"},
    )
    assert response.status_code == 503
    assert "GOOGLE_TRANSLATE_API_KEY" in response.json()["detail"]
