from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Static
from textual.containers import Horizontal


class WelcomeMenuApp(App):

    CSS = """
    Screen {
        layout: vertical;
        background: $surface;
    }

    #body-container {
        layout: horizontal;
        height: 1fr;
    }

    #main-space {
        width: 1fr;
        height: 100%;
        background: $boost;
        color: $text;
        padding: 2;
    }

    #right-bar {
        width: 35;
        height: 100%;
        background: $panel;
        color: $text;
        padding: 2;
        border-left: vkey $accent;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        
        with Horizontal(id="body-container"):
            yield Static(
                "Main Area\n\n"
                "Dashboard, quiz, etc...\n\n"
                "ctrl+q to quit (i think)", 
                id="main-space"
            )
            yield Static(
                "Right Bar\n\n"
                "Right bar content.\n\n"
                "Idk what to have here.", 
                id="right-bar"
            )
            
        yield Footer()

    def action_quit(self) -> None:
        self.exit()


if __name__ == "__main__":
    app = WelcomeMenuApp()
    app.run()