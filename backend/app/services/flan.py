from __future__ import annotations

import logging
import re
from functools import lru_cache

from ..models import Article
from ..schemas import PreferenceInput
from .ranking import RankedArticle

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_model(model_name: str):
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
    return tokenizer, model


def _generate(model_name: str, prompt: str) -> str:
    import torch

    tokenizer, model = _load_model(model_name)
    inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=512)
    with torch.inference_mode():
        output = model.generate(**inputs, max_new_tokens=12, do_sample=False)
    return tokenizer.decode(output[0], skip_special_tokens=True).strip()


def flan_prompt_rerank(
    ranked: list[RankedArticle], preferences: PreferenceInput, model_name: str
) -> tuple[list[RankedArticle], str]:
    """Use pretrained prompt inference only; this does not fine-tune FLAN-T5."""
    if not ranked or not model_name:
        return ranked, "tfidf"
    interests = ", ".join(preferences.topics + preferences.locations)
    if preferences.additional_interests:
        interests += f". {preferences.additional_interests}"
    original_scores = [item.score for item in ranked]
    try:
        initial = ranked[: min(8, len(ranked))]
        for item in initial:
            article = item.article
            prompt = (
                "Rate how relevant this news article is to the reader's explicitly selected interests. "
                "Return one integer from 1 (not relevant) to 5 (highly relevant).\n"
                f"Reader interests: {interests}\n"
                f"Article headline: {article.title}\n"
                f"Article description: {article.description[:700]}\n"
                "Relevance rating:"
            )
            answer = _generate(model_name, prompt)
            match = re.search(r"\b([1-5])\b", answer)
            if match:
                item.score = float(match.group(1)) / 5

        initial.sort(key=lambda result: result.score, reverse=True)
        # Compare adjacent candidates from the top of the pointwise list only.
        comparisons = min(3, len(initial) // 2)
        for index in range(comparisons):
            first = initial[index * 2]
            second = initial[index * 2 + 1]
            prompt = (
                "Compare these two news articles for the reader's stated interests. "
                "Answer only A or B.\n"
                f"Reader interests: {interests}\n"
                f"Article A: {first.article.title}. {first.article.description[:350]}\n"
                f"Article B: {second.article.title}. {second.article.description[:350]}\n"
                "More relevant article:"
            )
            answer = _generate(model_name, prompt).upper()
            if answer.startswith("B"):
                first.score, second.score = second.score + 0.001, first.score - 0.001
        initial.sort(key=lambda result: result.score, reverse=True)
        return initial + ranked[len(initial) :], "tfidf+flan-prompt-inference"
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        logger.warning("FLAN-T5 unavailable; preserving TF-IDF order: %s", error)
        for item, score in zip(ranked, original_scores, strict=True):
            item.score = score
        return ranked, "tfidf"