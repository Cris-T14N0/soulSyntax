"""Cliente HTTP partilhado pelos provedores de textos sagrados.

Usa ``requests`` quando está instalado e cai para ``urllib`` da biblioteca
padrão caso contrário. A sessão é criada por thread para que os pedidos
paralelos (por exemplo, os versículos do Gita) não partilhem estado.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
from typing import Any

from models.books.base import Provider, ProviderError

try:
    import requests
except ImportError:  # pragma: no cover - fallback para biblioteca padrão
    requests = None  # type: ignore[assignment]

TIMEOUT = 20

# Wikimedia e Gutendex (Gutenberg) rejeitam pedidos com UA genérico (urllib ou requests).
USER_AGENT = "sacred-texts-client/0.1"

# Armazena uma sessão HTTP independente por thread.
_thread_local = threading.local()

# Cria ou reutiliza a sessão requests da thread atual.
def _session():
    """Devolve a sessão ``requests`` da thread atual (ou None)."""
    if requests is None:
        return None
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        _thread_local.session = session
    return session

# Base dos providers que obtêm dados por HTTP.
class HttpProvider(Provider):
    """Base dos provedores que comunicam por HTTP."""

    timeout: float = TIMEOUT

    def __init__(self, base: str):
        self.base = (base or "").rstrip("/")

    # Resolve caminhos relativos contra a base ou mantém URLs absolutos.
    def _url(self, path_or_url: str) -> str:
        if path_or_url.startswith(("http://", "https://")):
            return path_or_url
        return f"{self.base}/{path_or_url.lstrip('/')}"

    # GET JSON com erros normalizados em ProviderError.
    def _get_json(self, path_or_url: str, **params: Any) -> Any:
        """Efetua um GET e devolve o JSON descodificado."""
        clean_params = {key: value for key, value in params.items() if value is not None}
        url = self._url(path_or_url)
        try:
            return self._fetch_json(url, clean_params)
        except Exception as err:
            raise ProviderError("Could not reach the text source.") from err

    # Usa requests se existir; senão recorre a urllib.
    def _fetch_json(self, url: str, params: dict[str, Any]) -> Any:
        session = _session()
        if session is not None:
            resp = session.get(url, params=params or None, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()

        full_url = url
        if params:
            query = urllib.parse.urlencode(params)
            separator = "&" if "?" in full_url else "?"
            full_url = f"{full_url}{separator}{query}"
        req = urllib.request.Request(full_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return json.loads(resp.read().decode(charset))

    # GET de texto com encoding detetado e erros normalizados.
    def _get_text(self, path_or_url: str) -> str:
        """Efetua um GET e devolve o corpo em texto simples."""
        url = self._url(path_or_url)
        try:
            session = _session()
            if session is not None:
                resp = session.get(url, timeout=self.timeout)
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or "utf-8"
                return resp.text

            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                return resp.read().decode(charset, errors="replace")
        except Exception as err:
            raise ProviderError("Could not reach the text source.") from err
