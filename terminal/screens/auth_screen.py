from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Label

from screens.home_screen import HomeScreen


class AuthScreen(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        with Vertical(id="auth-box"):
            yield Label("soulSyntax Quiz", id="auth-title")
            yield Input(placeholder="Name", id="name")
            yield Input(placeholder="Password", password=True, id="pwd")
            with Horizontal(id="auth-buttons"):
                yield Button("Log in", id="login", variant="primary")
                yield Button("Register", id="register")
            yield Label("", id="auth-msg")
        yield Footer()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._attempt("login")  # pressing Enter logs in

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self._attempt(event.button.id)

    def _attempt(self, action: str) -> None:
        name = self.query_one("#name", Input).value
        pwd = self.query_one("#pwd", Input).value
        msg = self.query_one("#auth-msg", Label)
        #store = self.app.store
        try:
            if action == "register":
                #user = store.register(name, pwd)
                pass
            else:
                #user = store.login(name, pwd)
                pass
        except ValueError as err:
            msg.update(f"[red]{err}[/red]")
            return
        #self.app.current_user = user
        self.app.switch_screen(HomeScreen())