"""Unified interface for several sacred-text APIs.

Provides the ``Book`` and ``Passage`` models and the ``PROVIDERS`` mapping
for Christianity, Islam, Hinduism, Judaism, Sikhism, Confucianism, Taoism,
Buddhism, the Bahá'í Faith, Wikisource, Wikipedia, and Project Gutenberg.

It can also be run directly from the command line:
    python -m models.sacred_texts providers
    python -m models.sacred_texts books christianity
    python -m models.sacred_texts chapters christianity JHN
    python -m models.sacred_texts read christianity JHN 3
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from html import unescape
from html.parser import HTMLParser

try:
    import requests
except ImportError:  # pragma: no cover - fallback para biblioteca padrão
    requests = None  # type: ignore[assignment]

TIMEOUT = 20
USER_AGENT = "sacred-texts-client/0.1"

if requests is not None:
    _session = requests.Session()
    _session.headers["User-Agent"] = USER_AGENT
else:
    _session = None


def _get(url: str, **params):
    """Efetua um pedido HTTP GET e devolve o JSON descodificado."""
    clean_params = {k: v for k, v in params.items() if v is not None}
    if _session is not None:
        resp = _session.get(url, params=clean_params or None, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    if clean_params:
        query = urllib.parse.urlencode(clean_params)
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{query}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return json.loads(resp.read().decode(charset))


def _get_text(url: str) -> str:
    """Efetua um pedido HTTP GET e devolve o corpo em texto simples."""
    if _session is not None:
        resp = _session.get(url, timeout=TIMEOUT)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def _strip_html(text: str) -> str:
    """Remove etiquetas HTML simples de uma string."""
    return re.sub(r"<[^>]+>", "", text or "").strip()


class _MediaWikiHTMLParser(HTMLParser):
    """Extrai parágrafos legíveis do HTML renderizado pelo Wikisource."""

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

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_stack: list[bool] = []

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

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if any(self._skip_stack):
            return
        if tag == "br":
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if not self._skip_stack:
            return
        skip = self._skip_stack.pop()
        if skip or any(self._skip_stack):
            return
        if tag in self._BLOCK_TAGS:
            self._parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if not any(self._skip_stack):
            self._parts.append(data)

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


@dataclass
class Book:
    """Representa um livro ou coleção dentro de um provedor."""

    id: str
    title: str


@dataclass
class Passage:
    """Representa uma passagem/versículo de um capítulo."""

    ref: str
    text: str


class Provider:
    """Interface comum para todos os provedores de textos sagrados."""

    name = ""
    docs = ""

    def list_books(self) -> list[Book]:
        """Devolve a lista de livros disponíveis."""
        raise NotImplementedError

    def list_chapters(self, book_id: str) -> list[str]:
        """Devolve a lista de identificadores de capítulos de um livro."""
        raise NotImplementedError

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        """Devolve as passagens de um capítulo."""
        raise NotImplementedError


# --------------------------------------------------------------------------
# Cristianismo / Rastafari - https://bible-api.com (sem chave)
# Traduções: "web", "kjv", "almeida" (português), ...
# --------------------------------------------------------------------------
class BibleProvider(Provider):
    """Provedor para a Bíblia via bible-api.com."""

    name = "Bible (bible-api.com)"
    docs = "https://bible-api.com/"
    base = "https://bible-api.com/data"

    def __init__(self, translation: str = "web"):
        self.translation = translation

    @lru_cache(maxsize=None)
    def list_books(self) -> list[Book]:
        data = _get(f"{self.base}/{self.translation}")
        return [Book(b["id"], b["name"]) for b in data["books"]]

    @lru_cache(maxsize=None)
    def list_chapters(self, book_id: str) -> list[str]:
        data = _get(f"{self.base}/{self.translation}/{book_id}")
        return [str(c["chapter"]) for c in data["chapters"]]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = _get(f"{self.base}/{self.translation}/{book_id}/{chapter}")
        return [
            Passage(f"{chapter}:{v['verse']}", v["text"].strip())
            for v in data["verses"]
        ]


# --------------------------------------------------------------------------
# Islão - https://api.alquran.cloud/v1 (sem chave)
# Edições: en.sahih, pt.elhayek, ar.alafasy ...
# --------------------------------------------------------------------------
class QuranProvider(Provider):
    """Provedor para o Alcorão via AlQuran Cloud."""

    name = "Qur'an (AlQuran Cloud)"
    docs = "https://alquran.cloud/api"
    base = "https://api.alquran.cloud/v1"

    def __init__(self, edition: str = "en.sahih"):
        self.edition = edition

    def list_books(self) -> list[Book]:
        return [Book("quran", "Qur'an")]

    @lru_cache(maxsize=None)
    def list_chapters(self, book_id: str = "quran") -> list[str]:
        data = _get(f"{self.base}/surah")["data"]
        return [str(s["number"]) for s in data]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = _get(f"{self.base}/surah/{chapter}/{self.edition}")["data"]
        return [
            Passage(f"{chapter}:{a['numberInSurah']}", a["text"])
            for a in data["ayahs"]
        ]


# --------------------------------------------------------------------------
# Hinduísmo (Bhagavad Gita) - https://vedicscriptures.github.io (sem chave)
# --------------------------------------------------------------------------
class GitaProvider(Provider):
    """Provedor para o Bhagavad Gita via vedicscriptures."""

    name = "Bhagavad Gita (vedicscriptures)"
    docs = "https://vedicscriptures.github.io/"
    base = "https://vedicscriptures.github.io"

    def list_books(self) -> list[Book]:
        return [Book("gita", "Bhagavad Gita")]

    @lru_cache(maxsize=None)
    def _chapters(self):
        return _get(f"{self.base}/chapters")

    def list_chapters(self, book_id: str = "gita") -> list[str]:
        return [str(c["chapter_number"]) for c in self._chapters()]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        count = next(
            c["verses_count"]
            for c in self._chapters()
            if str(c["chapter_number"]) == str(chapter)
        )

        def one(verse: int) -> Passage:
            d = _get(f"{self.base}/slok/{chapter}/{verse}")
            en = d.get("siva") or d.get("purohit") or d.get("tej") or {}
            # Esta vista apresenta só a tradução inglesa, não o verso original.
            text = en.get("et") or ""
            return Passage(f"{chapter}:{verse}", text.strip())

        with ThreadPoolExecutor(max_workers=8) as ex:
            return list(ex.map(one, range(1, int(count) + 1)))


# --------------------------------------------------------------------------
# Judaísmo - Sefaria (sem chave)
# --------------------------------------------------------------------------
class SefariaProvider(Provider):
    """Provedor para a Tanakh via API do Sefaria."""

    name = "Sefaria (Tanakh, Talmud, ...)"
    docs = "https://developers.sefaria.org/reference/getting-started"
    base = "https://www.sefaria.org/api"

    TANAKH = [
        "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
        "Joshua", "Judges", "I Samuel", "II Samuel", "I Kings", "II Kings",
        "Isaiah", "Jeremiah", "Ezekiel", "Hosea", "Joel", "Amos", "Obadiah",
        "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai",
        "Zechariah", "Malachi", "Psalms", "Proverbs", "Job", "Song of Songs",
        "Ruth", "Lamentations", "Ecclesiastes", "Esther", "Daniel", "Ezra",
        "Nehemiah", "I Chronicles", "II Chronicles",
    ]

    def __init__(self, lang: str = "english"):
        self.lang = lang

    def list_books(self) -> list[Book]:
        return [Book(t, t) for t in self.TANAKH]

    @lru_cache(maxsize=None)
    def list_chapters(self, book_id: str) -> list[str]:
        idx = _get(f"{self.base}/index/{book_id}")
        lengths = idx["schema"]["lengths"]
        return [str(i) for i in range(1, int(lengths[0]) + 1)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = _get(f"{self.base}/v3/texts/{book_id}.{chapter}", version=self.lang)
        versions = data.get("versions") or []
        if not versions:
            return []
        text = versions[0]["text"]
        if isinstance(text, str):
            text = [text]
        return [
            Passage(f"{chapter}:{i}", _strip_html(t))
            for i, t in enumerate(text, 1)
        ]


# --------------------------------------------------------------------------
# Sikhismo - BaniDB
# Cada "capítulo" é um Ang (página) do Guru Granth Sahib: 1..1430
# --------------------------------------------------------------------------
class BaniDBProvider(Provider):
    """Provedor para o Guru Granth Sahib via BaniDB."""

    name = "Guru Granth Sahib (BaniDB)"
    docs = "https://github.com/KhalisFoundation/BaniDB-API"
    base = "https://api.banidb.com/v2"

    def list_books(self) -> list[Book]:
        return [Book("G", "Sri Guru Granth Sahib Ji")]

    def list_chapters(self, book_id: str = "G") -> list[str]:
        return [str(i) for i in range(1, 1431)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = _get(f"{self.base}/angs/{chapter}/{book_id}")
        out = []
        for i, line in enumerate(data.get("page", []), 1):
            # A API inclui o verso original e a tradução; mostramos só a versão inglesa.
            tr = ((line.get("translation") or {}).get("en") or {}).get("bdb", "")
            out.append(Passage(f"Ang {chapter}.{i}", tr.strip()))
        return out


# --------------------------------------------------------------------------
# Confucionismo / Taoismo - textos via Project Gutenberg (fallback sem auth)
# A API do Chinese Text Project (ctext.org) passou a exigir autenticação,
# pelo que usamos edições em texto simples do Project Gutenberg.
# --------------------------------------------------------------------------
class CTextProvider(Provider):
    """Provedor para textos confucionistas/taoistas (Gutenberg)."""

    name = "Chinese texts (Gutenberg)"
    docs = "https://www.gutenberg.org/"
    base = "https://api.ctext.org"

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

    def __init__(self, apikey: str | None = None, book_id: str | None = None):
        self.apikey = apikey
        self.book_id = book_id if book_id in self._BOOKS else None

    def list_books(self) -> list[Book]:
        if self.book_id:
            meta = self._BOOKS[self.book_id]
            return [Book(self.book_id, meta["title"])]
        return [Book(bid, meta["title"]) for bid, meta in self._BOOKS.items()]

    @lru_cache(maxsize=8)
    def _parsed(self, book_id: str) -> list[tuple[str, str]]:
        """Devolve [(nome_capitulo, texto)] extraídos do texto Gutenberg."""
        meta = self._BOOKS.get(book_id)
        if not meta:
            raise RuntimeError(f"Unknown book: {book_id}")
        text = _get_text(meta["url"])
        if book_id == "dao-de-jing":
            return self._parse_dao_de_jing(text)
        return self._parse_analects(text)

    @staticmethod
    def _parse_dao_de_jing(text: str) -> list[tuple[str, str]]:
        # Remove cabeçalho/rodapé Gutenberg.
        text = re.split(r"\*\*\*\s*START OF[^\n]*\*\*\*", text, maxsplit=1)[-1]
        text = re.split(r"\*\*\*\s*END OF[^\n]*\*\*\*", text, maxsplit=1)[0]
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        lines = text.split("\n")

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
        text = re.split(r"\*\*\*\s*START OF[^\n]*\*\*\*", text, maxsplit=1)[-1]
        text = re.split(r"\*\*\*\s*END OF[^\n]*\*\*\*", text, maxsplit=1)[0]
        text = text.replace("\r\n", "\n").replace("\r", "\n")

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

    @staticmethod
    def _split_passages(body: str) -> list[tuple[str, str]]:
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
            for idx, match in enumerate(markers):
                start = match.end()
                end = markers[idx + 1].start() if idx + 1 < len(markers) else len(body)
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
            raise RuntimeError(f"Chapter not found: {chapter}")

        passages: list[Passage] = []
        for name, body in matches:
            passages.extend(
                Passage(f"{name} ({ref})", text)
                for ref, text in self._split_passages(body)
            )
        return passages


# --------------------------------------------------------------------------
# Budismo - SuttaCentral
# --------------------------------------------------------------------------
class SuttaCentralProvider(Provider):
    """Provedor para o cânone Pali via SuttaCentral."""

    name = "SuttaCentral (Pali Canon)"
    docs = "https://discourse.suttacentral.net/t/api-docs-get-suttaplex-information/25942"
    base = "https://suttacentral.net/api"

    def __init__(self, author: str = "sujato", lang: str = "en"):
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
        # /menu/{book_id} devolve ramos sem os filhos embutidos; o suttaplex
        # devolve a lista plana (inclui vaggas) e filtramos só os suttas/capítulos.
        data = _get(f"{self.base}/suttaplex/{book_id}", language=self.lang)
        items = data if isinstance(data, list) else [data]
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
        if uids:
            # Remove contentores que têm subcapítulos (ex.: sn1 contém sn1.1).
            uid_set = set(uids)
            filtered = [
                uid for uid in uids
                if not any(o != uid and o.startswith(uid + ".") for o in uid_set)
            ]
            return filtered or uids

        # Fallback: tenta percorrer o menu recursivamente (estrutura antiga).
        menu = _get(f"{self.base}/menu/{book_id}")
        items = menu if isinstance(menu, list) else [menu]

        def walk(node):
            for ch in node.get("children", []) or []:
                if ch.get("node_type") == "leaf":
                    uids.append(ch["uid"])
                else:
                    walk(ch)

        for n in items:
            walk(n)
        return uids

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        d = _get(f"{self.base}/bilarasuttas/{chapter}/{self.author}", lang=self.lang)
        seg = d.get("translation_text") or {}
        return [Passage(k, v.strip()) for k, v in seg.items()]


# --------------------------------------------------------------------------
# Fé Bahá'í - https://bahaiprayers.net/Developer
# --------------------------------------------------------------------------
class BahaiProvider(Provider):
    """Provedor para As Palavras Ocultas (Fé Bahá'í)."""

    name = "Bahá'í (bahaiprayers.net)"
    docs = "https://bahaiprayers.net/Developer"
    base = "https://bahaiprayers.net/api/prayer"

    def __init__(self, language_id: int = 1):
        # A API identifica por número as traduções; o ID 1 devolve inglês.
        self.language_id = language_id

    def list_books(self) -> list[Book]:
        return [Book("hidden-words", "The Hidden Words")]

    def list_chapters(self, book_id: str) -> list[str]:
        return ["all"]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        data = _get(f"{self.base}/HiddensByLanguage", languageid=self.language_id)
        if isinstance(data, list):
            passages: list[Passage] = []
            for idx, item in enumerate(data, 1):
                if isinstance(item, dict):
                    text = item.get("Text") or item.get("text") or str(item)
                    ref = str(item.get("Number") or item.get("Id") or idx)
                    passages.append(Passage(ref, _strip_html(str(text))))
                else:
                    passages.append(Passage(str(idx), _strip_html(str(item))))
            if passages:
                return passages
        return [Passage("hidden-words", str(data))]


# --------------------------------------------------------------------------
# Religiões étnicas e indígenas - Wikisource (MediaWiki API, sem chave)
# --------------------------------------------------------------------------
class WikisourceProvider(Provider):
    """Provedor para textos de tradições com pouco conteúdo via Wikisource."""

    name = "Wikisource (MediaWiki API)"
    docs = "https://www.mediawiki.org/wiki/API:Main_page"
    base = "https://en.wikisource.org/w/api.php"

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
        book_id: str | None = None,
        collection: str | None = "indigenous",
    ):
        self.collection = (
            collection if collection in self._COLLECTIONS else "indigenous"
        )
        self._books = self._COLLECTIONS[self.collection]
        self.book_id = book_id if book_id in self._books else None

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

    @lru_cache(maxsize=16)
    def _subpages(self, page: str) -> tuple[str, ...]:
        prefix = f"{page}/"
        data = _get(
            self.base,
            action="query",
            list="allpages",
            apprefix=prefix,
            aplimit="max",
            format="json",
            formatversion="2",
        )
        pages = data.get("query", {}).get("allpages", [])
        names = [
            item["title"][len(prefix):]
            for item in pages
            if item.get("title", "").startswith(prefix)
        ]
        return tuple(sorted(names, key=self._chapter_key))

    @lru_cache(maxsize=8)
    def list_chapters(self, book_id: str) -> list[str]:
        meta = self._books.get(book_id)
        if not meta:
            raise RuntimeError(f"Unknown book: {book_id}")
        subpages = [
            name
            for name in self._subpages(meta["page"])
            if name.casefold() not in self._SKIP_SUFFIXES
        ]
        return subpages if subpages else ["Full text"]

    @lru_cache(maxsize=32)
    def _chapter_html(self, page: str) -> str:
        data = _get(
            self.base,
            action="parse",
            page=page,
            prop="text",
            format="json",
            formatversion="2",
            redirects="1",
        )
        if "error" in data:
            raise RuntimeError(data["error"].get("info", "Wikisource error"))
        return data.get("parse", {}).get("text", "")

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        meta = self._books.get(book_id)
        if not meta:
            raise RuntimeError(f"Unknown book: {book_id}")
        page = meta["page"] if chapter == "Full text" else f"{meta['page']}/{chapter}"

        parser = _MediaWikiHTMLParser()
        parser.feed(self._chapter_html(page))
        paragraphs = parser.paragraphs()
        if not paragraphs:
            raise RuntimeError(f"No text available for chapter: {chapter}")
        return [
            Passage(f"{chapter} ({index})", text)
            for index, text in enumerate(paragraphs, 1)
        ]


# --------------------------------------------------------------------------
# Tradições sem textos públicos acessíveis - Wikipédia (MediaWiki API)
# --------------------------------------------------------------------------
class WikipediaProvider(Provider):
    """Provedor de panoramas enciclopédicos para tradições sem texto público."""

    name = "Wikipedia (overview)"
    docs = "https://www.mediawiki.org/wiki/API:Main_page"
    base = "https://en.wikipedia.org/w/api.php"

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

    def __init__(self, collection: str | None = None):
        self.collection = (
            collection if collection in self._COLLECTIONS else None
        )

    def _meta(self, book_id: str) -> dict[str, str]:
        key = self.collection or book_id
        meta = self._COLLECTIONS.get(key)
        if not meta:
            raise RuntimeError(f"Unknown book: {book_id}")
        return meta

    def list_books(self) -> list[Book]:
        if self.collection:
            meta = self._COLLECTIONS[self.collection]
            return [Book(self.collection, meta["title"])]
        return [
            Book(collection, meta["title"])
            for collection, meta in self._COLLECTIONS.items()
        ]

    @lru_cache(maxsize=16)
    def _sections(self, page: str) -> tuple[tuple[str, str], ...]:
        data = _get(
            self.base,
            action="parse",
            page=page,
            prop="sections",
            format="json",
            formatversion="2",
            redirects="1",
        )
        if "error" in data:
            raise RuntimeError(data["error"].get("info", "Wikipedia error"))
        sections: list[tuple[str, str]] = []
        for section in data.get("parse", {}).get("sections", []):
            line = unescape(_strip_html(section.get("line", ""))).strip()
            index = str(section.get("index", ""))
            if (
                not line
                or not index
                or line.casefold() in self._SKIP_SECTIONS
            ):
                continue
            sections.append((index, line))
        return tuple(sections)

    @lru_cache(maxsize=8)
    def list_chapters(self, book_id: str) -> list[str]:
        meta = self._meta(book_id)
        sections = self._sections(meta["page"])
        return [line for _, line in sections] if sections else ["Overview"]

    @lru_cache(maxsize=32)
    def _page_html(self, page: str, section: str | None) -> str:
        params = {
            "action": "parse",
            "page": page,
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
        }
        if section is not None:
            params["section"] = section
        data = _get(self.base, **params)
        if "error" in data:
            raise RuntimeError(data["error"].get("info", "Wikipedia error"))
        return data.get("parse", {}).get("text", "")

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
                raise RuntimeError(f"Chapter not found: {chapter}")

        parser = _MediaWikiHTMLParser()
        parser.feed(self._page_html(meta["page"], section))
        paragraphs = parser.paragraphs()
        if paragraphs and paragraphs[0].casefold() == title.casefold():
            paragraphs = paragraphs[1:]
        if not paragraphs:
            raise RuntimeError(f"No text available for chapter: {chapter}")
        return [
            Passage(f"{title} ({index})", text)
            for index, text in enumerate(paragraphs, 1)
        ]


# --------------------------------------------------------------------------
# Genérico - Project Gutenberg via Gutendex
# --------------------------------------------------------------------------
class GutenbergProvider(Provider):
    """Provedor genérico através do Project Gutenberg (Gutendex)."""

    name = "Project Gutenberg (Gutendex)"
    docs = "https://gutendex.com/"
    base = "https://gutendex.com/books"

    # Sugestões por tradição (usadas quando a pesquisa do Gutendex falha/é lenta).
    CURATED: dict[str, list[Book]] = {
        "spiritism": [
            Book("216", "Tao Teh King (reference text)"),
        ],
        "shinto": [
            Book("216", "Tao Teh King (reference text)"),
        ],
        "zoroastrianism": [
            Book("216", "Tao Teh King (reference text)"),
        ],
    }

    def __init__(self, page_chars: int = 3000, curated_key: str | None = None):
        self.page_chars = page_chars
        self.curated_key = curated_key

    def search(self, query: str, languages: str | None = None) -> list[Book]:
        params = {"search": query}
        if languages:
            params["languages"] = languages
        data = _get(self.base, **params)
        return [Book(str(b["id"]), b["title"]) for b in data["results"]]

    def list_books(self) -> list[Book]:
        if self.curated_key and self.curated_key in self.CURATED:
            return list(self.CURATED[self.curated_key])
        try:
            books = self.search("sacred", languages="en")
            if books:
                return books
        except Exception:
            pass
        # Fallback estável para não deixar o ecrã em erro quando o Gutendex falha.
        return [
            Book("216", "The Tao Teh King (Lao-Tze)"),
            Book("3330", "The Analects of Confucius"),
        ]

    @lru_cache(maxsize=16)
    def _text(self, book_id: str) -> str:
        # Tenta primeiro o endpoint direto de ficheiros do Gutenberg (mais estável).
        direct_urls = [
            f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt",
            f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt",
            f"https://www.gutenberg.org/files/{book_id}/{book_id}.txt",
        ]
        for url in direct_urls:
            try:
                text = _get_text(url)
                if text.strip():
                    return text
            except Exception:
                continue

        meta = _get(f"{self.base}/{book_id}")
        fmts = meta.get("formats", {})
        url = next((u for m, u in fmts.items() if m.startswith("text/plain")), None)
        if not url:
            raise RuntimeError("This book has no plain-text version.")
        return _get_text(url)

    def list_chapters(self, book_id: str) -> list[str]:
        n = -(-len(self._text(book_id)) // self.page_chars)
        return [str(i) for i in range(1, n + 1)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        i = int(chapter) - 1
        chunk = self._text(book_id)[i * self.page_chars:(i + 1) * self.page_chars]
        return [Passage(f"p.{chapter}", chunk.strip())]


PROVIDERS: dict[str, Provider] = {
    "christianity": BibleProvider("web"),
    "rastafari": BibleProvider("kjv"),
    "islam": QuranProvider(),
    "hinduism": GitaProvider(),
    "judaism": SefariaProvider(),
    "sikhism": BaniDBProvider(),
    "confucianism": CTextProvider(),
    "taoism": CTextProvider(),
    "buddhism": SuttaCentralProvider(),
    "bahai": BahaiProvider(),
    "indigenous": WikisourceProvider(),
    "jainism": WikisourceProvider(collection="jainism"),
    "cao-dai": WikipediaProvider(collection="cao-dai"),
    "tenrikyo": WikipediaProvider(collection="tenrikyo"),
    "cheondoism": WikipediaProvider(collection="cheondoism"),
    "yiguandao": WikipediaProvider(collection="yiguandao"),
    "gutenberg": GutenbergProvider(),
}

# Liga os ids de religions.json à chave mais próxima em PROVIDERS.
RELIGION_PROVIDER_MAP: dict[int, str] = {
    1: "christianity",
    2: "islam",
    3: "hinduism",
    4: "buddhism",
    6: "indigenous",
    7: "sikhism",
    8: "judaism",
    9: "gutenberg",
    10: "bahai",
    11: "jainism",
    12: "gutenberg",
    13: "cao-dai",
    14: "tenrikyo",
    15: "gutenberg",
    16: "rastafari",
    17: "taoism",
    18: "confucianism",
    19: "cheondoism",
    20: "yiguandao",
}


def provider_for_religion(religion_id: int | None) -> str | None:
    """Devolve a chave de ``PROVIDERS`` associada ao id da religião."""
    if religion_id is None:
        return None
    return RELIGION_PROVIDER_MAP.get(religion_id)


@lru_cache(maxsize=None)
def provider_from_api_url(api_url: str) -> Provider | None:
    """Devolve o provedor correspondente à URL da flag ``book`` em religions.json."""
    url = (api_url or "").strip().rstrip("/")
    if not url:
        return None

    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()

    if "bible-api.com" in host:
        parts = [part for part in parsed.path.split("/") if part]
        translation = (
            parts[-1] if len(parts) >= 2 and parts[-2] == "data" else "web"
        )
        provider = BibleProvider(translation)
        if "/data/" in url:
            provider.base = url.rsplit("/", 1)[0]
        return provider

    host_map: tuple[tuple[str, type[Provider]], ...] = (
        ("alquran.cloud", QuranProvider),
        ("vedicscriptures.github.io", GitaProvider),
        ("sefaria.org", SefariaProvider),
        ("banidb.com", BaniDBProvider),
        ("ctext.org", CTextProvider),
        ("suttacentral.net", SuttaCentralProvider),
        ("bahaiprayers.net", BahaiProvider),
        ("wikisource.org", WikisourceProvider),
        ("wikipedia.org", WikipediaProvider),
        ("gutendex.com", GutenbergProvider),
    )
    query = urllib.parse.parse_qs(parsed.query)
    collection = (query.get("collection") or [None])[0]
    scheme = parsed.scheme or "https"

    for domain, cls in host_map:
        if domain in host:
            if cls is CTextProvider:
                # A URL pode indicar o livro (ex.: /analects, /dao-de-jing)
                # para cada tradição mostrar apenas o seu texto principal.
                parts = [part for part in parsed.path.split("/") if part]
                provider = CTextProvider(book_id=parts[-1] if parts else None)
                provider.base = url
            elif cls is WikisourceProvider:
                parts = [part for part in parsed.path.split("/") if part]
                provider = WikisourceProvider(collection=collection)
                if len(parts) >= 2 and parts[0] == "wiki":
                    # Aceita também URLs de páginas (ex.: /wiki/The_Myths...).
                    title = urllib.parse.unquote(parts[1]).replace("_", " ")
                    match = next(
                        (
                            (coll, book_id)
                            for coll, books in provider._COLLECTIONS.items()
                            for book_id, meta in books.items()
                            if meta["page"].casefold() == title.casefold()
                        ),
                        None,
                    )
                    if match:
                        provider = WikisourceProvider(
                            book_id=match[1], collection=match[0]
                        )
                provider.base = f"{scheme}://{host}/w/api.php"
            elif cls is WikipediaProvider:
                provider = WikipediaProvider(collection=collection)
                provider.base = f"{scheme}://{host}/w/api.php"
            else:
                provider = cls()
                provider.base = url
            return provider
    return None


def _cli(argv: list[str]) -> int:
    if not argv or argv[0] == "providers":
        for k, p in PROVIDERS.items():
            print(f"{k:14} {p.name}  ({p.docs})")
        return 0
    cmd, key, *rest = argv
    p = PROVIDERS[key]
    if cmd == "books":
        for b in p.list_books():
            print(f"{b.id}\t{b.title}")
    elif cmd == "chapters":
        print(" ".join(p.list_chapters(rest[0])))
    elif cmd == "read":
        for ps in p.get_chapter(rest[0], rest[1]):
            print(f"[{ps.ref}] {ps.text}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
