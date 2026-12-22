from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

LanguageCode = Literal["en", "hi", "kn"]


class PreferenceInput(BaseModel):
    name: str = Field(default="", max_length=120)
    topics: list[str] = Field(default_factory=list, max_length=30)
    locations: list[str] = Field(default_factory=list, max_length=20)
    language: LanguageCode = "en"
    preferred_sources: list[str] = Field(default_factory=list, max_length=30)
    excluded_topics: list[str] = Field(default_factory=list, max_length=30)
    additional_interests: str = Field(default="", max_length=2000)


class PreferenceOut(PreferenceInput):
    model_config = ConfigDict(from_attributes=True)


class ArticleOut(BaseModel):
    id: int
    url: HttpUrl
    title: str
    description: str
    body: str
    source: str
    category: str
    published_at: datetime | None
    article_language: str
    extraction_status: str
    summary: str
    summary_source: str
    relevance_score: float = 0
    recommendation_explanation: str = ""


class NewsOut(BaseModel):
    articles: list[ArticleOut]
    feed_errors: list[str] = Field(default_factory=list)


class EditionRequest(BaseModel):
    language: LanguageCode | None = None
    story_count: int = Field(default=6, ge=3, le=20)
    time_range: Literal["24h", "3d", "7d"] = "24h"
    publication_date: datetime | None = None


class EditionOut(BaseModel):
    edition_id: int
    language: LanguageCode
    published_at: datetime
    ranking_method: str
    articles: list[ArticleOut]
    feed_errors: list[str] = Field(default_factory=list)


class CollectOut(BaseModel):
    collected: int
    feed_errors: list[str] = Field(default_factory=list)


class DeliveryInput(BaseModel):
    email_enabled: bool = False
    email: str = Field(default="", max_length=320)
    delivery_time: str = Field(default="07:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    frequency: Literal["daily", "weekdays", "weekly"] = "daily"


class DeliveryOut(DeliveryInput):
    model_config = ConfigDict(from_attributes=True)
