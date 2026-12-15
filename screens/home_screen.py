"""Ecrã principal mostrado após o login.

Mostra uma saudação com o username, a tradição mais compatível (se o
quiz já foi feito), sugestões de livros para essa tradição, os botões
para iniciar o quiz completo, o Quick Quiz ou o quiz de conhecimento,
os livros, as definições e o logout.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Label, Static
from textual.worker import get_current_worker

from models.chart import ChartEntry, TopTraditionsChart
from models.religion import Religion
from models.sacred_texts import Book, provider_from_api_url

# Número máximo de livros sugeridos mostrados diretamente no ecrã inicial.
_MAX_SUGGESTIONS = 6


class HomeScreen(Screen):
    """Ecrã inicial do utilizador autenticado."""

    # Atalho de teclado (F1) equivalente ao botão "Log out".
    BINDINGS = [
        Binding("f1", "logout", "Log out"),
    ]

    def __init__(self):
        super().__init__()
        self._religion: Religion | None = None
        self._suggested_book_ids: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        """Constrói o layout do ecrã."""
        # Utilizador autenticado, definido pelo AuthScreen antes de navegar.
        user = self.app.current_user

        # Descobre a tradição mais compatível, se já houver resultado.
        religion = (
            Religion.get(user.most_prone_religion)
            if user and user.most_prone_religion
            else None
        )
        self._religion = religion
        religion_name = religion.name if religion else "You haven't taken the quiz yet."
        chart_entries = self._chart_entries(user)

        yield Header(show_clock=True)
        with Horizontal(id="body-container"):
            # Área principal com a saudação, o gráfico e sugestões de livros.
            # Para utilizadores sem resultado, a mensagem fica centrada.
            with Vertical(
                id="main-space",
                classes="new-user" if not religion else "",
            ):
                yield Static(
                    f"Welcome, {user.username}!\n\n"
                    + (
                        "Take the full religious affinity quiz to discover which "
                        "tradition is closest to your beliefs, or try the Quick Quiz for a faster preview."
                        if not religion
                        else f"Your most compatible tradition is {religion_name}."
                    ),
                    id="main-text",
                )
                if chart_entries:
                    yield TopTraditionsChart(chart_entries, id="home-chart")
                elif religion:
                    yield Static(
                        "Retake the full quiz to see your Top 3 compatibility chart.",
                        id="home-chart-missing",
                    )
                if religion:
                    with Vertical(id="home-books-box"):
                        yield Label(
                            f"Suggested books for {religion.name}",
                            id="home-books-title",
                        )
                        yield Label(
                            "Loading book suggestions...",
                            id="home-books-status",
                        )
                        yield VerticalScroll(id="home-books-list")
            # Barra lateral com informação do perfil, o botão do quiz
            # (só enquanto o quiz não foi feito) e o logout.
            with VerticalScroll(id="right-bar"):
                yield Static(
                    "Profile\n\n"
                    f"Name: {user.username}\n"
                    f"Most compatible tradition: {religion_name}",
                    id="profile-box",
                )
                yield Label("ACTIONS", classes="sidebar-section")
                if not religion:
                    yield Button("Take the quiz", id="quiz", variant="primary")
                else:
                    # Só aparece depois de o quiz completo já ter sido feito.
                    yield Button("Retake quiz", id="retake-quiz", variant="primary")
                yield Button("Quick Quiz", id="quick-quiz", variant="success")
                yield Button("Knowledge Quiz", id="knowledge-quiz")
                yield Label("EXPLORE", classes="sidebar-section")
                yield Button("Books", id="books")
                # Espaçador que empurra o logout para o fundo da barra.
                yield Static(id="sidebar-spacer")
                yield Button("Settings", id="settings")
                yield Button("Log out", id="logout", variant="error")
        yield Footer()

    @staticmethod
    def _chart_entries(user) -> list[ChartEntry]:
        """Converte o top 3 guardado no utilizador em linhas do gráfico."""
        entries: list[ChartEntry] = []
        for item in getattr(user, "top_traditions", []) or []:
            if not isinstance(item, dict):
                continue
            religion = Religion.get(item.get("religion_id"))
            if religion is None:
                continue
            entries.append(
                ChartEntry(
                    name=religion.name,
                    percentage=item.get("percentage", 0),
                )
            )
            if len(entries) == 3:
                break
        return entries

    def on_mount(self) -> None:
        """Carrega sugestões de livros se o utilizador tiver uma tradição associada."""
        if self._religion is not None:
            self._load_book_suggestions(self._religion)

    def _load_book_suggestions(self, religion: Religion) -> None:
        """Vai buscar os livros da API da tradição associada sem bloquear a UI."""
        api_url = (religion.book or "").strip()
        provider = provider_from_api_url(api_url) if api_url else None
        status = self.query_one("#home-books-status", Label)

        if provider is None:
            status.update("No books configured for this tradition.")
            return

        def worker() -> None:
            current_worker = get_current_worker()
            try:
                books = provider.list_books()
                error = None
            except Exception as err:
                books = []
                error = err
            if current_worker.is_cancelled:
                return
            self.app.call_from_thread(
                self._apply_book_suggestions, religion, books, error
            )

        self.run_worker(worker, thread=True, exclusive=True, group="home-books")

    def _apply_book_suggestions(
        self,
        religion: Religion,
        books: list[Book],
        error: Exception | None,
    ) -> None:
        """Renderiza os botões dos livros sugeridos no ecrã inicial."""
        if not self.is_mounted:
            return
        status = self.query_one("#home-books-status", Label)
        container = self.query_one("#home-books-list", VerticalScroll)

        if error is not None:
            # Não mostramos a mensagem remota, que pode não estar em inglês.
            status.update("[red]Could not load book suggestions. Try again later.[/red]")
            return

        if not books:
            status.update("No books available for this tradition yet.")
            return

        self._suggested_book_ids.clear()
        shown = books[:_MAX_SUGGESTIONS]
        if len(books) > _MAX_SUGGESTIONS:
            status.update(
                f"Showing {len(shown)} of {len(books)} books — click one to open in Books:"
            )
        else:
            status.update("Click a book to open it in Books:")

        buttons: list[Button] = []
        for idx, book in enumerate(shown):
            btn_id = f"suggested-book-{idx}"
            self._suggested_book_ids[btn_id] = book.id
            buttons.append(
                Button(book.title, id=btn_id, classes="suggested-book")
            )
        if len(books) > _MAX_SUGGESTIONS:
            buttons.append(
                Button(
                    f"View all {len(books)} books",
                    id="suggested-books-all",
                    classes="suggested-book",
                    variant="primary",
                )
            )
        container.mount(*buttons)

    @on(Button.Pressed, ".suggested-book")
    def _open_suggested_book(self, event: Button.Pressed) -> None:
        """Abre o BooksScreen diretamente na tradição e livro sugeridos."""
        if not self._religion:
            return
        from screens.books_screen import BooksScreen

        btn_id = event.button.id or ""
        book_id = self._suggested_book_ids.get(btn_id)
        self.app.push_screen(
            BooksScreen(
                initial_religion_id=self._religion.id,
                initial_book_id=book_id,
            )
        )

    @on(Button.Pressed, "#quiz")
    def _quiz(self, event: Button.Pressed) -> None:
        """Clicar no botão para iniciar o quiz."""
        self.action_quiz()

    @on(Button.Pressed, "#retake-quiz")
    def _retake_quiz(self, event: Button.Pressed) -> None:
        """Clicar no botão para repetir o quiz completo."""
        # Reutiliza o fluxo do quiz; ao terminar, QuizScreen guarda a nova
        # tradição mais compatível no perfil do utilizador.
        self.action_quiz()

    def action_quiz(self) -> None:
        """Abre o ecrã do questionário."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.quiz_screen import QuizScreen

        self.app.push_screen(QuizScreen())

    @on(Button.Pressed, "#quick-quiz")
    def _quick_quiz(self, event: Button.Pressed) -> None:
        """Clicar no botão do Quick Quiz."""
        self.action_quick_quiz()

    def action_quick_quiz(self) -> None:
        """Abre a variante rápida, só com as perguntas marcadas com quickQuizz."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.quiz_screen import QuizScreen

        self.app.push_screen(QuizScreen(quick=True))

    @on(Button.Pressed, "#knowledge-quiz")
    def _knowledge_quiz(self, event: Button.Pressed) -> None:
        """Clicar no botão do quiz de conhecimento."""
        self.action_knowledge_quiz()

    def action_knowledge_quiz(self) -> None:
        """Abre o quiz sobre textos e tradições (sem alterar o perfil)."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.quiz_screen import QuizScreen

        self.app.push_screen(QuizScreen(quiz_id=2))

    @on(Button.Pressed, "#books")
    def _books(self, event: Button.Pressed) -> None:
        """Clicar no botão Books."""
        self.action_books()

    def action_books(self) -> None:
        """Abre o ecrã de livros."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.books_screen import BooksScreen

        self.app.push_screen(BooksScreen())

    @on(Button.Pressed, "#settings")
    def _settings(self, event: Button.Pressed) -> None:
        """Clicar no botão Settings."""
        self.action_settings()

    def action_settings(self) -> None:
        """Abre o ecrã de definições da conta."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.settings_screen import SettingsScreen

        self.app.push_screen(SettingsScreen())

    @on(Button.Pressed, "#logout")
    def _logout(self, event: Button.Pressed) -> None:
        """Clicar no botão Log out."""
        self.action_logout()

    def action_logout(self) -> None:
        """Termina a sessão e volta ao ecrã de login."""
        # Import local para evitar import circular entre os dois ecrãs
        # (auth_screen já importa home_screen no topo do ficheiro).
        from screens.auth_screen import AuthScreen

        self.app.current_user = None
        self.app.switch_screen(AuthScreen())
