"""Utilitários de HTML usados pelos provedores MediaWiki e de texto.

Concentra a limpeza de etiquetas HTML e o parser MediaWiki partilhado
por Wikisource e Wikipédia.
"""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

# Limpa tags e entidades de uma string HTML.
def strip_html(text: str) -> str:
    """Remove etiquetas HTML simples e descodifica entidades da string."""
    clean = re.sub(r"<[^>]+>", "", text or "")
    return unescape(clean).replace("\xa0", " ").strip()

# Extrai apenas o texto útil do HTML renderizado pelo MediaWiki.
class MediaWikiHTMLParser(HTMLParser):
    """Extrai parágrafos legíveis do HTML renderizado pelo MediaWiki."""

    _SKIP_TAGS = {"style", "script", "noscript"}
    _SKIP_CLASSES = {
        "ws-noexport",
        "noprint",
        "wst-header",
        "ws-header",
        "mw-editsection",
        "catlinks",
        "printfooter",
        "mw-references-wrap",
        "reference",
        "references",
        "pagenum",
        "ws-summary",
        "toc",
        "vector-toc",
        "mw-table-of-contents",
        "infobox",
        "navbox",
        "vertical-navbox",
        "hatnote",
        "metadata",
        "ambox",
        "shortdescription",
    }
    _BLOCK_TAGS = {
        "p",
        "div",
        "li",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "blockquote",
        "table",
        "ul",
        "ol",
        "section",
    }
    _VOID_TAGS = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    # Prepara o acumulador de texto e a pilha de zonas ignoradas.
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_stack: list[bool] = []

    # Marca tags a ignorar e abre blocos de parágrafo.
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        skip = tag in self._SKIP_TAGS or bool(classes & self._SKIP_CLASSES)
        if tag in self._VOID_TAGS:
            if not skip and tag == "br":
                self._parts.append("\n")
            return
        self._skip_stack.append(skip)
        if any(self._skip_stack):
            return
        if tag in self._BLOCK_TAGS:
            self._parts.append("\n\n")

    # Trata tags auto-fechadas, como <br/>.
    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if any(self._skip_stack):
            return
        if tag == "br":
            self._parts.append("\n")

    # Fecha o bloco atual e repõe a zona ignorada.
    def handle_endtag(self, tag: str) -> None:
        if not self._skip_stack:
            return
        skip = self._skip_stack.pop()
        if skip or any(self._skip_stack):
            return
        if tag in self._BLOCK_TAGS:
            self._parts.append("\n\n")

    # Guarda texto apenas fora das zonas ignoradas.
    def handle_data(self, data: str) -> None:
        if not any(self._skip_stack):
            self._parts.append(data)

    # Normaliza o texto recolhido e devolve os parágrafos.
    def paragraphs(self) -> list[str]:
        """Normaliza o texto extraído e devolve os seus parágrafos."""
        raw = "".join(self._parts).replace("\xa0", " ")
        raw = re.sub(r"[ \t\r\f\v]+", " ", raw)
        raw = re.sub(r" *\n *", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        paragraphs: list[str] = []
        for part in re.split(r"\n{2,}", raw):
            part = re.sub(r"\s+", " ", part).strip()
            if (
                not part
                or part.startswith("↑")
                or part.isdigit()
                or part.casefold() == "click to enlarge image"
                or re.fullmatch(r"[\W_]+", part)
            ):
                continue
            paragraphs.append(part)
        return paragraphs
