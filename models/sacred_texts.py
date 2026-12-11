"""Interface unificada para várias APIs de textos sagrados.

Fornece os modelos ``Book`` e ``Passage`` e o dicionário ``PROVIDERS``
com os vários provedores suportados (Cristianismo, Islão, Hinduísmo,
Judaísmo, Sikhismo, Confucionismo, Taoismo, Budismo, Fé Bahá'í e
Project Gutenberg).

Também pode ser executado diretamente na linha de comandos:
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

    name = "Bíblia (bible-api.com)"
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

    name = "Alcorão (AlQuran Cloud)"
    docs = "https://alquran.cloud/api"
    base = "https://api.alquran.cloud/v1"

    def __init__(self, edition: str = "en.sahih"):
        self.edition = edition

    def list_books(self) -> list[Book]:
        return [Book("quran", "Al-Quran")]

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
            text = en.get("et") or en.get("ht") or ""
            return Passage(f"{chapter}:{verse}", f"{d.get('slok', '').strip()}\n{text}".strip())

        with ThreadPoolExecutor(max_workers=8) as ex:
            return list(ex.map(one, range(1, int(count) + 1)))


# --------------------------------------------------------------------------
# Judaísmo - Sefaria (sem chave)
# --------------------------------------------------------------------------
class SefariaProvider(Provider):
    """Provedor para a Tanakh via API do Sefaria."""

    name = "Sefaria (Tanakh, Talmude, ...)"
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
            verse = (line.get("verse") or {}).get("unicode", "")
            tr = ((line.get("translation") or {}).get("en") or {}).get("bdb", "")
            out.append(Passage(f"Ang {chapter}.{i}", f"{verse}\n{tr}".strip()))
        return out


# --------------------------------------------------------------------------
# Confucionismo / Taoismo - Chinese Text Project
# --------------------------------------------------------------------------
class CTextProvider(Provider):
    """Provedor para o Chinese Text Project (ctext.org)."""

    name = "Chinese Text Project (ctext.org)"
    docs = "https://ctext.org/tools/api"
    base = "https://api.ctext.org"

    ANALECTS = [
        "xue-er", "wei-zheng", "ba-yi", "li-ren", "gong-ye-chang",
        "yong-ye", "shu-er", "tai-bo", "zi-han", "xiang-dang",
        "xian-jin", "yan-yuan", "zi-lu", "xian-wen", "wei-ling-gong",
        "ji-shi", "yang-huo", "wei-zi", "zi-zhang", "yao-yue",
    ]

    def __init__(self, apikey: str | None = None):
        self.apikey = apikey

    def list_books(self) -> list[Book]:
        return [
            Book("analects", "Analectas (論語) - Confucionismo"),
            Book("dao-de-jing", "Dao De Jing (道德經) - Taoismo"),
        ]

    def list_chapters(self, book_id: str) -> list[str]:
        if book_id == "analects":
            return self.ANALECTS
        params = {"urn": f"ctp:{book_id}"}
        if self.apikey:
            params["apikey"] = self.apikey
        data = _get(f"{self.base}/gettext", **params)
        if "subsections" not in data:
            raise RuntimeError(
                f"ctext não devolveu capítulos (precisa de apikey?): {data}"
            )
        return [s.split("/")[-1] for s in data["subsections"]]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        params = {"urn": f"ctp:{book_id}/{chapter}"}
        if self.apikey:
            params["apikey"] = self.apikey
        data = _get(f"{self.base}/gettext", **params)
        return [
            Passage(f"{chapter}.{i}", t)
            for i, t in enumerate(data.get("fulltext", []), 1)
        ]


# --------------------------------------------------------------------------
# Budismo - SuttaCentral
# --------------------------------------------------------------------------
class SuttaCentralProvider(Provider):
    """Provedor para o cânone Pali via SuttaCentral."""

    name = "SuttaCentral (cânone Pali)"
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
        menu = _get(f"{self.base}/menu/{book_id}")
        items = menu if isinstance(menu, list) else [menu]
        uids: list[str] = []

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
        self.language_id = language_id

    def list_books(self) -> list[Book]:
        return [Book("hidden-words", "As Palavras Ocultas")]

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
# Genérico - Project Gutenberg via Gutendex
# --------------------------------------------------------------------------
class GutenbergProvider(Provider):
    """Provedor genérico através do Project Gutenberg (Gutendex)."""

    name = "Project Gutenberg (Gutendex)"
    docs = "https://gutendex.com/"
    base = "https://gutendex.com/books"

    def __init__(self, page_chars: int = 3000):
        self.page_chars = page_chars

    def search(self, query: str, languages: str | None = None) -> list[Book]:
        params = {"search": query}
        if languages:
            params["languages"] = languages
        data = _get(self.base, **params)
        return [Book(str(b["id"]), b["title"]) for b in data["results"]]

    def list_books(self) -> list[Book]:
        return self.search("sacred", languages="en")

    @lru_cache(maxsize=16)
    def _text(self, book_id: str) -> str:
        meta = _get(f"{self.base}/{book_id}")
        fmts = meta["formats"]
        url = next((u for m, u in fmts.items() if m.startswith("text/plain")), None)
        if not url:
            raise RuntimeError("Este livro não tem versão em texto simples.")
        return _get_text(url)

    def list_chapters(self, book_id: str) -> list[str]:
        n = -(-len(self._text(book_id)) // self.page_chars)
        return [str(i) for i in range(1, n + 1)]

    def get_chapter(self, book_id: str, chapter: str) -> list[Passage]:
        i = int(chapter) - 1
        chunk = self._text(book_id)[i * self.page_chars:(i + 1) * self.page_chars]
        return [Passage(f"p.{chapter}", chunk)]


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
    "gutenberg": GutenbergProvider(),
}

# Liga os ids de religions.json (1..20) à chave mais próxima em PROVIDERS.
RELIGION_PROVIDER_MAP: dict[int, str] = {
    1: "christianity",
    2: "islam",
    3: "hinduism",
    4: "buddhism",
    5: "confucianism",
    7: "sikhism",
    8: "judaism",
    9: "gutenberg",
    10: "bahai",
    12: "gutenberg",
    15: "gutenberg",
    16: "rastafari",
    17: "taoism",
    18: "confucianism",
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
        ("gutendex.com", GutenbergProvider),
    )
    for domain, cls in host_map:
        if domain in host:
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
