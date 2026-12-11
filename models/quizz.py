"""Modelo de quiz.

Lê as perguntas de quizzes.json e calcula a afinidade religiosa do
utilizador. A afinidade é obtida somando os "pesos" que cada opção
escolhida atribui a cada tradição; no fim, cada pontuação é convertida
numa percentagem face ao máximo possível para essa tradição.
"""

import json
from pathlib import Path

from models.religion import Religion

# Caminho para o quizzes.json, na raiz do projeto (tal como o users.json).
QUIZZES_FILE = Path(__file__).resolve().parent.parent / "quizzes.json"


class Quizz:
    """Representa um quiz com várias perguntas de escolha múltipla."""

    def __init__(self, data: dict):
        self.id = data["id"]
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
        """Devolve a variante rápida, só com perguntas marcadas quickQuizz."""
        quiz = cls.get(quiz_id)
        if quiz is None:
            return None
        quiz.questions = [
            question
            for question in quiz.questions
            if question.get("quickQuizz") is True
        ]
        quiz.title = "Quick Quizz"
        return quiz

    def score(self, answers: dict) -> dict:
        """Calcula o ranking de tradições a partir das respostas.

        `answers` mapeia o id da pergunta para a chave da opção escolhida,
        por exemplo {1: "A", 2: "C", ...}.
        """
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
        ranking = []
        for religion in religions:
            religion_id = religion["id"]
            max_score = maximum[religion_id]
            score = raw[religion_id]
            percentage = round(100 * score / max_score) if max_score else 0
            ranking.append({
                "religion_id": religion_id,
                "name": religion["name"],
                "name_pt": religion["name_pt"],
                "score": score,
                "percentage": percentage,
                "theology": religion.get("theology", ""),
                "philosophy": religion.get("philosophy", ""),
                "spirituality": religion.get("spirituality", ""),
            })

        # Ordena da maior para a menor afinidade.
        ranking.sort(key=lambda item: (-item["percentage"], item["name"]))
        winner = ranking[0] if ranking else None

        return {
            "ranking": ranking,
            "top3": ranking[:3],
            "winner": winner,
            "contradictions": self._contradictions(answers, winner),
        }

    def _contradictions(self, answers: dict, winner: dict | None) -> list[dict]:
        """Perguntas onde a tradição vencedora teve pouca afinidade.

        Isto ajuda a mostrar os pontos em que as respostas do utilizador
        entram em conflito com a tradição mais compatível.
        """
        if not winner:
            return []

        winner_id = winner["religion_id"]
        conflicts = []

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
                conflicts.append({
                    "question_id": question["id"],
                    "text": question["text"],
                })

        return conflicts
