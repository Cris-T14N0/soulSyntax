# from typing import Optional

# from textual.app import App

# from models.user import User
# from screens.auth_screen import AuthScreen
# from storage.user_store import UserStore

from textual.app import App

from screens.auth_screen import AuthScreen

class soulSyntax(App):
    TITLE = "soulSyntax Quiz"
    CSS_PATH = "styles.tcss"

    def __init__(self):
        super().__init__()
        # self.store = UserStore()
        # self.current_user: Optional[User] = None
        self.current_user = None

    def on_mount(self) -> None:
        self.push_screen(AuthScreen())