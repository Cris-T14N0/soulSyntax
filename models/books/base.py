"""Modelos e contrato comuns aos provedores de textos sagrados.

Define os modelos ``Book`` e ``Passage``, a exceção ``ProviderError``, a
classe abstrata ``Provider`` e a fábrica polimórfica usada para escolher o
provedor a partir do URL em ``religions.json``.
"""

from __future__ import annotations

import urllib.parse
from abc import ABC, abstractmethod
from dataclasses import dataclass

# Livro imutável e compacto devolvido pelos providers
@dataclass(frozen=True, slots=True)
class Book:
    """Representa um livro ou coleção dentro de um provedor."""

    id: str
    title: str

# Passagem imutável (referencia + texto) de um capítulo
@dataclass(frozen=True, slots=True)
class Passage:
    """Representa uma passagem/versículo de um capítulo."""

    ref: str
    text: str

# Exceção única para falhas de rede ou de dados
class ProviderError(RuntimeError):
    """Erro base para falhas de um provedor de textos."""

# Classe abstrata que cada provider depois implementa
class Provider(ABC):
    """Interface comum para todos os provedores de textos sagrados.

    Cada subclasse concreta declara os hosts que consegue tratar em
    ``api_hosts`` e é registada automaticamente; a fábrica ``from_url``
    percorre esse registo e delega a construção em ``build``.
    """

    name = ""
    api_hosts: tuple[str, ...] = ()
    _registry: list[type["Provider"]] = []

    # Regista automaticamente as subclasses
    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        
        # Só registamos classes que declaram hosts explicitamente
        if "api_hosts" in cls.__dict__ and cls.api_hosts:
            Provider._registry.append(cls)

    # Escolher o provider pelo host do URL
    @classmethod
    def from_url(cls, api_url: str) -> "Provider | None":
        """Devolve o provedor adequado ao URL da flag ``book`` ou None."""
        url = (api_url or "").strip().rstrip("/")
        if not url:
            return None
        parsed = urllib.parse.urlparse(url)
        host = parsed.netloc.lower()
        if not host:
            return None
        for provider_cls in Provider._registry:
            if any(domain in host for domain in provider_cls.api_hosts):
                return provider_cls.build(parsed)
        return None

    # Cria a instância a partir do URL já analisado.
    @classmethod
    def build(cls, parsed: urllib.parse.ParseResult) -> "Provider | None":
        """Constrói o provedor a partir do URL já analisado."""
        scheme = parsed.scheme or "https"
        base = f"{scheme}://{parsed.netloc}{parsed.path}"
        return cls(base=base.rstrip("/"))  # type: ignore[call-arg]

    # Lista os livros disponíveis na fonte.
    @abstractmethod
    def list_books(self) -> list[Book]:
        """Devolve a lista de livros disponíveis."""

    # Lista os capítulos de um livro.
    @abstractmethod
    def list_chapters(self, book_id: str) -> list[str]:
        """Devolve a lista de identificadores de capítulos de um livro."""

    # Retorna as passagens de um capítulo.
    @abstractmethod
    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        """Devolve as passagens de um capítulo."""
