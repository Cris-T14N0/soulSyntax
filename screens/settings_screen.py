"""Ecrã de definições da conta.

Permite trocar o username e a password do utilizador autenticado (com
confirmação da nova password). Tem ainda uma secção de aparência com os
botões de tema claro/escuro, que por agora são apenas um marcador: a
troca de tema ainda não está implementada.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Label


class SettingsScreen(Screen):
    """Ecrã de alteração de username, password e tema."""

    # Escape volta ao início, tal como o botão "Back to home".
    BINDINGS = [
        Binding("escape", "home", "Back"),
    ]

    def compose(self) -> ComposeResult:
        """Constrói o formulário de definições."""
        user = self.app.current_user

        yield Header(show_clock=True)
        with VerticalScroll(id="settings-box"):
            yield Label("Settings", id="settings-title")

            # --- Conta: alterar o username ---
            yield Label("ACCOUNT", classes="settings-section")
            yield Label("Username", classes="settings-label")
            yield Input(
                value=user.username,
                placeholder="Username",
                id="settings-name",
            )
            yield Button("Change username", id="settings-save-name", variant="primary")
            yield Label("", id="settings-name-msg")

            # --- Conta: alterar a password ---
            yield Label("New password", classes="settings-label")
            yield Input(
                placeholder="New password",
                password=True,
                id="settings-new-pwd",
            )
            yield Label("Confirm new password", classes="settings-label")
            yield Input(
                placeholder="Confirm new password",
                password=True,
                id="settings-confirm-pwd",
            )
            yield Button("Change password", id="settings-save-pwd", variant="primary")
            yield Label("", id="settings-pwd-msg")

            # --- Aparência: botões de tema (ainda sem funcionalidade) ---
            yield Label("APPEARANCE", classes="settings-section")
            yield Label("Theme (dark is the default)", classes="settings-label")
            with Horizontal(id="theme-buttons"):
                yield Button("Dark", id="theme-dark", variant="primary")
                yield Button("Light", id="theme-light")
            yield Label(
                "Theme switching is coming soon.",
                id="theme-msg",
            )

            yield Button("Back to home", id="settings-back")
        yield Footer()

    def on_mount(self) -> None:
        """Dá foco ao campo do username para se poder editar logo."""
        self.query_one("#settings-name", Input).focus()

    @on(Button.Pressed, "#settings-save-name")
    def _save_username(self, event: Button.Pressed) -> None:
        """Guarda o novo username, mostrando erro se não for válido."""
        name = self.query_one("#settings-name", Input).value
        msg = self.query_one("#settings-name-msg", Label)
        try:
            self.app.current_user.update_username(name)
        except ValueError as err:
            msg.update(f"[red]{err}[/red]")
            return
        msg.update("[green]Username updated.[/green]")

    @on(Button.Pressed, "#settings-save-pwd")
    def _save_password(self, event: Button.Pressed) -> None:
        """Guarda a nova password depois de validar a confirmação."""
        pwd = self.query_one("#settings-new-pwd", Input)
        confirm = self.query_one("#settings-confirm-pwd", Input)
        msg = self.query_one("#settings-pwd-msg", Label)

        if not pwd.value:
            msg.update("[red]Password is required[/red]")
            return
        if pwd.value != confirm.value:
            msg.update("[red]Passwords do not match[/red]")
            return

        try:
            self.app.current_user.update_password(pwd.value)
        except ValueError as err:
            msg.update(f"[red]{err}[/red]")
            return

        # Limpa os campos para não deixar a password visível no ecrã.
        pwd.value = ""
        confirm.value = ""
        msg.update("[green]Password updated.[/green]")

    @on(Button.Pressed, "#theme-dark")
    @on(Button.Pressed, "#theme-light")
    def _theme_clicked(self, event: Button.Pressed) -> None:
        """Botões de tema: por agora apenas avisam que ainda não funcionam."""
        self.query_one("#theme-msg", Label).update(
            "Theme switching is coming soon."
        )

    @on(Button.Pressed, "#settings-back")
    def _back(self, event: Button.Pressed) -> None:
        """Clicar no botão de voltar."""
        self.action_home()

    def action_home(self) -> None:
        """Volta ao ecrã principal já com os dados atualizados."""
        # Import local para evitar import circular entre os ecrãs.
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
