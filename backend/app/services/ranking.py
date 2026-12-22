from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from ..models import Article
from ..schemas import PreferenceInput

logger = logging.getLogger(__name__)


@dataclass
class RankedArticle:
    article: Article
    score: float
    explanation: str


def _preference_text(preferences: PreferenceInput) -> str:
    return " ".join(
        [*preferences.topics, *preferences.locations, preferences.additional_interests]
    ).strip()


def _explanation(article: Article, preferences: PreferenceInput, score: float) -> str:
    text = f"{article.title} {article.description} {article.body}".casefold()
    matches = [topic for topic in preferences.topics if topic.casefold() in text]
    matches += [location for location in preferences.locations if location.casefold() in text]
    source_match = next((source for source in preferences.preferred_sources if source.casefold() == article.source.casefold()), None)
    if matches:
        return "Matches your selected interest in " + ", ".join(matches[:3]) + "."
    if source_match:
        return f"Published by your preferred source, {source_match}."
    if score > 0:
        return "Ranked using text relevance to your selected interests."
    return "A recent collected story; no exact preference match was found."


def rank_articles(articles: list[Article], preferences: PreferenceInput) -> tuple[list[RankedArticle], str]:
    query = _preference_text(preferences)
    if not articles:
        return [], "tfidf"
    if not query:
        ranked = [RankedArticle(article, 0.0, "No topic preferences were selected; ordered by publication date.") for article in articles]
        ranked.sort(key=lambda result: result.article.published_at or result.article.created_at, reverse=True)
        return ranked, "recent"

    documents = [
        " ".join(filter(None, [article.title, article.description, article.body, article.category]))
        for article in articles
    ]
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=12000)
        matrix = vectorizer.fit_transform([query, *documents])
        scores = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    except (ImportError, ValueError) as error:
        logger.warning("TF-IDF ranking unavailable; using exact keyword overlap: %s", error)
        query_words = set(re.findall(r"\w+", query.casefold()))
        scores = [
            len(query_words.intersection(set(re.findall(r"\w+", document.casefold())))) / max(len(query_words), 1)
            for document in documents
        ]

    ranked = [
        RankedArticle(article, float(score), _explanation(article, preferences, float(score)))
        for article, score in zip(articles, scores, strict=True)
    ]
    ranked.sort(key=lambda result: (result.score, result.article.published_at or result.article.created_at), reverse=True)
    return ranked, "tfidf"


def semantic_rerank(ranked: list[RankedArticle], preferences: PreferenceInput, model_name: str) -> tuple[list[RankedArticle], str]:
    """Optional on-device embedding rerank; if weights are unavailable, retain TF-IDF ranking."""
    try:
        from sentence_transformers import SentenceTransformer
        from sklearn.metrics.pairwise import cosine_similarity

        model = SentenceTransformer(model_name)
        interests = _preference_text(preferences)
        texts = [" ".join(filter(None, [item.article.title, item.article.description, item.article.body])) for item in ranked]
        vectors = model.encode([interests, *texts], normalize_embeddings=True, show_progress_bar=False)
        similarities = cosine_similarity(vectors[0:1], vectors[1:]).ravel()
        for item, vector, score in zip(ranked, vectors[1:], similarities, strict=True):
            item.article.semantic_embedding = vector.tolist()
            item.score = float(score)
        ranked.sort(key=lambda result: result.score, reverse=True)
        return ranked, "sentence-transformers"
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        logger.warning("Semantic model unavailable; keeping TF-IDF scores: %s", error)
        return ranked, "tfidf"


def remove_semantic_near_duplicates(ranked: list[RankedArticle]) -> list[RankedArticle]:
    """Remove only near-identical coverage, not articles that merely share a topic."""
    retained: list[RankedArticle] = []
    for candidate in ranked:
        vector = candidate.article.semantic_embedding
        if not vector:
            retained.append(candidate)
            continue
        headline_words = set(re.findall(r"\w+", candidate.article.title.casefold()))
        duplicate = False
        for earlier in retained:
            other_vector = earlier.article.semantic_embedding
            if not other_vector or len(other_vector) != len(vector):
                continue
            other_words = set(re.findall(r"\w+", earlier.article.title.casefold()))
            overlap = len(headline_words & other_words) / max(len(headline_words | other_words), 1)
            similarity = sum(left * right for left, right in zip(vector, other_vector, strict=True))
            if similarity >= 0.97 and overlap >= 0.65:
                duplicate = True
                break
        if not duplicate:
            retained.append(candidate)
    return retained