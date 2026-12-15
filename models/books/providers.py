"""Provedores de textos sagrados.

Reúne os providers das três famílias usadas pelo projeto: APIs JSON
diretas, MediaWiki (Wikisource/Wikipédia) e Project Gutenberg
(CText/Gutendex). Cada classe concreta declara ``api_hosts`` e
constrói-se a partir do URL da flag ``book`` em ``religions.json``.
"""

from __future__ import annotations

import re
import urllib.parse
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from models.books.base import Book, Passage, ProviderError
from models.books.html import MediaWikiHTMLParser, strip_html
from models.books.http import HttpProvider


# --------------------------------------------------------------------------
# MediaWiki - Wikisource e Wikipédia
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# Project Gutenberg - CText e Gutendex
# --------------------------------------------------------------------------

class GutenbergTextProvider(HttpProvider):
    """Base para provedores que extraem texto simples do Project Gutenberg."""

    @staticmethod
    def strip_boilerplate(text: str) -> str:
        """Remove cabeçalho/rodapé Gutenberg e normaliza as quebras de linha."""
        text = re.split(r"\*\*\*\s*START OF[^\n]*\*\*\*", text, maxsplit=1)[-1]
        text = re.split(r"\*\*\*\s*END OF[^\n]*\*\*\*", text, maxsplit=1)[0]
        return text.replace("\r\n", "\n").replace("\r", "\n")

    @staticmethod
    def split_passages(body: str) -> list[tuple[str, str]]:
        """Divide um capítulo em versículos numerados ou parágrafos."""
        body = body.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not body:
            return []

        marker_re = re.compile(r"(?m)^[ \t]*(\d{1,2})\.\s+")
        markers = list(marker_re.finditer(body))
        passages: list[tuple[str, str]] = []

        if markers:
            preamble = body[:markers[0].start()].strip()
            if preamble:
                text = re.sub(r"\s+", " ", preamble).strip()
                passages.append(("1", text))
            for index, match in enumerate(markers):
                start = match.end()
                end = (
                    markers[index + 1].start()
                    if index + 1 < len(markers)
                    else len(body)
                )
                text = re.sub(r"\s+", " ", body[start:end]).strip()
                if text:
                    passages.append((match.group(1), text))
        else:
            # Sem numeração interna: mantém o capítulo como uma passagem.
            # (As quebras de linha do Gutenberg também cortam frases a meio,
            # por isso não servem para dividir parágrafos.)
            text = re.sub(r"\s+", " ", body).strip()
            if text:
                passages.append(("1", text))
        return passages


# --------------------------------------------------------------------------
# Confucionismo / Taoismo - textos via Project Gutenberg (fallback sem auth)
# A API do Chinese Text Project (ctext.org) passou a exigir autenticação,
# pelo que usamos edições em texto simples do Project Gutenberg.
# --------------------------------------------------------------------------
class CTextProvider(GutenbergTextProvider):
    """Provedor para textos confucionistas/taoistas (Gutenberg)."""

    api_hosts = ("ctext.org",)
    name = "Chinese texts (Gutenberg)"
    docs = "https://www.gutenberg.org/"

    _BOOKS = {
        "analects": {
            "title": "The Analects (Confucianism)",
            "url": "https://www.gutenberg.org/cache/epub/3330/pg3330.txt",
        },
        "dao-de-jing": {
            "title": "Dao De Jing (Taoism)",
            "url": "https://www.gutenberg.org/cache/epub/216/pg216.txt",
        },
    }

    def __init__(self, base: str, book_id: str | None = None):
        super().__init__(base)
        self.book_id = book_id if book_id in self._BOOKS else None
        self._parsed_cache: OrderedDict[str, list[tuple[str, str]]] = OrderedDict()

    @classmethod
    def build(cls, parsed: urllib.parse.ParseResult) -> "CTextProvider":
        scheme = parsed.scheme or "https"
        base = f"{scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        # A URL pode indicar o livro (ex.: /analects, /dao-de-jing)
        # para cada tradição mostrar apenas o seu texto principal.
        parts = [part for part in parsed.path.split("/") if part]
        return cls(base=base, book_id=parts[-1] if parts else None)

    def list_books(self) -> list[Book]:
        if self.book_id:
            meta = self._BOOKS[self.book_id]
            return [Book(self.book_id, meta["title"])]
        return [Book(bid, meta["title"]) for bid, meta in self._BOOKS.items()]

    def _parsed(self, book_id: str) -> list[tuple[str, str]]:
        """Devolve [(nome_capitulo, texto)] extraídos do texto Gutenberg."""
        meta = self._BOOKS.get(book_id)
        if not meta:
            raise ProviderError(f"Unknown book: {book_id}")
        if book_id in self._parsed_cache:
            self._parsed_cache.move_to_end(book_id)
            return self._parsed_cache[book_id]
        text = self._get_text(meta["url"])
        parsed = (
            self._parse_dao_de_jing(text)
            if book_id == "dao-de-jing"
            else self._parse_analects(text)
        )
        self._parsed_cache[book_id] = parsed
        self._parsed_cache.move_to_end(book_id)
        while len(self._parsed_cache) > 8:
            self._parsed_cache.popitem(last=False)
        return parsed

    @staticmethod
    def _parse_dao_de_jing(text: str) -> list[tuple[str, str]]:
        lines = CTextProvider.strip_boilerplate(text).split("\n")

        # Identifica o início de cada capítulo pela ordem esperada (1..81).
        # Capítulos têm duas linhas em branco antes; versículos dentro de um
        # capítulo têm apenas uma, o que evita confundir "2." com o capítulo 2.
        starts: list[tuple[int, int, int]] = []  # (num, line_idx, content_col)
        expected = 1
        for idx, line in enumerate(lines):
            if expected > 81:
                break
            match = re.match(r"^[ \t]*(?:Ch\.\s*)?(\d{1,2})\.\s*(.*)$", line)
            if not match or int(match.group(1)) != expected:
                continue
            blanks = 0
            prev = idx - 1
            while prev >= 0 and not lines[prev].strip():
                blanks += 1
                prev -= 1
            if blanks < 2:
                continue
            starts.append((expected, idx, match.start(2)))
            expected += 1

        chapters: list[tuple[str, str]] = []
        for pos, (num, line_idx, content_col) in enumerate(starts):
            end_idx = starts[pos + 1][1] if pos + 1 < len(starts) else len(lines)
            body_lines: list[str] = []
            first = lines[line_idx][content_col:]
            if first.strip():
                body_lines.append(first)
            body_lines.extend(lines[line_idx + 1:end_idx])
            body = "\n".join(body_lines)
            body = re.sub(r"(?m)^\s*PART\s+[IVXLC]+\.\s*$", "", body).strip()
            if body:
                chapters.append((f"Chapter {num}", body))
        return chapters

    @staticmethod
    def _parse_analects(text: str) -> list[tuple[str, str]]:
        # Estrutura típica: "BOOK I. HSIO R." / "CHAPTER I." / "CHAP. I.".
        text = CTextProvider.strip_boilerplate(text)

        chapters: list[tuple[str, str]] = []
        seen_names: dict[str, int] = {}
        book_matches = list(re.finditer(r"(?m)^\s*BOOK\s+([IVXLC]+)\.?.*$", text))
        for bidx, bmatch in enumerate(book_matches):
            book_label = bmatch.group(1)
            bstart = bmatch.end()
            bend = book_matches[bidx + 1].start() if bidx + 1 < len(book_matches) else len(text)
            block = text[bstart:bend]
            chap_matches = list(
                re.finditer(r"(?m)^\s*CHAP(?:TER)?\.?\s*([IVXLC]+)\.?\s*(.*)$", block)
            )
            if not chap_matches:
                body = block.strip()
                if body:
                    name = f"Book {book_label}"
                    seen_names[name] = seen_names.get(name, 0) + 1
                    if seen_names[name] > 1:
                        name = f"{name} ({seen_names[name]})"
                    chapters.append((name, body))
                continue
            for cidx, cmatch in enumerate(chap_matches):
                chap_label = cmatch.group(1)
                cstart = cmatch.end()
                cend = chap_matches[cidx + 1].start() if cidx + 1 < len(chap_matches) else len(block)
                inline = (cmatch.group(2) or "").strip()
                body = (inline + "\n" + block[cstart:cend]).strip()
                if body:
                    name = f"Book {book_label} Ch. {chap_label}"
                    seen_names[name] = seen_names.get(name, 0) + 1
                    if seen_names[name] > 1:
                        name = f"{name} ({seen_names[name]})"
                    chapters.append((name, body))
        if not chapters:
            body = text.strip()
            if body:
                chapters = [("Analects", body)]
        return chapters

    def list_chapters(self, book_id: str) -> list[str]:
        parsed = self._parsed(book_id)
        if book_id != "analects":
            return [name for name, _ in parsed]
        # Agrupa os capítulos da tradução (Book I Ch. I, ...) pelos 20 livros
        # do Analects, como os livros/capítulos da Bíblia.
        books: list[str] = []
        for name, _ in parsed:
            book_name = name.split(" Ch. ", 1)[0]
            if book_name not in books:
                books.append(book_name)
        return books

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        matches: list[tuple[str, str]] = []
        for name, body in self._parsed(book_id):
            if name == chapter or (
                book_id == "analects" and name.startswith(chapter + " Ch.")
            ):
                matches.append((name, body))
        if not matches:
            raise ProviderError(f"Chapter not found: {chapter}")

        passages: list[Passage] = []
        for name, body in matches:
            passages.extend(
                Passage(f"{name} ({ref})", text)
                for ref, text in self.split_passages(body)
            )
        return passages


# --------------------------------------------------------------------------
# Genérico - Project Gutenberg via Gutendex
# --------------------------------------------------------------------------
class GutenbergProvider(GutenbergTextProvider):
    """Provedor genérico através do Project Gutenberg (Gutendex)."""

    api_hosts = ("gutendex.com",)
    name = "Project Gutenberg (Gutendex)"
    docs = "https://gutendex.com/"

    def __init__(
        self,
        base: str,
        page_chars: int = 3000,
        search_query: str = "sacred",
    ):
        super().__init__(base)
        self.page_chars = page_chars
        # Cada tradição pode indicar o seu próprio termo de pesquisa no URL
        # de religions.json (ex.: https://gutendex.com/books?search=shinto).
        self.search_query = search_query
        self._book_texts: OrderedDict[str, str] = OrderedDict()

    @classmethod
    def build(cls, parsed: urllib.parse.ParseResult) -> "GutenbergProvider":
        query = urllib.parse.parse_qs(parsed.query)
        search = (query.get("search") or [None])[0]
        scheme = parsed.scheme or "https"
        base = f"{scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"
        return cls(base=base, search_query=search or "sacred")

    def search(self, query: str, languages: str | None = None) -> list[Book]:
        params: dict[str, object] = {"search": query}
        if languages:
            params["languages"] = languages
        data = self._get_json(self.base, **params)
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise ProviderError("Unexpected response from Gutendex.")
        return [Book(str(b["id"]), b["title"]) for b in results]

    def list_books(self) -> list[Book]:
        # Erros de rede sobem para o ecrã mostrar uma mensagem de erro em vez
        # de sugerir conteúdo de outra tradição ou "sem livros".
        return self.search(self.search_query, languages="en")

    def _store_text(self, book_id: str, text: str) -> None:
        self._book_texts[book_id] = text
        self._book_texts.move_to_end(book_id)
        while len(self._book_texts) > 4:
            self._book_texts.popitem(last=False)

    def _text(self, book_id: str) -> str:
        if book_id in self._book_texts:
            self._book_texts.move_to_end(book_id)
            return self._book_texts[book_id]

        # Tenta primeiro o endpoint direto de ficheiros do Gutenberg (mais estável).
        direct_urls = [
            f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt",
            f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt",
            f"https://www.gutenberg.org/files/{book_id}/{book_id}.txt",
        ]
        for url in direct_urls:
            try:
                text = self._get_text(url)
                if text.strip():
                    self._store_text(book_id, text)
                    return text
            except ProviderError:
                continue

        meta = self._get_json(f"{self.base}/{book_id}")
        formats = meta.get("formats", {}) if isinstance(meta, dict) else {}
        url = next(
            (u for m, u in formats.items() if m.startswith("text/plain")), None
        )
        if not url:
            raise ProviderError("This book has no plain-text version.")
        text = self._get_text(url)
        self._store_text(book_id, text)
        return text

    def list_chapters(self, book_id: str) -> list[str]:
        n = -(-len(self._text(book_id)) // self.page_chars)
        return [str(i) for i in range(1, n + 1)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        try:
            index = int(chapter) - 1
        except ValueError as err:
            raise ProviderError(f"Chapter not found: {chapter}") from err
        text = self._text(book_id)
        start = index * self.page_chars
        if index < 0 or start >= len(text):
            raise ProviderError(f"Chapter not found: {chapter}")
        chunk = text[start:start + self.page_chars]
        return [Passage(f"p.{chapter}", chunk.strip())]


# --------------------------------------------------------------------------
# APIs JSON diretas
# --------------------------------------------------------------------------

# Cristianismo / Rastafari - https://bible-api.com (sem chave)
# Traduções: "web", "kjv", "almeida" (português), ...
class BibleProvider(HttpProvider):
    """Provedor para a Bíblia via bible-api.com."""

    api_hosts = ("bible-api.com",)
    name = "Bible (bible-api.com)"
    docs = "https://bible-api.com/"

    def __init__(self, base: str, translation: str = "web"):
        super().__init__(base)
        self.translation = translation

    @classmethod
    def build(cls, parsed: urllib.parse.ParseResult) -> "BibleProvider":
        parts = [part for part in parsed.path.split("/") if part]
        translation = parts[-1] if len(parts) >= 2 and parts[-2] == "data" else "web"
        scheme = parsed.scheme or "https"
        base = f"{scheme}://{parsed.netloc}/data"
        return cls(base=base, translation=translation)

    def list_books(self) -> list[Book]:
        data = self._get_json(f"{self.base}/{self.translation}")
        return [Book(b["id"], b["name"]) for b in data["books"]]

    def list_chapters(self, book_id: str) -> list[str]:
        data = self._get_json(f"{self.base}/{self.translation}/{book_id}")
        return [str(c["chapter"]) for c in data["chapters"]]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = self._get_json(f"{self.base}/{self.translation}/{book_id}/{chapter}")
        return [
            Passage(f"{chapter}:{v['verse']}", v["text"].strip())
            for v in data["verses"]
        ]

# Islão - https://api.alquran.cloud/v1 (sem chave)
# Edições: en.sahih, pt.elhayek, ar.alafasy ...
class QuranProvider(HttpProvider):
    """Provedor para o Alcorão via AlQuran Cloud."""

    api_hosts = ("alquran.cloud",)
    name = "Qur'an (AlQuran Cloud)"
    docs = "https://alquran.cloud/api"

    def __init__(self, base: str, edition: str = "en.sahih"):
        super().__init__(base)
        self.edition = edition

    def list_books(self) -> list[Book]:
        return [Book("quran", "Qur'an")]

    def list_chapters(self, book_id: str) -> list[str]:
        data = self._get_json(f"{self.base}/surah")["data"]
        return [str(s["number"]) for s in data]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = self._get_json(f"{self.base}/surah/{chapter}/{self.edition}")["data"]
        return [
            Passage(f"{chapter}:{a['numberInSurah']}", a["text"].strip())
            for a in data["ayahs"]
        ]

# Hinduísmo (Bhagavad Gita) - https://vedicscriptures.github.io (sem chave)
class GitaProvider(HttpProvider):
    """Provedor para o Bhagavad Gita via vedicscriptures."""

    api_hosts = ("vedicscriptures.github.io",)
    name = "Bhagavad Gita (vedicscriptures)"
    docs = "https://vedicscriptures.github.io/"

    def list_books(self) -> list[Book]:
        return [Book("gita", "Bhagavad Gita")]

    def _chapters(self) -> list[dict[str, Any]]:
        data = self._get_json(f"{self.base}/chapters")
        return data if isinstance(data, list) else []

    def list_chapters(self, book_id: str) -> list[str]:
        return [str(c["chapter_number"]) for c in self._chapters()]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        count = next(
            (
                c["verses_count"]
                for c in self._chapters()
                if str(c["chapter_number"]) == str(chapter)
            ),
            None,
        )
        if count is None:
            raise ProviderError(f"Chapter not found: {chapter}")

        def one(verse: int) -> Passage:
            data = self._get_json(f"{self.base}/slok/{chapter}/{verse}")
            en = data.get("siva") or data.get("purohit") or data.get("tej") or {}
            # Esta vista apresenta só a tradução inglesa, não o verso original.
            text = en.get("et") or ""
            return Passage(f"{chapter}:{verse}", str(text).strip())

        with ThreadPoolExecutor(max_workers=8) as executor:
            return list(executor.map(one, range(1, int(count) + 1)))

# Judaísmo - Sefaria (sem chave)
class SefariaProvider(HttpProvider):
    """Provedor para a Tanakh via API do Sefaria."""

    api_hosts = ("sefaria.org",)
    name = "Sefaria (Tanakh, Talmud, ...)"
    docs = "https://developers.sefaria.org/reference/getting-started"

    TANAKH = [
        "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
        "Joshua", "Judges", "I Samuel", "II Samuel", "I Kings", "II Kings",
        "Isaiah", "Jeremiah", "Ezekiel", "Hosea", "Joel", "Amos", "Obadiah",
        "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai",
        "Zechariah", "Malachi", "Psalms", "Proverbs", "Job", "Song of Songs",
        "Ruth", "Lamentations", "Ecclesiastes", "Esther", "Daniel", "Ezra",
        "Nehemiah", "I Chronicles", "II Chronicles",
    ]

    def __init__(self, base: str, lang: str = "english"):
        super().__init__(base)
        self.lang = lang

    def list_books(self) -> list[Book]:
        return [Book(title, title) for title in self.TANAKH]

    def list_chapters(self, book_id: str) -> list[str]:
        index = self._get_json(f"{self.base}/index/{book_id}")
        schema = index.get("schema") if isinstance(index, dict) else None
        lengths = (schema or {}).get("lengths") or []
        if not lengths:
            raise ProviderError(f"No chapter information for book: {book_id}")
        first = lengths[0]
        try:
            count = len(first) if isinstance(first, list) else int(first)
        except (TypeError, ValueError) as err:
            raise ProviderError(f"Invalid chapter information for book: {book_id}") from err
        return [str(i) for i in range(1, count + 1)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = self._get_json(
            f"{self.base}/v3/texts/{book_id}.{chapter}", version=self.lang
        )
        versions = data.get("versions") or []
        if not versions:
            return []
        text = versions[0].get("text")
        if isinstance(text, str):
            text = [text]
        if not isinstance(text, list):
            return []
        return [
            Passage(
                f"{chapter}:{i}",
                strip_html(t if isinstance(t, str) else str(t)),
            )
            for i, t in enumerate(text, 1)
        ]

# Sikhismo - BaniDB
# Cada "capítulo" é um Ang (página) do Guru Granth Sahib: 1..1430
class BaniDBProvider(HttpProvider):
    """Provedor para o Guru Granth Sahib via BaniDB."""

    api_hosts = ("banidb.com",)
    name = "Guru Granth Sahib (BaniDB)"
    docs = "https://github.com/KhalisFoundation/BaniDB-API"

    def list_books(self) -> list[Book]:
        return [Book("G", "Sri Guru Granth Sahib Ji")]

    def list_chapters(self, book_id: str) -> list[str]:
        return [str(i) for i in range(1, 1431)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = self._get_json(f"{self.base}/angs/{chapter}/{book_id}")
        out: list[Passage] = []
        for i, line in enumerate(data.get("page", []), 1):
            # A API inclui o verso original e a tradução; mostramos só a versão inglesa.
            translation = ((line.get("translation") or {}).get("en") or {}).get(
                "bdb", ""
            )
            out.append(Passage(f"Ang {chapter}.{i}", str(translation).strip()))
        return out

# Budismo - SuttaCentral
class SuttaCentralProvider(HttpProvider):
    """Provedor para o cânone Pali via SuttaCentral."""

    api_hosts = ("suttacentral.net",)
    name = "SuttaCentral (Pali Canon)"
    docs = "https://discourse.suttacentral.net/t/api-docs-get-suttaplex-information/25942"

    def __init__(self, base: str, author: str = "sujato", lang: str = "en"):
        super().__init__(base)
        self.author = author
        self.lang = lang

    def list_books(self) -> list[Book]:
        return [
            Book("dn", "Digha Nikaya"),
            Book("mn", "Majjhima Nikaya"),
            Book("sn", "Samyutta Nikaya"),
            Book("an", "Anguttara Nikaya"),
            Book("dhp", "Dhammapada"),
        ]

    def list_chapters(self, book_id: str) -> list[str]:
        # O suttaplex devolve a lista plana (inclui vaggas) em todos os livros;
        # filtramos só os suttas/capítulos folha.
        data = self._get_json(f"{self.base}/suttaplex/{book_id}", language=self.lang)
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = [data]
        else:
            items = []
        uids: list[str] = []
        for item in items:
            uid = item.get("uid", "")
            if not uid or uid == book_id:
                continue
            rest = uid[len(book_id):]
            # Folhas reais: sufixo numérico/range (dn1, sn1.1, an1.1-10, dhp1-20).
            # Exclui vaggas com nome (sn1-nalavagga, an1-cittapariyadanavagga, ...).
            if rest and rest[0].isdigit() and re.fullmatch(r"[0-9.\-]+", rest):
                uids.append(uid)
        # Remove contentores que têm subcapítulos (ex.: sn1 contém sn1.1).
        uid_set = set(uids)
        filtered = [
            uid for uid in uids
            if not any(other != uid and other.startswith(uid + ".") for other in uid_set)
        ]
        return filtered or uids

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = self._get_json(
            f"{self.base}/bilarasuttas/{chapter}/{self.author}", lang=self.lang
        )
        segment = data.get("translation_text") or {}
        return [Passage(key, str(value).strip()) for key, value in segment.items()]

# Fé Bahá'í - https://bahaiprayers.net/Developer
class BahaiProvider(HttpProvider):
    """Provedor para As Palavras Ocultas (Fé Bahá'í)."""

    api_hosts = ("bahaiprayers.net",)
    name = "Bahá'í (bahaiprayers.net)"
    docs = "https://bahaiprayers.net/Developer"

    def __init__(self, base: str, language_id: int = 1):
        super().__init__(base)
        # A API identifica por número as traduções; o ID 1 devolve inglês.
        self.language_id = language_id

    def list_books(self) -> list[Book]:
        return [Book("hidden-words", "The Hidden Words")]

    def list_chapters(self, book_id: str) -> list[str]:
        return ["all"]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = self._get_json(
            f"{self.base}/HiddensByLanguage", languageid=self.language_id
        )
        if not isinstance(data, list):
            raise ProviderError("Unexpected response from the Bahá'í text source.")
        passages: list[Passage] = []
        for index, item in enumerate(data, 1):
            if isinstance(item, dict):
                text = item.get("Text") or item.get("text")
                ref = str(item.get("Number") or item.get("Id") or index)
            else:
                text = item
                ref = str(index)
            if text is None:
                continue
            passages.append(Passage(ref, strip_html(str(text))))
        if not passages:
            raise ProviderError(f"No text available for chapter: {chapter}")
        return passages
