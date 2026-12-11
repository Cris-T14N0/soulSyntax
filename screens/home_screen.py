"""Ecrã principal mostrado após o login.

Mostra uma saudação com o username, a tradição mais compatível (se o
quiz já foi feito), os botões para iniciar o quiz completo ou o Quick
Quizz e o botão de logout.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from models.religion import Religion


class HomeScreen(Screen):
    """Ecrã inicial do utilizador autenticado."""

    # Atalho de teclado (F1) equivalente ao botão "Log out".
    BINDINGS = [
        Binding("f1", "logout", "Log out"),
    ]

    def compose(self) -> ComposeResult:
        """Constrói o layout do ecrã."""
        # Utilizador autenticado, definido pelo AuthScreen antes de navegar.
        user = self.app.current_user

        # Descobre o nome da tradição mais compatível, se já houver resultado.
        religion = (
            Religion.get(user.most_prone_religion) if user.most_prone_religion else None
        )
        religion_name = religion.name_pt if religion else "not taken the quiz yet"

        yield Header(show_clock=True)
        with Horizontal(id="body-container"):
            # Área principal com a saudação.
            with Vertical(id="main-space"):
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
            # Barra lateral com informação do perfil, o botão do quiz
            # (só enquanto o quiz não foi feito) e o logout.
            with Vertical(id="right-bar"):
                yield Static(
                    "Profile\n\n"
                    f"Name: {user.username}\n"
                    f"Most prone religion: {religion_name}"
                )
                if not religion:
                    yield Button("Take the quiz", id="quiz", variant="primary")
                yield Button("Quick Quizz", id="quick-quiz", variant="success")
                yield Button("Books", id="books")
                yield Button("Log out", id="logout", variant="error")
        yield Footer()

    @on(Button.Pressed, "#quiz")
    def _quiz(self, event: Button.Pressed) -> None:
        """Clicar no botão para iniciar o quiz."""
        self.action_quiz()

    def action_quiz(self) -> None:
        """Abre o ecrã do questionário."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.quiz_screen import QuizScreen

        self.app.push_screen(QuizScreen())

    @on(Button.Pressed, "#quick-quiz")
    def _quick_quiz(self, event: Button.Pressed) -> None:
        """Clicar no botão do Quick Quizz."""
        self.action_quick_quiz()

    def action_quick_quiz(self) -> None:
        """Abre a variante rápida, só com as perguntas flagged."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.quiz_screen import QuizScreen

        self.app.push_screen(QuizScreen(quick=True))

    @on(Button.Pressed, "#books")
    def _books(self, event: Button.Pressed) -> None:
        """Clicar no botão Books."""
        self.action_books()

    def action_books(self) -> None:
        """Abre o ecrã de livros."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.books_screen import BooksScreen

        self.app.push_screen(BooksScreen())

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
