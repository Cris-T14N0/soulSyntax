"""Modelo de tradição carregado de religions.json.

Cada tradição tem um id, nome, nome em português e pequenas descrições
teológica, filosófica e espiritual. Os dados vivem em religions.json.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from models.paths import resource_path

if TYPE_CHECKING:
    from models.books import Provider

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

    @property
    def provider(self) -> Provider | None:
        """Devolve o provedor de textos sagrados configurado na flag ``book``."""
        from models.sacred_texts import provider_from_api_url

        api_url = (self.book or "").strip()
        return provider_from_api_url(api_url) if api_url else None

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
