"""Ecrã de resultados dos quizzes.

Nos quizzes de afinidade mostra o ranking das tradições, percentagens,
top 3, análises da vencedora e contradições. Nos quizzes de conhecimento
mostra a pontuação e a correção de cada pergunta.
"""

from rich.markup import escape
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static


class ResultScreen(Screen):
    """Apresenta o resultado de um quiz de afinidade ou conhecimento."""

    BINDINGS = [
        Binding("f1", "home", "Home"),
    ]

    def __init__(self, result: dict, quick: bool = False):
        super().__init__()
        # Resultado calculado por Quizz.score().
        self.result = result
        # Indica se veio do Quick Quizz (20 perguntas, não persistido).
        self.quick = quick

    def compose(self) -> ComposeResult:
        """Constrói o texto do resultado e o botão para voltar."""
        if self.result.get("mode") == "knowledge":
            # Este resultado não tem ranking, por isso usa uma composição própria.
            yield from self._compose_knowledge()
            return

        ranking = self.result["ranking"]
        winner = self.result["winner"]

        lines = []
        if self.quick:
            lines.append("[b]Quick Quiz — 20 questions[/b]")
            lines.append("Exploratory result: it does not change your profile.")
            lines.append("")
        if winner:
            lines.append(
                f"Most compatible tradition: [b]{winner['name']}[/b] "
                f"({winner['percentage']}% affinity)"
            )
        lines.append("")

        # Top 3
        lines.append("[b]Top 3[/b]")
        for position, item in enumerate(self.result["top3"], start=1):
            lines.append(f"{position}. {item['name']} — {item['percentage']}%")
        lines.append("")

        # Análises da tradição vencedora
        if winner:
            lines.append("[b]Theological analysis[/b]")
            lines.append(winner["theology"])
            lines.append("")
            lines.append("[b]Philosophical analysis[/b]")
            lines.append(winner["philosophy"])
            lines.append("")
            lines.append("[b]Spiritual analysis[/b]")
            lines.append(winner["spirituality"])
            lines.append("")

        # Ranking completo das tradições
        lines.append("[b]Full ranking[/b]")
        for position, item in enumerate(ranking, start=1):
            lines.append(f"{position}. {item['name']} — {item['percentage']}%")
        lines.append("")

        # Contradições (perguntas onde a tradição vencedora teve pouca afinidade)
        lines.append("[b]Conflicting answers[/b]")
        conflicts = self.result["contradictions"]
        if conflicts:
            for conflict in conflicts[:8]:
                lines.append(f"- Q{conflict['question_id']}: {conflict['text']}")
        else:
            lines.append("No significant conflicts were found.")
        lines.append("")

        # Conclusão
        if winner:
            lines.append("[b]Conclusion[/b]")
            lines.append(
                f"Your answers show the strongest affinity with "
                f"{winner['name']}. This is an interpretation of your "
                f"answers, not an objective measure of religious belonging."
            )

        yield Header(show_clock=True)
        with Vertical(id="result-container"):
            # O ranking fica numa área com scroll...
            with VerticalScroll(id="result-box"):
                yield Static("\n".join(lines), id="result-text")
            # ...e o botão fica sempre visível por baixo.
            yield Button("Back to home", id="home", variant="primary")
        yield Footer()

    def _compose_knowledge(self) -> ComposeResult:
        """Constrói o resultado de um quiz de conhecimento."""
        correct = self.result.get("correct", 0)
        total = self.result.get("total", 0)
        percentage = self.result.get("percentage", 0)

        lines = [
            f"[b]{escape(self.result.get('title', 'Knowledge Quiz'))}[/b]",
            f"Score: [b]{correct}/{total}[/b] correct answers ({percentage}%).",
            "",
        ]

        if percentage == 100:
            lines.append("Perfect score! You know these texts and traditions very well.")
        elif percentage >= 70:
            lines.append("Excellent work! You have a strong foundation in these texts and traditions.")
        elif percentage >= 40:
            lines.append("A good start. Explore the Books section to learn more.")
        else:
            lines.append("Keep exploring: the Books section contains texts from these traditions.")
        lines.append("")

        # Escapar o conteúdo do JSON impede que colchetes sejam interpretados como markup Rich.
        for detail in self.result.get("details", []):
            if detail.get("is_correct"):
                lines.append(
                    f"[green]Correct[/green] — [b]Q{detail['question_id']}[/b]: "
                    f"{escape(detail['text'])}"
                )
                lines.append(f"Your answer: {escape(detail['chosen_text'])}")
            else:
                lines.append(
                    f"[red]Incorrect[/red] — [b]Q{detail['question_id']}[/b]: "
                    f"{escape(detail['text'])}"
                )
                lines.append(f"Your answer: {escape(detail['chosen_text'])}")
                lines.append(
                    f"Correct answer: {escape(detail['correct_text'])}"
                )
            lines.append("")

        yield Header(show_clock=True)
        with Vertical(id="result-container"):
            with VerticalScroll(id="result-box"):
                yield Static("\n".join(lines), id="result-text")
            yield Button("Back to home", id="home", variant="primary")
        yield Footer()

    @on(Button.Pressed, "#home")
    def _home(self, event: Button.Pressed) -> None:
        """Clicar no botão de voltar."""
        self.action_home()

    def action_home(self) -> None:
        """Volta ao ecrã principal já com a religião guardada."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
