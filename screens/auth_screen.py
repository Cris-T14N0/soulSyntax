"""Ecrã de autenticação (login e registo).

É o primeiro ecrã mostrado pela app. Recolhe username e password,
valida-os através do modelo User e, em caso de sucesso, navega
para o HomeScreen.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Label

from models.user import User
from screens.home_screen import HomeScreen


class AuthScreen(Screen):
    """Ecrã com o formulário de login/registo."""

    # Atalhos de teclado visíveis no Footer.
    # F1 e F2 equivalem a clicar nos botões "Log in" e "Register".
    BINDINGS = [
        Binding("f1", "login", "Log in"),
        Binding("f2", "register", "Register"),
    ]

    def compose(self) -> ComposeResult:
        """Constrói a árvore de widgets do ecrã."""
        yield Header()
        with Vertical(id="auth-box"):
            yield Label("soulSyntax Quiz", id="auth-title")
            # Campo do username.
            yield Input(placeholder="Name", id="name")
            # Campo da password (password=True esconde o texto).
            yield Input(placeholder="Password", password=True, id="pwd")
            with Horizontal(id="auth-buttons"):
                yield Button("Log in", id="login", variant="primary")
                yield Button("Register", id="register")
            # Label onde são mostradas as mensagens de erro.
            yield Label("", id="auth-msg")
        yield Footer()

    def on_mount(self) -> None:
        """Dá foco ao campo do nome para se poder escrever logo."""
        self.query_one("#name", Input).focus()

    @on(Input.Submitted)
    def _submit(self, event: Input.Submitted) -> None:
        """Trata a tecla Enter dentro dos campos de texto."""
        if event.input.id == "name":
            # Enter no nome passa o foco para a password.
            self.query_one("#pwd", Input).focus()
        else:
            # Enter na password tenta fazer login.
            self.action_login()

    @on(Button.Pressed, "#login")
    def _login(self, event: Button.Pressed) -> None:
        """Clicar no botão Log in."""
        self.action_login()

    @on(Button.Pressed, "#register")
    def _register(self, event: Button.Pressed) -> None:
        """Clicar no botão Register."""
        self.action_register()

    def action_login(self) -> None:
        """Ação de login (usada pelo botão e pelo atalho F1)."""
        self._attempt("login")

    def action_register(self) -> None:
        """Ação de registo (usada pelo botão e pelo atalho F2)."""
        self._attempt("register")

    def _attempt(self, action: str) -> None:
        """Lê os campos, chama o modelo e navega ou mostra o erro."""
        name = self.query_one("#name", Input).value
        pwd = self.query_one("#pwd", Input).value
        msg = self.query_one("#auth-msg", Label)

        try:
            # O modelo devolve o User ou levanta ValueError.
            if action == "register":
                user = User.register(name, pwd)
            else:
                user = User.login(name, pwd)
        except ValueError as err:
            # Mostra o erro em vermelho e mantém o utilizador no ecrã.
            msg.update(f"[red]{err}[/red]")
            return

        # Sucesso: limpa a mensagem, guarda o utilizador e vai para a home.
        msg.update("")
        self.app.current_user = user
        self.app.switch_screen(HomeScreen())
