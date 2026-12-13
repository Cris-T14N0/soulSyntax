"""Books and sacred texts screen.

Displays the traditions from ``religions.json``, reads the associated API URL
from each religion's ``book`` flag, and loads books, chapters, and passages in
the background with in-memory caching.
"""

from collections import OrderedDict
from collections.abc import Callable
from typing import TypeVar

from rich.markup import escape
from rich.text import Text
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

# Limit of formatted chapters kept in the LRU cache.
_CHAPTER_CACHE_MAX = 64


def _format_passages(passages: list[Passage]) -> tuple[Text, int]:
    """Build the chapter's Rich text off the main UI thread.

    Returning a pre-built ``Text`` avoids re-parsing a large markup string on
    the UI thread, which made long chapters (e.g. Al-Baqarah) feel frozen.
    """
    if not passages:
        return Text("No content available for this chapter."), 0
    formatted = Text()
    for index, passage in enumerate(passages):
        if index:
            formatted.append("\n\n")
        formatted.append(f"[{passage.ref}] ", style="bold")
        formatted.append(passage.text)
    return formatted, len(passages)


class BooksScreen(Screen):
    """Screen that presents the sacred text catalog and reader."""

    BINDINGS = [
        Binding("escape", "home", "Back"),
        Binding("f2", "prev_chapter", "Prev. chapter"),
        Binding("f3", "next_chapter", "Next chapter"),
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
        self._chapter_id_to_name: dict[str, str] = {}

        # In-memory caches keyed by the API URL (the "book" flag in the JSON).
        self._books_cache: dict[str, list[Book]] = {}
        self._chapters_cache: dict[tuple[str, str], list[str]] = {}
        self._passage_cache: OrderedDict[tuple[str, str, str], tuple[Text, int]] = (
            OrderedDict()
        )

        # Per-group counters to discard stale responses.
        self._req_ids: dict[str, int] = {"books": 0, "chapters": 0, "read": 0}

    def _recommended_religion(self) -> Religion | None:
        """Get the authenticated user's most compatible tradition."""
        user = getattr(self.app, "current_user", None)
        religion_id = getattr(user, "most_prone_religion", None) if user else None
        return Religion.get(religion_id) if religion_id else None

    def _show_recommended_books(self, religion: Religion, books: list[Book]) -> None:
        """Show book suggestions for the user's most compatible religion."""
        suggestion = self.query_one("#books-suggestion", Label)
        box = self.query_one("#recommended-box")
        title = self.query_one("#recommended-title", Static)
        option_list = self.query_one("#recommended-list", OptionList)

        self._recommended_religion_id = religion.id
        suggestion.update(f"Quiz suggestion: {religion.name}")

        if not books:
            box.display = False
            option_list.clear_options()
            return

        title.update(f"Suggestions for {religion.name}")
        option_list.clear_options()
        option_list.add_options([Option(book.title, id=book.id) for book in books])
        box.display = True

    def _resolve_provider(
        self, religion_id: int
    ) -> tuple[Religion | None, str, Provider | None]:
        """Read ``religions.json`` to get the API from the religion's ``book`` flag."""
        religion = Religion.get(religion_id)
        if not religion:
            return None, "", None
        api_url = (religion.book or "").strip()
        if not api_url:
            return religion, "", None
        return religion, api_url, provider_from_api_url(api_url)

    def _fetch_recommended_books(self) -> None:
        """Load books for the user's most compatible religion in the background."""
        recommended = self._recommended_religion()
        if not recommended:
            return

        self._recommended_religion_id = recommended.id
        self.query_one("#books-suggestion", Label).update(
            f"Quiz suggestion: {recommended.name}"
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
        """Apply book suggestions if they still match the current user."""
        if not self.is_mounted:
            return
        user = getattr(self.app, "current_user", None)
        if not user or user.most_prone_religion != recommended.id:
            return
        if books:
            self._books_cache.setdefault(api_url, books)
        self._show_recommended_books(recommended, books)

    def compose(self) -> ComposeResult:
        """Build the layout with a navigation sidebar and a reading panel."""
        religions = Religion.all()
        options = [(item["name"], item["id"]) for item in religions]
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
            "prompt": "Choose a religion...",
            "id": "provider-select",
            "allow_blank": True,
        }
        if initial_id is not None:
            select_kwargs["value"] = initial_id

        suggestion_text = (
            f"Quiz suggestion: {recommended.name}" if recommended else ""
        )

        yield Header(show_clock=True)
        with Horizontal(id="books-container"):
            with Vertical(id="books-sidebar"):
                yield Static("Sacred Texts", id="books-title")
                yield Label(suggestion_text, id="books-suggestion")
                with Vertical(id="recommended-box"):
                    yield Static("", id="recommended-title", classes="books-label")
                    yield OptionList(id="recommended-list", markup=False)
                yield Label("Religion / Tradition", classes="books-label")
                yield Select(options, **select_kwargs)
                yield Label("Books", classes="books-label")
                yield OptionList(id="books-list", markup=False)
                yield Label("Chapters", classes="books-label")
                yield OptionList(id="chapters-list", markup=False)
                yield Button("Back to home", id="home", variant="primary")
            with Vertical(id="books-reader"):
                yield Label(
                    "Select a religion, a book, and a chapter.",
                    id="reader-title",
                )
                yield Label("", id="reader-status")
                with VerticalScroll(id="reader-scroll"):
                    yield Static(
                        "Choose a religion on the left to load the available books.",
                        id="reader-text",
                    )
        yield Footer()

    def on_mount(self) -> None:
        """Store widget references and load the initial religion."""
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
        """Load books when the user changes the religion."""
        if not isinstance(event.value, int):
            return
        if event.value == self._current_religion_id:
            return
        self._load_books(event.value)

    @on(OptionList.OptionSelected, "#books-list")
    def _on_book_selected(self, event: OptionList.OptionSelected) -> None:
        """Load chapters for the selected book."""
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
        """Open a suggested book for the user's most compatible religion."""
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
        """Load the text for the selected chapter."""
        chapter_id = event.option.id
        chapter = self._chapter_id_to_name.get(chapter_id or "", chapter_id)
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
        """Increment counters and cancel active workers for the given groups."""
        for group in groups:
            # O contador rejeita respostas antigas se o cancelamento chegar tarde.
            self._req_ids[group] += 1
            self.workers.cancel_group(self, group)

    def _show_missing_provider(self, religion: Religion | None, api_url: str) -> None:
        """Show a clear message when the API is missing or unsupported in the JSON."""
        title = religion.name if religion else "Unknown religion"
        self._reader_title.update(title)
        if not api_url:
            self._reader_status.update(
                "[red]No API configured in the 'book' flag in religions.json.[/red]"
            )
        else:
            self._reader_status.update(
                f"[red]Unsupported API in religions.json: {escape(api_url)}[/red]"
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
        """Run a blocking operation in the background with safe cancellation."""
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
            # Os widgets só são atualizados na thread principal da aplicação.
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
        """Apply the result on the main thread if the request is still current."""
        # Ignora resultados de pedidos anteriores à seleção atualmente visível.
        if req_id != self._req_ids[group] or not self.is_mounted:
            return
        if error is not None:
            # Mantemos a mensagem em inglês em vez de expor texto arbitrário da API.
            self._reader_status.update(
                f"[red]Could not load {error_label}. Please try again.[/red]"
            )
            return
        on_success(result)  # type: ignore[arg-type]

    def _load_books(self, religion_id: int) -> None:
        """Fetch the book list using the API defined in religions.json."""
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
            f"{religion.name} — {source_name}"
            if source_name
            else religion.name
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
            loading_msg="Loading books...",
            error_label="books",
            fetch_fn=provider.list_books,
            on_success=lambda books: self._apply_books(religion_id, api_url, books),
        )

    def _apply_books(
        self, religion_id: int, api_url: str, books: list[Book]
    ) -> None:
        """Populate the book list and update the cache."""
        self._books_cache[api_url] = books
        self._books_by_id = {b.id: b for b in books}
        self._books_list.add_options([Option(b.title, id=b.id) for b in books])

        if not books:
            self._reader_status.update("No books found for this source.")
            return

        self._reader_status.update(
            f"{len(books)} book(s) loaded. Select a book."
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
        """Fetch chapters for the selected book using the API from religions.json."""
        self._current_chapters = []
        self._current_chapter_idx = None
        self._loaded_chapter_key = None
        self._chapter_id_to_name = {}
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
            loading_msg="Loading chapters...",
            error_label="chapters",
            fetch_fn=lambda: provider.list_chapters(book_id),
            on_success=lambda chs: self._apply_chapters(
                religion_id, api_url, book_id, chs
            ),
        )

    def _apply_chapters(
        self, religion_id: int, api_url: str, book_id: str, chapters: list[str]
    ) -> None:
        """Populate the chapter list and update the cache."""
        normalized = [str(ch) for ch in chapters]
        self._chapters_cache[(api_url, book_id)] = normalized
        self._current_chapters = normalized

        # Option IDs must be unique/safe; chapter names can contain duplicates or spaces.
        options: list[Option] = []
        self._chapter_id_to_name = {}
        for idx, chapter in enumerate(normalized):
            option_id = f"ch-{idx}"
            self._chapter_id_to_name[option_id] = chapter
            options.append(Option(chapter, id=option_id))
        self._chapters_list.add_options(options)

        if not normalized:
            self._reader_status.update("No chapters available.")
            return

        self._reader_status.update(
            f"{len(normalized)} chapter(s) available. Select a chapter."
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
        """Fetch and display the passages for a chapter using the API from the JSON."""
        religion, api_url, provider = self._resolve_provider(religion_id)
        if not religion or provider is None:
            self._invalidate_groups("read")
            self._show_missing_provider(religion, api_url)
            return

        title = f"{book.title} ? {chapter}"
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

        def fetch_and_format() -> tuple[Text, int]:
            return _format_passages(provider.get_chapter(book.id, chapter))

        self._fetch_async(
            group="read",
            title=title,
            loading_msg="Loading text...",
            error_label="text",
            fetch_fn=fetch_and_format,
            on_success=lambda payload: self._apply_chapter_text(cache_key, payload),
        )

    def _apply_chapter_text(
        self, cache_key: tuple[str, str, str], payload: tuple[Text, int]
    ) -> None:
        """Render the formatted text and store it in the LRU cache."""
        self._loaded_chapter_key = cache_key
        self._passage_cache[cache_key] = payload
        self._passage_cache.move_to_end(cache_key)
        while len(self._passage_cache) > _CHAPTER_CACHE_MAX:
            self._passage_cache.popitem(last=False)

        formatted, count = payload
        if count == 0:
            self._reader_status.update("Chapter has no available passages.")
        else:
            self._reader_status.update(f"{count} passage(s)")
        self._reader_text.update(formatted)
        self._reader_scroll.scroll_home(animate=False)

    def _step_chapter(self, delta: int) -> None:
        """Navigate to the previous or next chapter within the current book."""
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
        """Open the previous chapter."""
        self._step_chapter(-1)

    def action_next_chapter(self) -> None:
        """Open the next chapter."""
        self._step_chapter(1)

    @on(Button.Pressed, "#home")
    def _home(self, event: Button.Pressed) -> None:
        """Click the back button."""
        self.action_home()

    def action_home(self) -> None:
        """Return to the home screen."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
