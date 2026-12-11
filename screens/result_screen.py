"""Ecrã de resultados do quiz de afinidade religiosa.

Mostra o ranking das 20 tradições, as percentagens de afinidade, o top 3,
as análises da tradição vencedora, as contradições detetadas e a
conclusão final.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static


class ResultScreen(Screen):
    """Apresenta o resultado do cálculo de afinidade."""

    BINDINGS = [
        Binding("f1", "home", "Início"),
    ]

    def __init__(self, result: dict, quick: bool = False):
        super().__init__()
        # Resultado calculado por Quizz.score().
        self.result = result
        # Indica se veio do Quick Quizz (20 perguntas, não persistido).
        self.quick = quick

    def compose(self) -> ComposeResult:
        """Constrói o texto do resultado e o botão para voltar."""
        ranking = self.result["ranking"]
        winner = self.result["winner"]

        lines = []
        if self.quick:
            lines.append("[b]Quick Quizz — 20 perguntas[/b]")
            lines.append(
                "Resultado exploratório: não altera o teu perfil."
            )
            lines.append("")
        if winner:
            lines.append(
                f"Tradição mais compatível: [b]{winner['name_pt']}[/b] "
                f"({winner['percentage']}% de afinidade)"
            )
        lines.append("")

        # Top 3
        lines.append("[b]Top 3[/b]")
        for position, item in enumerate(self.result["top3"], start=1):
            lines.append(f"{position}. {item['name_pt']} — {item['percentage']}%")
        lines.append("")

        # Análises da tradição vencedora
        if winner:
            lines.append("[b]Análise teológica[/b]")
            lines.append(winner["theology"])
            lines.append("")
            lines.append("[b]Análise filosófica[/b]")
            lines.append(winner["philosophy"])
            lines.append("")
            lines.append("[b]Análise espiritual[/b]")
            lines.append(winner["spirituality"])
            lines.append("")

        # Ranking completo das 20 tradições
        lines.append("[b]Top 20[/b]")
        for position, item in enumerate(ranking, start=1):
            lines.append(f"{position}. {item['name_pt']} — {item['percentage']}%")
        lines.append("")

        # Contradições (perguntas onde a tradição vencedora teve pouca afinidade)
        lines.append("[b]Contradições[/b]")
        conflicts = self.result["contradictions"]
        if conflicts:
            for conflict in conflicts[:8]:
                lines.append(f"- P{conflict['question_id']}: {conflict['text']}")
        else:
            lines.append("Nenhuma contradição relevante encontrada.")
        lines.append("")

        # Conclusão
        if winner:
            lines.append("[b]Conclusão[/b]")
            lines.append(
                f"As tuas respostas apresentam maior afinidade com "
                f"{winner['name_pt']}. Isto é uma interpretação das tuas "
                f"respostas, não uma medida objetiva de pertença religiosa."
            )

        yield Header(show_clock=True)
        with Vertical(id="result-container"):
            # O ranking fica numa área com scroll...
            with VerticalScroll(id="result-box"):
                yield Static("\n".join(lines), id="result-text")
            # ...e o botão fica sempre visível por baixo.
            yield Button("Voltar ao início", id="home", variant="primary")
        yield Footer()

    @on(Button.Pressed, "#home")
    def _home(self, event: Button.Pressed) -> None:
        """Clicar no botão de voltar."""
        self.action_home()

    def action_home(self) -> None:
        """Volta ao ecrã principal já com a religião guardada."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
