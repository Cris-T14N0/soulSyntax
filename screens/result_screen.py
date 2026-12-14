"""Ecrã de resultados dos quizzes.

Nos quizzes de afinidade mostra o resumo, o top 3, as análises da vencedora,
o ranking completo e as respostas em conflito. Nos quizzes de conhecimento
mostra a pontuação, a revisão de cada pergunta e o desempenho por parte.
Os dois formatos usam três secções horizontais e uma conclusão por baixo.
"""

from rich.table import Table
from rich.text import Text
from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

# Abaixo desta largura as três secções passam a ficar empilhadas.
_NARROW_WIDTH = 110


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
        """Constrói o resultado de acordo com o tipo de quiz."""
        if self.result.get("mode") == "knowledge":
            yield from self._compose_knowledge()
        else:
            yield from self._compose_affinity()

    def _compose_affinity(self) -> ComposeResult:
        """Constrói o resumo de um quiz de afinidade."""
        ranking = self.result.get("ranking") or []
        winner = self.result.get("winner")

        summary_blocks = [
            Static(self._affinity_header(), classes="result-block"),
            Static(
                self._top3_block(self.result.get("top3") or []),
                classes="result-block",
            ),
        ]
        if winner:
            for label, key in (
                ("Theological analysis", "theology"),
                ("Philosophical analysis", "philosophy"),
                ("Spiritual analysis", "spirituality"),
            ):
                summary_blocks.append(
                    Static(
                        self._analysis_block(label, winner.get(key, "")),
                        classes="result-block",
                    )
                )

        sections = [
            self._section("Summary", summary_blocks),
            self._section(
                "Full ranking",
                [
                    Static(
                        self._ranking_table(ranking),
                        id="result-ranking",
                    )
                ],
            ),
            self._section(
                "Conflicting answers",
                [
                    Static(
                        self._conflicts_text(
                            self.result.get("contradictions") or []
                        ),
                        id="result-conflicts",
                    )
                ],
            ),
        ]
        conclusion = [
            Static("Conclusion", classes="result-conclusion-title"),
            Static(
                self._affinity_conclusion(winner),
                id="result-conclusion-text",
            ),
        ]
        yield from self._compose_result_layout(sections, conclusion)

    def _compose_knowledge(self) -> ComposeResult:
        """Constrói o resumo de um quiz de conhecimento."""
        details = self.result.get("details") or []
        sections = [
            self._section(
                "Summary",
                [
                    Static(
                        self._knowledge_header(),
                        classes="result-block",
                    )
                ],
            ),
            self._section(
                "Question review",
                [
                    Static(
                        self._knowledge_review(details),
                        id="result-review",
                    )
                ],
            ),
            self._section(
                "Performance by part",
                [
                    Static(
                        self._knowledge_parts(details),
                        id="result-parts",
                    )
                ],
            ),
        ]
        conclusion = [
            Static("Conclusion", classes="result-conclusion-title"),
            Static(
                self._knowledge_conclusion(),
                id="result-conclusion-text",
            ),
        ]
        yield from self._compose_result_layout(sections, conclusion)

    def _compose_result_layout(
        self,
        sections: list[list[Static]],
        conclusion: list[Static],
    ) -> ComposeResult:
        """Monta as três secções, a conclusão e o botão de regresso."""
        yield Header(show_clock=True)
        with Vertical(id="result-container"):
            with Horizontal(id="result-sections"):
                for index, blocks in enumerate(sections, start=1):
                    with VerticalScroll(
                        id=f"result-section-{index}",
                        classes="result-section",
                    ):
                        yield from blocks
            with Vertical(id="result-conclusion"):
                yield from conclusion
            yield Button("Back to home", id="home", variant="primary")
        yield Footer()

    @staticmethod
    def _section(title: str, blocks: list[Static]) -> list[Static]:
        """Cria uma secção com título e os respetivos blocos de conteúdo."""
        return [Static(title, classes="result-section-title"), *blocks]

    def _affinity_header(self) -> Text:
        """Cabeçalho da secção Summary de um quiz de afinidade."""
        text = Text()
        if self.quick:
            text.append("Quick Quiz — 20 questions", style="bold")
            text.append(
                "\nExploratory result: it does not change your profile.",
                style="dim",
            )
        else:
            title = self.result.get("title", "Religious Affinity Quiz")
            total = self.result.get("total_questions")
            if total is not None:
                text.append(f"{title} — {total} questions", style="bold")
            else:
                text.append(title, style="bold")

        text.append("\n\n")
        winner = self.result.get("winner")
        if winner:
            text.append("Most compatible tradition: ")
            text.append(winner.get("name", "Unknown"), style="bold")
            text.append(f" ({winner.get('percentage', 0)}% affinity)")
        else:
            text.append(
                "No compatible tradition could be determined.",
                style="dim",
            )
        return text

    def _top3_block(self, top3: list[dict]) -> Text:
        """Lista as três tradições mais compatíveis."""
        text = Text("Top 3\n", style="bold")
        if not top3:
            text.append("No ranking available.", style="dim")
            return text

        for position, item in enumerate(top3, start=1):
            if position > 1:
                text.append("\n")
            text.append(f"{position}. ", style="bold")
            text.append(item.get("name", "Unknown"))
            text.append(f" — {item.get('percentage', 0)}%")
        return text

    @staticmethod
    def _analysis_block(title: str, body: str) -> Text:
        """Cria um bloco de análise com título e parágrafo."""
        text = Text(title, style="bold")
        text.append("\n")
        text.append(body or "No analysis available.")
        return text

    @staticmethod
    def _ranking_table(ranking: list[dict]) -> Table | Text:
        """Constrói a tabela do ranking completo."""
        if not ranking:
            return Text("No ranking available.", style="dim")

        table = Table(
            box=None,
            show_header=True,
            expand=True,
            header_style="bold",
            padding=(0, 1),
        )
        table.add_column("#", justify="right", width=3, style="bold")
        table.add_column("Tradition", ratio=1, overflow="fold")
        table.add_column("Affinity", justify="right", width=5)
        for position, item in enumerate(ranking, start=1):
            table.add_row(
                str(position),
                item.get("name", "Unknown"),
                f"{item.get('percentage', 0)}%",
            )
        return table

    @staticmethod
    def _conflicts_text(conflicts: list[dict]) -> Text:
        """Constrói a lista de respostas em conflito."""
        text = Text()
        if not conflicts:
            text.append("No significant conflicts were found.", style="dim")
            return text

        for index, conflict in enumerate(conflicts[:8]):
            if index:
                text.append("\n\n")
            text.append("• ", style="bold")
            text.append(f"Q{conflict.get('question_id', '?')}", style="bold")
            text.append(": ")
            text.append(conflict.get("text", ""))
        return text

    def _affinity_conclusion(self, winner: dict | None) -> Text:
        """Mensagem final de um resultado de afinidade."""
        text = Text()
        if winner:
            text.append("Your answers show the strongest affinity with ")
            text.append(winner.get("name", "Unknown"), style="bold")
            text.append(
                ". This is an interpretation of your answers, not an "
                "objective measure of religious belonging."
            )
        else:
            text.append(
                "No conclusion could be drawn from this result.",
                style="dim",
            )
        return text

    def _knowledge_header(self) -> Text:
        """Cabeçalho da secção Summary do quiz de conhecimento."""
        correct = self.result.get("correct", 0)
        total = self.result.get("total", 0)
        percentage = self.result.get("percentage", 0)

        text = Text(self.result.get("title", "Knowledge Quiz"), style="bold")
        text.append("\nScore: ")
        text.append(f"{correct}/{total}", style="bold")
        text.append(f" correct answers ({percentage}%).")
        return text

    @staticmethod
    def _knowledge_review(details: list[dict]) -> Text:
        """Revisão de cada pergunta do quiz de conhecimento."""
        text = Text()
        if not details:
            text.append("No answers available.", style="dim")
            return text

        for index, detail in enumerate(details):
            if index:
                text.append("\n\n")
            is_correct = detail.get("is_correct", False)
            text.append(
                "Correct" if is_correct else "Incorrect",
                style="bold green" if is_correct else "bold red",
            )
            text.append(f" — Q{detail.get('question_id', '?')}: ")
            text.append(detail.get("text", ""))
            text.append("\nYour answer: ")
            text.append(detail.get("chosen_text", "No answer"))
            if not is_correct:
                text.append("\nCorrect answer: ")
                text.append(detail.get("correct_text", ""))
        return text

    @staticmethod
    def _knowledge_parts(details: list[dict]) -> Text:
        """Agrupa os resultados de conhecimento por parte do quiz."""
        groups: dict[str, list[int]] = {}
        for detail in details:
            part = detail.get("part") or "Other"
            stats = groups.setdefault(part, [0, 0])
            stats[1] += 1
            if detail.get("is_correct"):
                stats[0] += 1

        text = Text()
        if not groups:
            text.append("No part statistics available.", style="dim")
            return text

        for index, (part, (correct, total)) in enumerate(groups.items()):
            if index:
                text.append("\n\n")
            percentage = round(100 * correct / total) if total else 0
            text.append(part, style="bold")
            text.append(f"\n{correct}/{total} correct ({percentage}%)")
        return text

    def _knowledge_conclusion(self) -> Text:
        """Mensagem final de um resultado de conhecimento."""
        percentage = self.result.get("percentage", 0)
        if percentage == 100:
            message = (
                "Perfect score! You know these texts and traditions very well."
            )
        elif percentage >= 70:
            message = (
                "Excellent work! You have a strong foundation in these texts "
                "and traditions."
            )
        elif percentage >= 40:
            message = "A good start. Explore the Books section to learn more."
        else:
            message = (
                "Keep exploring: the Books section contains texts from these "
                "traditions."
            )
        return Text(message)

    def on_mount(self) -> None:
        """Aplica o layout responsivo depois de o ecrã estar montado."""
        self._apply_responsive_layout()

    def on_resize(self, event: events.Resize) -> None:
        """Alterna entre secções horizontais e verticais conforme a largura."""
        self._apply_responsive_layout(event.size.width)

    def _apply_responsive_layout(self, width: int | None = None) -> None:
        """Empilha as secções quando o terminal fica demasiado estreito."""
        if not self.is_mounted:
            return
        try:
            sections = self.query_one("#result-sections", Horizontal)
        except NoMatches:
            return
        current_width = self.size.width if width is None else width
        sections.set_class(current_width < _NARROW_WIDTH, "narrow")

    @on(Button.Pressed, "#home")
    def _home(self, event: Button.Pressed) -> None:
        """Clicar no botão de voltar."""
        self.action_home()

    def action_home(self) -> None:
        """Volta ao ecrã principal já com a religião guardada."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
