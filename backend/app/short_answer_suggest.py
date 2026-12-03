"""Keyword / similarity helper score for SHORT_ANSWER manual grading.

Does not replace human grading — only suggests a starting score from the
reference answer and optional qa_rubrics.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")


def _plain(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(_plain(item) for item in value)
    return str(value).strip()


def _normalize_compact(text: str) -> str:
    return _SPACE_RE.sub("", text.casefold())


def _tokens(text: str) -> set[str]:
    """Latin words + CJK unigrams/bigrams for rough keyword overlap."""
    found: set[str] = set()
    for chunk in _TOKEN_RE.findall(text or ""):
        lower = chunk.casefold()
        if re.fullmatch(r"[a-z0-9_]+", lower):
            if len(lower) >= 1:
                found.add(lower)
            continue
        # CJK run
        for char in chunk:
            found.add(char)
        for index in range(len(chunk) - 1):
            found.add(chunk[index : index + 2])
    return found


def _phrase_hits(student: str, reference: str) -> float:
    """Fraction of reference phrases (len>=2) that appear in the student text."""
    left = _normalize_compact(student)
    right = _plain(reference)
    if not left or not right:
        return 0.0
    phrases: list[str] = []
    for chunk in _TOKEN_RE.findall(right):
        if re.fullmatch(r"[a-z0-9_]+", chunk, flags=re.IGNORECASE):
            if len(chunk) >= 2:
                phrases.append(chunk.casefold())
            continue
        if len(chunk) <= 2:
            phrases.append(chunk)
        else:
            # Sliding bigrams + whole chunk for CJK descriptions.
            phrases.append(chunk)
            for index in range(len(chunk) - 1):
                phrases.append(chunk[index : index + 2])
    if not phrases:
        return 0.0
    unique = list(dict.fromkeys(phrases))
    hits = sum(1 for phrase in unique if _normalize_compact(phrase) in left)
    return hits / len(unique)


def text_similarity(student: str, reference: str) -> float:
    """Blend sequence ratio, Jaccard, coverage, and phrase hits into 0..1."""
    left = _plain(student)
    right = _plain(reference)
    if not left or not right:
        return 0.0

    # Light synonym bridge for common grading wording.
    left_aug = left.replace("例如", "举例例子").replace("比如", "举例例子")
    right_aug = right.replace("实际例子", "举例例子").replace("例子", "举例例子")

    seq = SequenceMatcher(None, _normalize_compact(left_aug), _normalize_compact(right_aug)).ratio()
    student_tokens = _tokens(left_aug)
    reference_tokens = _tokens(right_aug)
    if not student_tokens or not reference_tokens:
        jaccard = 0.0
        coverage = 0.0
    else:
        overlap = student_tokens & reference_tokens
        jaccard = len(overlap) / len(student_tokens | reference_tokens)
        coverage = len(overlap) / len(reference_tokens)
    phrases = _phrase_hits(left_aug, right_aug)

    # Coverage + phrase hits emphasize "did the student hit the scoring keywords".
    return max(
        0.0,
        min(1.0, 0.25 * seq + 0.15 * jaccard + 0.35 * coverage + 0.25 * phrases),
    )


def _score_from_similarity(similarity: float, points: int) -> int:
    if points <= 0:
        return 0
    if similarity < 0.10:
        return 0
    if similarity >= 0.78:
        return points
    # Slightly generous mid-band so keyword-heavy answers are not under-scored.
    curved = similarity ** 0.85
    return max(1, min(points, int(round(curved * points))))


def suggest_short_answer_score(
    *,
    student_answer: Any,
    reference_answer: Any,
    qa_rubrics: list[dict] | None,
    max_score: int,
) -> dict[str, Any]:
    """Return suggested score metadata for the grading UI.

    Shape::
        {
          "suggested_score": int,
          "similarity": float,          # overall 0..1
          "method": "rubrics" | "reference" | "empty",
          "rubric_hits": [{"title", "points", "awarded", "similarity"}],
          "summary": str,               # short Chinese hint
        }
    """
    max_score = max(0, int(max_score))
    student = _plain(student_answer)
    reference = _plain(reference_answer)
    rubrics = [item for item in (qa_rubrics or []) if isinstance(item, dict)]

    empty = {
        "suggested_score": 0,
        "similarity": 0.0,
        "method": "empty",
        "rubric_hits": [],
        "summary": "无作答，建议 0 分",
    }
    if not student:
        return empty
    if max_score <= 0:
        return {
            "suggested_score": 0,
            "similarity": 0.0,
            "method": "empty",
            "rubric_hits": [],
            "summary": "满分为 0",
        }

    if rubrics:
        hits: list[dict[str, Any]] = []
        awarded_sum = 0
        rubric_points_sum = 0
        sims: list[float] = []
        for rubric in rubrics:
            title = _plain(rubric.get("title"))
            description = _plain(rubric.get("description"))
            try:
                points = int(rubric.get("points") or 0)
            except (TypeError, ValueError):
                points = 0
            points = max(0, points)
            rubric_points_sum += points
            # Prefer the rubric description (scoring intent); fall back to title + paper reference.
            primary = description or title
            secondary = " ".join(part for part in (title, description, reference) if part)
            sim = max(
                text_similarity(student, primary) if primary else 0.0,
                text_similarity(student, secondary) if secondary else 0.0,
            )
            # Boost when distinctive description phrases (len>=4) are literally present.
            student_compact = _normalize_compact(student.replace("例如", "举例").replace("比如", "举例"))
            desc_phrases: list[str] = []
            for chunk in _TOKEN_RE.findall(description or title):
                if len(chunk) < 4:
                    continue
                # Sliding 4-grams catch "后进先出" inside longer rubric sentences.
                for index in range(len(chunk) - 3):
                    desc_phrases.append(chunk[index : index + 4])
            if desc_phrases:
                unique_phrases = list(dict.fromkeys(desc_phrases))
                hit_count = sum(
                    1
                    for phrase in unique_phrases
                    if _normalize_compact(phrase) in student_compact
                )
                if hit_count:
                    # One solid keyword hit → ~0.65; more hits approach full credit.
                    sim = max(sim, min(0.95, 0.50 + 0.18 * hit_count))
            awarded = _score_from_similarity(sim, points)
            awarded_sum += awarded
            sims.append(sim)
            hits.append(
                {
                    "title": title or "评分点",
                    "points": points,
                    "awarded": awarded,
                    "similarity": round(sim, 3),
                }
            )

        if rubric_points_sum > 0 and rubric_points_sum != max_score:
            suggested = int(round(awarded_sum * max_score / rubric_points_sum))
        else:
            suggested = awarded_sum
        suggested = max(0, min(max_score, suggested))
        overall = sum(sims) / len(sims) if sims else 0.0
        return {
            "suggested_score": suggested,
            "similarity": round(overall, 3),
            "method": "rubrics",
            "rubric_hits": hits,
            "summary": f"按评分点关键词/相似度建议 {suggested}/{max_score} 分",
        }

    sim = text_similarity(student, reference) if reference else 0.0
    suggested = _score_from_similarity(sim, max_score)
    return {
        "suggested_score": suggested,
        "similarity": round(sim, 3),
        "method": "reference",
        "rubric_hits": [],
        "summary": (
            f"相对参考答案相似度 {round(sim * 100)}%，建议 {suggested}/{max_score} 分"
            if reference
            else "无参考答案，无法自动建议"
        ),
    }
