from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static


class HomeScreen(Screen):
    def compose(self) -> ComposeResult:
        #user = self.app.current_user
        yield Header(show_clock=True)
        with Horizontal(id="body-container"):
            yield Static(
                #f"Welcome, {user.name}!\n\nDashboard, quiz, etc...",
                f"Welcome, name!\n\nDashboard, quiz, etc...",
                id="main-space",
            )
            with Vertical(id="right-bar"):
                yield Static(
                    "Profile\n\n"
                    #f"Name: {user.name}\n"
                    f"Name: name\n"
                    #f"Most prone religion: {user.most_prone_religion or 'not taken the quiz yet'}"
                    f"Most prone religion: not taken the quiz yet"
                )
                yield Button("Log out", id="logout", variant="error")
        yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "logout":
            from screens.auth_screen import AuthScreen

            #self.app.current_user = None
            self.app.switch_screen(AuthScreen())