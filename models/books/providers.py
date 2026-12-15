"""Provedores de textos sagrados baseados em APIs JSON.

Inclui Bíblia, Alcorão, Bhagavad Gita, Sefaria, BaniDB, SuttaCentral e
a Fé Bahá'í. Cada classe declara os hosts que sabe tratar e constrói-se
a partir do URL da flag ``book`` em ``religions.json``.
"""

from __future__ import annotations

import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from models.books.base import Book, Passage, ProviderError
from models.books.html import strip_html
from models.books.http import HttpProvider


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
