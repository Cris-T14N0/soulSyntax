"""Ecrã de livros.

Mostra a secção de livros e permite voltar ao ecrã principal.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static


class BooksScreen(Screen):
    """Ecrã que apresenta os livros."""

    # Escape volta ao início.
    BINDINGS = [
        Binding("escape", "home", "Voltar"),
    ]

    def compose(self) -> ComposeResult:
        """Constrói o layout do ecrã."""
        yield Header(show_clock=True)
        with Vertical(id="books-box"):
            yield Static("Books", id="books-title")
            yield Static("No books available yet.", id="books-text")
            yield Button("Voltar ao início", id="home", variant="primary")
        yield Footer()

    @on(Button.Pressed, "#home")
    def _home(self, event: Button.Pressed) -> None:
        """Clicar no botão de voltar."""
        self.action_home()

    def action_home(self) -> None:
        """Volta ao ecrã principal."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
