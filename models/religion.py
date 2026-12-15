"""Modelo de tradição carregado de religions.json.

Cada tradição tem um id, nome, nome em português e pequenas descrições
teológica, filosófica e espiritual. Os dados vivem em religions.json.
"""

import json

from models.paths import resource_path

# Caminho para o religions.json, na raiz do projeto.
RELIGIONS_FILE = resource_path("religions.json")


class Religion:
    """Representa uma tradição religiosa ou filosófica."""

    def __init__(self, data: dict):
        self.id = data["id"]
        self.name = data["name"]
        self.name_pt = data["name_pt"]
        self.theology = data.get("theology", "")
        self.philosophy = data.get("philosophy", "")
        self.spirituality = data.get("spirituality", "")
        self.book = data.get("book", "")

    @staticmethod
    def all() -> list[dict]:
        """Devolve a lista de todas as tradições guardadas no JSON."""
        if not RELIGIONS_FILE.exists():
            return []
        with RELIGIONS_FILE.open("r", encoding="utf-8") as file:
            try:
                return json.load(file)
            except json.JSONDecodeError:
                return []

    @classmethod
    def get(cls, religion_id: int) -> "Religion | None":
        """Devolve a tradição com o id indicado (ou None)."""
        for data in cls.all():
            if data["id"] == religion_id:
                return cls(data)
        return None
