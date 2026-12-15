"""Modelo de quiz.

Lê as perguntas de quizzes.json. Os quizzes de afinidade somam os "pesos"
que cada opção escolhida atribui a cada tradição e convertem a pontuação
numa percentagem face ao máximo possível. Os quizzes de conhecimento
comparam as respostas com a chave indicada em ``correct``.
"""

import json

from models.paths import resource_path
from models.quiz_result import (
    AffinityResult,
    Contradiction,
    KnowledgeResult,
    QuestionReview,
    QuizResult,
    TraditionScore,
)
from models.religion import Religion

# Caminho para o quizzes.json, na raiz do projeto (tal como o users.json).
QUIZZES_FILE = resource_path("quizzes.json")


class Quizz:
    """Representa um quiz com várias perguntas de escolha múltipla."""

    def __init__(self, data: dict):
        self.id = data["id"]
        self.mode = data.get("mode", "affinity")
        self.title = data.get("title", "Quiz")
        self.description = data.get("description", "")
        self.questions = data.get("questions", [])

    @staticmethod
    def all() -> list[dict]:
        """Devolve a lista de quizzes guardados no JSON."""
        if not QUIZZES_FILE.exists():
            return []
        with QUIZZES_FILE.open("r", encoding="utf-8") as file:
            try:
                return json.load(file)
            except json.JSONDecodeError:
                return []

    @classmethod
    def get(cls, quiz_id: int) -> "Quizz | None":
        """Devolve o quiz com o id indicado (ou None)."""
        for data in cls.all():
            if data["id"] == quiz_id:
                return cls(data)
        return None

    @classmethod
    def quick(cls, quiz_id: int = 1) -> "Quizz | None":
        """Devolve a variante rápida, só com perguntas marcadas com quickQuizz."""
        quiz = cls.get(quiz_id)
        if quiz is None:
            return None
        quiz.questions = [
            question
            for question in quiz.questions
            if question.get("quickQuizz") is True
        ]
        quiz.title = "Quick Quiz"
        return quiz

    def score(self, answers: dict[int, str]) -> QuizResult:
        """Calcula o resultado do quiz a partir das respostas.

        Em quizzes de afinidade devolve um ``AffinityResult``; em quizzes
        de conhecimento devolve um ``KnowledgeResult``. ``answers`` mapeia o
        id da pergunta para a chave da opção escolhida, por exemplo
        {1: "A", 2: "C", ...}.
        """
        if self.mode == "knowledge":
            return self._score_knowledge(answers)

        religions = Religion.all()

        # Pontuação obtida e pontuação máxima possível por tradição.
        raw = {religion["id"]: 0 for religion in religions}
        maximum = {religion["id"]: 0 for religion in religions}

        for question in self.questions:
            chosen = answers.get(question["id"])
            best_for_question = {religion["id"]: 0 for religion in religions}

            for option in question["options"]:
                for religion_id, weight in option.get("weights", {}).items():
                    religion_id = int(religion_id)
                    # Máximo que esta tradição podia obter nesta pergunta.
                    if weight > best_for_question[religion_id]:
                        best_for_question[religion_id] = weight
                    # Soma apenas se o utilizador escolheu esta opção.
                    if option["key"] == chosen:
                        raw[religion_id] += weight

            for religion_id, weight in best_for_question.items():
                maximum[religion_id] += weight

        # Constrói o ranking com percentagem de afinidade.
        ranking: list[TraditionScore] = []
        for religion in religions:
            religion_id = religion["id"]
            max_score = maximum[religion_id]
            score = raw[religion_id]
            percentage = round(100 * score / max_score) if max_score else 0
            ranking.append(
                TraditionScore(
                    religion_id=religion_id,
                    name=religion["name"],
                    score=score,
                    percentage=percentage,
                    theology=religion.get("theology", ""),
                    philosophy=religion.get("philosophy", ""),
                    spirituality=religion.get("spirituality", ""),
                )
            )

        # Ordena da maior para a menor afinidade.
        ranking.sort(key=lambda item: (-item.percentage, item.name))
        winner = ranking[0] if ranking else None

        return AffinityResult(
            quiz_id=self.id,
            title=self.title,
            total_questions=len(self.questions),
            ranking=tuple(ranking),
            top3=tuple(ranking[:3]),
            winner=winner,
            contradictions=tuple(self._contradictions(answers, winner)),
        )

    def _score_knowledge(self, answers: dict[int, str]) -> KnowledgeResult:
        """Avalia um quiz de conhecimento comparando com a chave correta."""
        details: list[QuestionReview] = []
        correct_count = 0
        for question in self.questions:
            chosen = answers.get(question["id"])
            correct = question.get("correct", "")
            option_texts = {
                option.get("key", ""): option.get("text", "")
                for option in question.get("options", [])
            }
            # Respostas em falta ou com chaves desconhecidas contam como incorretas.
            is_correct = chosen == correct
            if is_correct:
                correct_count += 1
            details.append(
                QuestionReview(
                    question_id=question["id"],
                    part=question.get("part", ""),
                    text=question.get("text", ""),
                    chosen=chosen,
                    chosen_text=option_texts.get(chosen, "No answer"),
                    correct=correct,
                    correct_text=option_texts.get(correct, ""),
                    is_correct=is_correct,
                )
            )

        total = len(self.questions)
        # Um quiz vazio devolve 0% em vez de provocar uma divisão por zero.
        return KnowledgeResult(
            quiz_id=self.id,
            title=self.title,
            correct=correct_count,
            total=total,
            percentage=round(100 * correct_count / total) if total else 0,
            details=tuple(details),
        )

    def _contradictions(
        self, answers: dict, winner: TraditionScore | None
    ) -> list[Contradiction]:
        """Perguntas onde a tradição vencedora teve pouca afinidade.

        Isto ajuda a mostrar os pontos em que as respostas do utilizador
        entram em conflito com a tradição mais compatível.
        """
        if not winner:
            return []

        winner_id = winner.religion_id
        conflicts: list[Contradiction] = []

        for question in self.questions:
            chosen = answers.get(question["id"])
            if chosen is None:
                continue

            chosen_weight = 0
            best_weight = 0
            for option in question["options"]:
                weight = option.get("weights", {}).get(str(winner_id), 0)
                if weight > best_weight:
                    best_weight = weight
                if option["key"] == chosen:
                    chosen_weight = weight

            # Considera conflito quando a opção escolhida dá menos de
            # metade do peso máximo possível à tradição vencedora.
            if best_weight > 0 and chosen_weight < best_weight / 2:
                conflicts.append(
                    Contradiction(
                        question_id=question["id"],
                        text=question["text"],
                    )
                )

        return conflicts
