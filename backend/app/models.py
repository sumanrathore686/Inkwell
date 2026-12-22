from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from .db import Base


class PreferenceProfile(Base):
    __tablename__ = "preference_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    topics: Mapped[list[str]] = mapped_column(JSON, default=list)
    locations: Mapped[list[str]] = mapped_column(JSON, default=list)
    language: Mapped[str] = mapped_column(String(2), default="en")
    preferred_sources: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_topics: Mapped[list[str]] = mapped_column(JSON, default=list)
    additional_interests: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(1000))
    description: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(200), default="Unknown source")
    category: Mapped[str] = mapped_column(String(120), default="News")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    article_language: Mapped[str] = mapped_column(String(12), default="und")
    extraction_status: Mapped[str] = mapped_column(String(32), default="pending")
    summary: Mapped[str] = mapped_column(Text, default="")
    summary_source: Mapped[str] = mapped_column(String(32), default="unavailable")
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    semantic_embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class TranslationCache(Base):
    __tablename__ = "translation_cache"
    __table_args__ = (
        UniqueConstraint(
            "article_id", "target_language", "field_name", "content_hash", name="uq_article_translation_version"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), index=True)
    target_language: Mapped[str] = mapped_column(String(2))
    field_name: Mapped[str] = mapped_column(String(32))
    content_hash: Mapped[str] = mapped_column(String(64))
    translated_text: Mapped[str] = mapped_column(Text)
    detected_source_language: Mapped[str | None] = mapped_column(String(12), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class Edition(Base):
    __tablename__ = "editions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("preference_profiles.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(2))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    article_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    content_snapshot: Mapped[list[dict]] = mapped_column(JSON, default=list)
    ranking_method: Mapped[str] = mapped_column(String(64), default="tfidf")


class DeliveryPreference(Base):
    __tablename__ = "delivery_preferences"

    profile_id: Mapped[str] = mapped_column(ForeignKey("preference_profiles.id", ondelete="CASCADE"), primary_key=True)
    email_enabled: Mapped[bool] = mapped_column(default=False)
    email: Mapped[str] = mapped_column(String(320), default="")
    delivery_time: Mapped[str] = mapped_column(String(5), default="07:00")
    frequency: Mapped[str] = mapped_column(String(20), default="daily")