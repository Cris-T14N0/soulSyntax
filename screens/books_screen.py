"""Ecrã de livros e textos sagrados.

Apresenta as tradições de ``religions.json``, lê a URL da API associada
na flag ``book`` para cada religião e carrega livros, capítulos e
passagens em background com cache em memória.
"""

from collections import OrderedDict
from collections.abc import Callable
from typing import TypeVar

from rich.markup import escape
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Label, OptionList, Select, Static
from textual.widgets.option_list import Option
from textual.worker import get_current_worker

from models.religion import Religion
from models.sacred_texts import Book, Passage, Provider, provider_from_api_url

T = TypeVar("T")

# Limite de capítulos formatados mantidos em cache LRU.
_CHAPTER_CACHE_MAX = 64


def _format_passages(passages: list[Passage]) -> tuple[str, int]:
    """Formata e escapa passagens fora da thread principal da UI."""
    if not passages:
        return "Sem conteúdo disponível para este capítulo.", 0
    formatted = "\n\n".join(
        f"[b][{escape(ps.ref)}][/b] {escape(ps.text)}" for ps in passages
    )
    return formatted, len(passages)


class BooksScreen(Screen):
    """Ecrã que apresenta o catálogo e leitor de textos sagrados."""

    BINDINGS = [
        Binding("escape", "home", "Voltar"),
        Binding("f2", "prev_chapter", "Cap. anterior"),
        Binding("f3", "next_chapter", "Próx. cap."),
    ]

    def __init__(
        self,
        initial_religion_id: int | None = None,
        initial_book_id: str | None = None,
    ):
        super().__init__()
        self._initial_religion_id = initial_religion_id
        self._pending_book_id = initial_book_id
        self._recommended_religion_id: int | None = None
        self._current_religion_id: int | None = None
        self._current_book: Book | None = None
        self._current_chapters: list[str] = []
        self._current_chapter_idx: int | None = None
        self._loaded_chapter_key: tuple[str, str, str] | None = None
        self._books_by_id: dict[str, Book] = {}

        # Caches em memória indexadas pela URL da API (flag "book" do JSON).
        self._books_cache: dict[str, list[Book]] = {}
        self._chapters_cache: dict[tuple[str, str], list[str]] = {}
        self._passage_cache: OrderedDict[tuple[str, str, str], tuple[str, int]] = (
            OrderedDict()
        )

        # Contadores por grupo para descartar respostas obsoletas.
        self._req_ids: dict[str, int] = {"books": 0, "chapters": 0, "read": 0}

    def _recommended_religion(self) -> Religion | None:
        """Obtém a tradição mais compatível do utilizador autenticado."""
        user = getattr(self.app, "current_user", None)
        religion_id = getattr(user, "most_prone_religion", None) if user else None
        return Religion.get(religion_id) if religion_id else None

    def _show_recommended_books(self, religion: Religion, books: list[Book]) -> None:
        """Mostra sugestões de livros da religião mais compatível do utilizador."""
        suggestion = self.query_one("#books-suggestion", Label)
        box = self.query_one("#recommended-box")
        title = self.query_one("#recommended-title", Static)
        option_list = self.query_one("#recommended-list", OptionList)

        self._recommended_religion_id = religion.id
        suggestion.update(f"Sugestão do quiz: {religion.name_pt}")

        if not books:
            box.display = False
            option_list.clear_options()
            return

        title.update(f"Sugestões para {religion.name_pt}")
        option_list.clear_options()
        option_list.add_options([Option(book.title, id=book.id) for book in books])
        box.display = True

    def _resolve_provider(
        self, religion_id: int
    ) -> tuple[Religion | None, str, Provider | None]:
        """Lê ``religions.json`` para obter a API na flag ``book`` da religião."""
        religion = Religion.get(religion_id)
        if not religion:
            return None, "", None
        api_url = (religion.book or "").strip()
        if not api_url:
            return religion, "", None
        return religion, api_url, provider_from_api_url(api_url)

    def _fetch_recommended_books(self) -> None:
        """Carrega em background os livros da religião mais compatível do utilizador."""
        recommended = self._recommended_religion()
        if not recommended:
            return

        self._recommended_religion_id = recommended.id
        self.query_one("#books-suggestion", Label).update(
            f"Sugestão do quiz: {recommended.name_pt}"
        )

        _, api_url, provider = self._resolve_provider(recommended.id)
        if provider is None or not api_url:
            return

        cached = self._books_cache.get(api_url)
        if cached is not None:
            self._show_recommended_books(recommended, cached)
            return

        def worker() -> None:
            current_worker = get_current_worker()
            try:
                books = provider.list_books()
            except Exception:
                books = []
            if current_worker.is_cancelled:
                return
            self.app.call_from_thread(self._apply_recommended_books, recommended, api_url, books)

        self.run_worker(worker, thread=True, group="recommended")

    def _apply_recommended_books(
        self, recommended: Religion, api_url: str, books: list[Book]
    ) -> None:
        """Aplica as sugestões de livros se ainda corresponderem ao utilizador atual."""
        if not self.is_mounted:
            return
        user = getattr(self.app, "current_user", None)
        if not user or user.most_prone_religion != recommended.id:
            return
        if books:
            self._books_cache.setdefault(api_url, books)
        self._show_recommended_books(recommended, books)

    def compose(self) -> ComposeResult:
        """Constrói o layout com barra lateral de navegação e painel de leitura."""
        religions = Religion.all()
        options = [(item["name_pt"], item["id"]) for item in religions]
        valid_ids = {item["id"] for item in religions}

        recommended = self._recommended_religion()
        preferred_id = (
            self._initial_religion_id
            if self._initial_religion_id is not None
            else (recommended.id if recommended else None)
        )
        initial_id = preferred_id if preferred_id in valid_ids else None
        self._current_religion_id = initial_id
        self._recommended_religion_id = recommended.id if recommended else None

        select_kwargs: dict = {
            "prompt": "Escolher religião...",
            "id": "provider-select",
            "allow_blank": True,
        }
        if initial_id is not None:
            select_kwargs["value"] = initial_id

        suggestion_text = (
            f"Sugestão do quiz: {recommended.name_pt}" if recommended else ""
        )

        yield Header(show_clock=True)
        with Horizontal(id="books-container"):
            with Vertical(id="books-sidebar"):
                yield Static("Textos Sagrados", id="books-title")
                yield Label(suggestion_text, id="books-suggestion")
                with Vertical(id="recommended-box"):
                    yield Static("", id="recommended-title", classes="books-label")
                    yield OptionList(id="recommended-list", markup=False)
                yield Label("Religião / Tradição", classes="books-label")
                yield Select(options, **select_kwargs)
                yield Label("Livros", classes="books-label")
                yield OptionList(id="books-list", markup=False)
                yield Label("Capítulos", classes="books-label")
                yield OptionList(id="chapters-list", markup=False)
                yield Button("Voltar ao início", id="home", variant="primary")
            with Vertical(id="books-reader"):
                yield Label(
                    "Seleciona uma religião, um livro e um capítulo.",
                    id="reader-title",
                )
                yield Label("", id="reader-status")
                with VerticalScroll(id="reader-scroll"):
                    yield Static(
                        "Escolhe uma religião à esquerda para carregar os livros disponíveis.",
                        id="reader-text",
                    )
        yield Footer()

    def on_mount(self) -> None:
        """Guarda referências diretas aos widgets e carrega a religião inicial."""
        self._books_list = self.query_one("#books-list", OptionList)
        self._chapters_list = self.query_one("#chapters-list", OptionList)
        self._reader_title = self.query_one("#reader-title", Label)
        self._reader_status = self.query_one("#reader-status", Label)
        self._reader_text = self.query_one("#reader-text", Static)
        self._reader_scroll = self.query_one("#reader-scroll", VerticalScroll)
        self.query_one("#recommended-box").display = False

        self._fetch_recommended_books()

        if self._current_religion_id is not None:
            self._load_books(self._current_religion_id)

    @on(Select.Changed, "#provider-select")
    def _on_religion_changed(self, event: Select.Changed) -> None:
        """Carrega os livros quando o utilizador muda de religião."""
        if not isinstance(event.value, int):
            return
        if event.value == self._current_religion_id:
            return
        self._load_books(event.value)

    @on(OptionList.OptionSelected, "#books-list")
    def _on_book_selected(self, event: OptionList.OptionSelected) -> None:
        """Carrega os capítulos do livro selecionado."""
        book_id = event.option.id
        if not book_id or self._current_religion_id is None:
            return
        if (
            self._current_book
            and self._current_book.id == book_id
            and self._current_chapters
        ):
            return
        self._current_book = self._books_by_id.get(book_id)
        self._load_chapters(self._current_religion_id, book_id)

    @on(OptionList.OptionSelected, "#recommended-list")
    def _on_recommended_selected(self, event: OptionList.OptionSelected) -> None:
        """Abre um livro sugerido para a religião mais compatível do utilizador."""
        book_id = event.option.id
        religion_id = self._recommended_religion_id
        if not book_id or religion_id is None:
            return

        if self._current_religion_id != religion_id:
            self._pending_book_id = book_id
            select = self.query_one("#provider-select", Select)
            select.value = religion_id
            if select.value != religion_id:
                self._load_books(religion_id)
            return

        book = self._books_by_id.get(book_id)
        if book is None:
            self._pending_book_id = book_id
            self._load_books(religion_id)
            return
        self._current_book = book
        self._load_chapters(religion_id, book_id)

    @on(OptionList.OptionSelected, "#chapters-list")
    def _on_chapter_selected(self, event: OptionList.OptionSelected) -> None:
        """Carrega o texto do capítulo selecionado."""
        chapter = event.option.id
        if (
            not chapter
            or self._current_religion_id is None
            or not self._current_book
        ):
            return
        _, api_url, _ = self._resolve_provider(self._current_religion_id)
        if api_url and self._loaded_chapter_key == (
            api_url,
            self._current_book.id,
            chapter,
        ):
            return
        self._current_chapter_idx = event.option_index
        self._load_chapter_text(
            self._current_religion_id, self._current_book, chapter
        )

    def _invalidate_groups(self, *groups: str) -> None:
        """Incrementa contadores e cancela workers ativos dos grupos indicados."""
        for group in groups:
            self._req_ids[group] += 1
            self.workers.cancel_group(self, group)

    def _show_missing_provider(self, religion: Religion | None, api_url: str) -> None:
        """Mostra mensagem clara quando falta ou falha a API no JSON."""
        title = religion.name_pt if religion else "Religião desconhecida"
        self._reader_title.update(title)
        if not api_url:
            self._reader_status.update(
                "[red]Nenhuma API configurada na flag 'book' em religions.json.[/red]"
            )
        else:
            self._reader_status.update(
                f"[red]API não suportada em religions.json: {escape(api_url)}[/red]"
            )

    def _fetch_async(
        self,
        group: str,
        title: str,
        loading_msg: str,
        error_label: str,
        fetch_fn: Callable[[], T],
        on_success: Callable[[T], None],
    ) -> None:
        """Executa uma operação bloqueante em background com cancelamento seguro."""
        self._req_ids[group] += 1
        req_id = self._req_ids[group]

        self._reader_title.update(title)
        self._reader_status.update(loading_msg)
        self._reader_text.update("")

        def worker() -> None:
            current_worker = get_current_worker()
            try:
                result = fetch_fn()
                error = None
            except Exception as err:
                result = None
                error = err
            if current_worker.is_cancelled:
                return
            self.app.call_from_thread(
                self._finish_fetch,
                group,
                req_id,
                error_label,
                on_success,
                result,
                error,
            )

        self.run_worker(worker, thread=True, exclusive=True, group=group)

    def _finish_fetch(
        self,
        group: str,
        req_id: int,
        error_label: str,
        on_success: Callable[[T], None],
        result: T | None,
        error: Exception | None,
    ) -> None:
        """Aplica o resultado na thread principal se o pedido ainda for atual."""
        if req_id != self._req_ids[group] or not self.is_mounted:
            return
        if error is not None:
            self._reader_status.update(
                f"[red]Erro ao carregar {error_label}: {escape(str(error))}[/red]"
            )
            return
        on_success(result)  # type: ignore[arg-type]

    def _load_books(self, religion_id: int) -> None:
        """Obtém a lista de livros usando a API definida no religions.json."""
        self._current_religion_id = religion_id
        self._current_book = None
        self._current_chapters = []
        self._current_chapter_idx = None
        self._loaded_chapter_key = None
        self._books_by_id = {}
        self._invalidate_groups("chapters", "read")

        self._books_list.clear_options()
        self._chapters_list.clear_options()
        self._reader_text.update("")

        religion, api_url, provider = self._resolve_provider(religion_id)
        if not religion or provider is None:
            self._invalidate_groups("books")
            self._show_missing_provider(religion, api_url)
            return

        source_name = getattr(provider, "name", "")
        title = (
            f"{religion.name_pt} — {source_name}"
            if source_name
            else religion.name_pt
        )

        cached = self._books_cache.get(api_url)
        if cached is not None:
            self._req_ids["books"] += 1
            self.workers.cancel_group(self, "books")
            self._reader_title.update(title)
            self._apply_books(religion_id, api_url, cached)
            return

        self._fetch_async(
            group="books",
            title=title,
            loading_msg="A carregar livros...",
            error_label="livros",
            fetch_fn=provider.list_books,
            on_success=lambda books: self._apply_books(religion_id, api_url, books),
        )

    def _apply_books(
        self, religion_id: int, api_url: str, books: list[Book]
    ) -> None:
        """Preenche a lista de livros e atualiza a cache."""
        self._books_cache[api_url] = books
        self._books_by_id = {b.id: b for b in books}
        self._books_list.add_options([Option(b.title, id=b.id) for b in books])

        if not books:
            self._reader_status.update("Nenhum livro encontrado para esta fonte.")
            return

        self._reader_status.update(
            f"{len(books)} livro(s) carregado(s). Seleciona um livro."
        )
        pending_id = self._pending_book_id
        self._pending_book_id = None
        if pending_id and pending_id in self._books_by_id:
            idx = next(i for i, b in enumerate(books) if b.id == pending_id)
            self._books_list.highlighted = idx
            self._current_book = self._books_by_id[pending_id]
            self._load_chapters(religion_id, pending_id)
        elif len(books) == 1:
            self._books_list.highlighted = 0
            self._current_book = books[0]
            self._load_chapters(religion_id, books[0].id)

    def _load_chapters(self, religion_id: int, book_id: str) -> None:
        """Obtém os capítulos do livro selecionado usando a API do religions.json."""
        self._current_chapters = []
        self._current_chapter_idx = None
        self._loaded_chapter_key = None
        self._invalidate_groups("read")
        self._chapters_list.clear_options()

        religion, api_url, provider = self._resolve_provider(religion_id)
        if not religion or provider is None:
            self._invalidate_groups("chapters")
            self._show_missing_provider(religion, api_url)
            return

        book = self._books_by_id.get(book_id)
        book_title = book.title if book else book_id
        cache_key = (api_url, book_id)

        cached = self._chapters_cache.get(cache_key)
        if cached is not None:
            self._req_ids["chapters"] += 1
            self.workers.cancel_group(self, "chapters")
            self._reader_title.update(book_title)
            self._reader_text.update("")
            self._apply_chapters(religion_id, api_url, book_id, cached)
            return

        self._fetch_async(
            group="chapters",
            title=book_title,
            loading_msg="A carregar capítulos...",
            error_label="capítulos",
            fetch_fn=lambda: provider.list_chapters(book_id),
            on_success=lambda chs: self._apply_chapters(
                religion_id, api_url, book_id, chs
            ),
        )

    def _apply_chapters(
        self, religion_id: int, api_url: str, book_id: str, chapters: list[str]
    ) -> None:
        """Preenche a lista de capítulos e atualiza a cache."""
        normalized = [str(ch) for ch in chapters]
        self._chapters_cache[(api_url, book_id)] = normalized
        self._current_chapters = normalized
        self._chapters_list.add_options([Option(ch, id=ch) for ch in normalized])

        if not normalized:
            self._reader_status.update("Nenhum capítulo disponível.")
            return

        self._reader_status.update(
            f"{len(normalized)} capítulo(s) disponível(eis). Seleciona um capítulo."
        )
        if len(normalized) == 1 and self._current_book:
            self._current_chapter_idx = 0
            self._chapters_list.highlighted = 0
            self._load_chapter_text(
                religion_id, self._current_book, normalized[0]
            )

    def _load_chapter_text(
        self, religion_id: int, book: Book, chapter: str
    ) -> None:
        """Obtém e apresenta as passagens de um capítulo usando a API do JSON."""
        religion, api_url, provider = self._resolve_provider(religion_id)
        if not religion or provider is None:
            self._invalidate_groups("read")
            self._show_missing_provider(religion, api_url)
            return

        title = f"{book.title} — {chapter}"
        cache_key = (api_url, book.id, chapter)
        self._loaded_chapter_key = None

        cached = self._passage_cache.get(cache_key)
        if cached is not None:
            self._req_ids["read"] += 1
            self.workers.cancel_group(self, "read")
            self._passage_cache.move_to_end(cache_key)
            self._reader_title.update(title)
            self._apply_chapter_text(cache_key, cached)
            return

        def fetch_and_format() -> tuple[str, int]:
            return _format_passages(provider.get_chapter(book.id, chapter))

        self._fetch_async(
            group="read",
            title=title,
            loading_msg="A carregar texto...",
            error_label="texto",
            fetch_fn=fetch_and_format,
            on_success=lambda payload: self._apply_chapter_text(cache_key, payload),
        )

    def _apply_chapter_text(
        self, cache_key: tuple[str, str, str], payload: tuple[str, int]
    ) -> None:
        """Renderiza o texto formatado e guarda-o na cache LRU."""
        self._loaded_chapter_key = cache_key
        self._passage_cache[cache_key] = payload
        self._passage_cache.move_to_end(cache_key)
        while len(self._passage_cache) > _CHAPTER_CACHE_MAX:
            self._passage_cache.popitem(last=False)

        formatted, count = payload
        if count == 0:
            self._reader_status.update("Capítulo sem passagens disponíveis.")
        else:
            self._reader_status.update(f"{count} passagem(ns)")
        self._reader_text.update(formatted)
        self._reader_scroll.scroll_home(animate=False)

    def _step_chapter(self, delta: int) -> None:
        """Navega para o capítulo anterior ou seguinte dentro do livro atual."""
        if (
            self._current_religion_id is None
            or not self._current_book
            or not self._current_chapters
        ):
            return
        idx = (
            0
            if self._current_chapter_idx is None
            else self._current_chapter_idx + delta
        )
        if not (0 <= idx < len(self._current_chapters)):
            return
        self._current_chapter_idx = idx
        self._chapters_list.highlighted = idx
        self._load_chapter_text(
            self._current_religion_id,
            self._current_book,
            self._current_chapters[idx],
        )

    def action_prev_chapter(self) -> None:
        """Abre o capítulo anterior."""
        self._step_chapter(-1)

    def action_next_chapter(self) -> None:
        """Abre o capítulo seguinte."""
        self._step_chapter(1)

    @on(Button.Pressed, "#home")
    def _home(self, event: Button.Pressed) -> None:
        """Clicar no botão de voltar."""
        self.action_home()

    def action_home(self) -> None:
        """Volta ao ecrã principal."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
