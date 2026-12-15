"""Provedores de texto simples do Project Gutenberg.

Agrupa os utilitários de remoção do cabeçalho/rodapé Gutenberg e de
divisão em passagens, reutilizados pelo CTextProvider (textos chineses)
e pelo GutenbergProvider (pesquisa via Gutendex).
"""

from __future__ import annotations

import re
import urllib.parse
from collections import OrderedDict

from models.books.base import Book, Passage, ProviderError
from models.books.http import HttpProvider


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
