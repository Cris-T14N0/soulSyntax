"""Result objects produced by the quiz scoring logic.

The scoring code used to return plain dictionaries. These typed, immutable
objects make the result contract explicit and let the UI read fields directly
instead of relying on ``dict.get`` calls with string keys.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TraditionScore:
    """One tradition's position in an affinity result."""

    religion_id: int
    name: str
    score: int
    percentage: int
    theology: str = ""
    philosophy: str = ""
    spirituality: str = ""


@dataclass(frozen=True)
class Contradiction:
    """A question where the chosen option did not fit the winning tradition."""

    question_id: int
    text: str


@dataclass(frozen=True)
class QuestionReview:
    """The review of one knowledge-quiz answer."""

    question_id: int
    part: str
    text: str
    chosen: str | None
    chosen_text: str
    correct: str
    correct_text: str
    is_correct: bool


@dataclass(frozen=True)
class QuizResult:
    """Common fields shared by every quiz result."""

    quiz_id: int
    title: str


@dataclass(frozen=True)
class AffinityResult(QuizResult):
    """Ranking and analysis produced by an affinity quiz."""

    total_questions: int
    ranking: tuple[TraditionScore, ...]
    top3: tuple[TraditionScore, ...]
    winner: TraditionScore | None
    contradictions: tuple[Contradiction, ...]


@dataclass(frozen=True)
class KnowledgeResult(QuizResult):
    """Score and per-question review produced by a knowledge quiz."""

    correct: int
    total: int
    percentage: int
    details: tuple[QuestionReview, ...]
