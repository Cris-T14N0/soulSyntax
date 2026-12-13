"""Aplicação principal do soulSyntax.

Cria a janela Textual, guarda o utilizador autenticado e gere
a navegação entre os ecrãs (login -> home -> login).
"""

from textual.app import App

from models.paths import resource_path
from screens.auth_screen import AuthScreen


class soulSyntax(App):
    """App Textual que arranca no ecrã de autenticação."""

    TITLE = "soulSyntax Quiz"
    CSS_PATH = str(resource_path("styles.tcss"))

    def __init__(self):
        super().__init__()
        # Utilizador autenticado; fica None enquanto ninguém faz login.
        # Os ecrãs acedem a este valor através de self.app.current_user.
        self.current_user = None

    def on_mount(self) -> None:
        # Assim que a app arranca, mostra o ecrã de login/registo.
        self.push_screen(AuthScreen())
