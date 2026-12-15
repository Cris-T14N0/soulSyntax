"""Provedores MediaWiki: Wikisource e Wikipédia.

Ambos partilham o acesso à API ``action=parse``/``action=query`` e a
extração de parágrafos do HTML; cada um só acrescenta o seu catálogo e
a forma de mapear capítulos.
"""

from __future__ import annotations

import re
import urllib.parse

from models.books.base import Book, Passage, ProviderError
from models.books.html import MediaWikiHTMLParser, strip_html
from models.books.http import HttpProvider


class MediaWikiProvider(HttpProvider):
    """Base comum às APIs MediaWiki (Wikisource e Wikipédia)."""

    def _api(self, **params: object) -> dict:
        """Chama a API MediaWiki e valida a resposta de erro."""
        data = self._get_json(self.base, **params)
        if not isinstance(data, dict):
            raise ProviderError("Unexpected MediaWiki response.")
        if "error" in data:
            error = data.get("error") or {}
            raise ProviderError(str(error.get("info", "MediaWiki error")))
        return data

    @staticmethod
    def _parse_data(data: dict) -> dict:
        parsed = data.get("parse")
        return parsed if isinstance(parsed, dict) else {}

    def _paragraphs_from_html(self, html: str) -> list[str]:
        parser = MediaWikiHTMLParser()
        parser.feed(html or "")
        return parser.paragraphs()

    @staticmethod
    def _passages(title: str, paragraphs: list[str]) -> list[Passage]:
        return [
            Passage(f"{title} ({index})", text)
            for index, text in enumerate(paragraphs, 1)
        ]


# --------------------------------------------------------------------------
# Religiões étnicas e indígenas - Wikisource (MediaWiki API, sem chave)
# --------------------------------------------------------------------------
class WikisourceProvider(MediaWikiProvider):
    """Provedor para textos de tradições com pouco conteúdo via Wikisource."""

    api_hosts = ("wikisource.org",)
    name = "Wikisource (MediaWiki API)"
    docs = "https://www.mediawiki.org/wiki/API:Main_page"

    _COLLECTIONS = {
        "indigenous": {
            "native-religions-mexico-peru": {
                "title": "The Native Religions of Mexico and Peru",
                "page": "The Native Religions of Mexico and Peru",
            },
            "myths-mexico-peru": {
                "title": "The Myths of Mexico and Peru",
                "page": "The Myths of Mexico and Peru",
            },
            "myths-legends-british-north-america": {
                "title": "Myths and Legends of British North America",
                "page": "Myths and Legends of British North America",
            },
        },
        "jainism": {
            "outlines-of-jainism": {
                "title": "Outlines of Jainism",
                "page": "Outlines of Jainism",
            },
            "heart-of-jainism": {
                "title": "The Heart of Jainism",
                "page": "The Heart of Jainism",
            },
        },
    }
    _SKIP_SUFFIXES = {"index", "bibliographical note"}

    def __init__(
        self,
        base: str,
        collection: str,
        book_id: str | None = None,
    ):
        super().__init__(base)
        self.collection = collection
        self._books = self._COLLECTIONS[collection]
        self.book_id = book_id if book_id in self._books else None

    @classmethod
    def build(cls, parsed: urllib.parse.ParseResult) -> "WikisourceProvider | None":
        query = urllib.parse.parse_qs(parsed.query)
        collection = (query.get("collection") or [None])[0]
        scheme = parsed.scheme or "https"
        base = f"{scheme}://{parsed.netloc}/w/api.php"
        parts = [part for part in parsed.path.split("/") if part]
        book_id: str | None = None
        if len(parts) >= 2 and parts[0] == "wiki":
            # Aceita também URLs de páginas (ex.: /wiki/The_Myths...).
            title = urllib.parse.unquote(parts[1]).replace("_", " ")
            match = next(
                (
                    (coll, bid)
                    for coll, books in cls._COLLECTIONS.items()
                    for bid, meta in books.items()
                    if meta["page"].casefold() == title.casefold()
                ),
                None,
            )
            if match:
                collection, book_id = match
        if collection not in cls._COLLECTIONS:
            return None
        return cls(base=base, collection=collection, book_id=book_id)

    def list_books(self) -> list[Book]:
        if self.book_id:
            meta = self._books[self.book_id]
            return [Book(self.book_id, meta["title"])]
        return [Book(bid, meta["title"]) for bid, meta in self._books.items()]

    @staticmethod
    def _natural_key(value: str) -> list[tuple[int, int | str]]:
        return [
            (0, int(part)) if part.isdigit() else (1, part.casefold())
            for part in re.split(r"(\d+)", value)
            if part
        ]

    @staticmethod
    def _roman_to_int(value: str) -> int | None:
        roman = value.upper()
        if not roman or not re.fullmatch(r"[IVXLCDM]+", roman):
            return None
        values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
        total = 0
        previous = 0
        for char in reversed(roman):
            current = values[char]
            if current < previous:
                total -= current
            else:
                total += current
                previous = current
        return total

    @classmethod
    def _chapter_key(cls, value: str) -> tuple[list[tuple[int, int | str]], int]:
        match = re.match(r"^(.*?\b)([IVXLCDM]+)$", value.strip(), re.IGNORECASE)
        if match:
            roman = cls._roman_to_int(match.group(2))
            if roman is not None:
                return cls._natural_key(match.group(1)), roman
        return cls._natural_key(value), 0

    def _subpages(self, page: str) -> tuple[str, ...]:
        prefix = f"{page}/"
        data = self._api(
            action="query",
            list="allpages",
            apprefix=prefix,
            aplimit="max",
            format="json",
            formatversion="2",
        )
        query = data.get("query") if isinstance(data.get("query"), dict) else {}
        pages = query.get("allpages", []) or []
        names = [
            item["title"][len(prefix):]
            for item in pages
            if item.get("title", "").startswith(prefix)
        ]
        return tuple(sorted(names, key=self._chapter_key))

    def list_chapters(self, book_id: str) -> list[str]:
        meta = self._books.get(book_id)
        if not meta:
            raise ProviderError(f"Unknown book: {book_id}")
        subpages = [
            name
            for name in self._subpages(meta["page"])
            if name.casefold() not in self._SKIP_SUFFIXES
        ]
        return subpages if subpages else ["Full text"]

    def _chapter_html(self, page: str) -> str:
        data = self._api(
            action="parse",
            page=page,
            prop="text",
            format="json",
            formatversion="2",
            redirects="1",
        )
        return self._parse_data(data).get("text", "")

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        meta = self._books.get(book_id)
        if not meta:
            raise ProviderError(f"Unknown book: {book_id}")
        page = meta["page"] if chapter == "Full text" else f"{meta['page']}/{chapter}"
        paragraphs = self._paragraphs_from_html(self._chapter_html(page))
        if not paragraphs:
            raise ProviderError(f"No text available for chapter: {chapter}")
        return self._passages(chapter, paragraphs)


# --------------------------------------------------------------------------
# Tradições sem textos públicos acessíveis - Wikipédia (MediaWiki API)
# --------------------------------------------------------------------------
class WikipediaProvider(MediaWikiProvider):
    """Provedor de panoramas enciclopédicos para tradições sem texto público."""

    api_hosts = ("wikipedia.org",)
    name = "Wikipedia (overview)"
    docs = "https://www.mediawiki.org/wiki/API:Main_page"

    _COLLECTIONS = {
        "cao-dai": {
            "title": "Cao Dai — overview (Wikipedia)",
            "page": "Caodaism",
        },
        "tenrikyo": {
            "title": "Tenrikyo — overview (Wikipedia)",
            "page": "Tenrikyo",
        },
        "cheondoism": {
            "title": "Cheondoism — overview (Wikipedia)",
            "page": "Cheondoism",
        },
        "yiguandao": {
            "title": "Yiguandao — overview (Wikipedia)",
            "page": "Yiguandao",
        },
    }
    _SKIP_SECTIONS = {
        "notes",
        "see also",
        "references",
        "sources",
        "further reading",
        "external links",
        "footnotes",
        "bibliography",
        "citations",
        "works cited",
        "literature",
    }

    def __init__(self, base: str, collection: str):
        super().__init__(base)
        self.collection = collection

    @classmethod
    def build(cls, parsed: urllib.parse.ParseResult) -> "WikipediaProvider | None":
        query = urllib.parse.parse_qs(parsed.query)
        collection = (query.get("collection") or [None])[0]
        if collection not in cls._COLLECTIONS:
            return None
        scheme = parsed.scheme or "https"
        base = f"{scheme}://{parsed.netloc}/w/api.php"
        return cls(base=base, collection=collection)

    def _meta(self, book_id: str) -> dict[str, str]:
        if book_id != self.collection:
            raise ProviderError(f"Unknown book: {book_id}")
        return self._COLLECTIONS[self.collection]

    def list_books(self) -> list[Book]:
        meta = self._COLLECTIONS[self.collection]
        return [Book(self.collection, meta["title"])]

    def _sections(self, page: str) -> tuple[tuple[str, str], ...]:
        data = self._api(
            action="parse",
            page=page,
            prop="sections",
            format="json",
            formatversion="2",
            redirects="1",
        )
        parsed = self._parse_data(data)
        sections: list[tuple[str, str]] = []
        for section in parsed.get("sections", []) or []:
            line = strip_html(section.get("line", "")).strip()
            index = str(section.get("index", ""))
            if not line or not index or line.casefold() in self._SKIP_SECTIONS:
                continue
            sections.append((index, line))
        return tuple(sections)

    def list_chapters(self, book_id: str) -> list[str]:
        meta = self._meta(book_id)
        sections = self._sections(meta["page"])
        return [line for _, line in sections] if sections else ["Overview"]

    def _page_html(self, page: str, section: str | None) -> str:
        params: dict[str, object] = {
            "action": "parse",
            "page": page,
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
        }
        if section is not None:
            params["section"] = section
        data = self._api(**params)
        return self._parse_data(data).get("text", "")

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        meta = self._meta(book_id)
        section: str | None = None
        title = chapter
        if chapter != "Overview":
            for index, line in self._sections(meta["page"]):
                if line.casefold() == chapter.casefold():
                    section = index
                    title = line
                    break
            if section is None:
                raise ProviderError(f"Chapter not found: {chapter}")

        paragraphs = self._paragraphs_from_html(
            self._page_html(meta["page"], section)
        )
        if paragraphs and paragraphs[0].casefold() == title.casefold():
            paragraphs = paragraphs[1:]
        if not paragraphs:
            raise ProviderError(f"No text available for chapter: {chapter}")
        return self._passages(title, paragraphs)
