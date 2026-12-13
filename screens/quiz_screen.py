"""Ecrã do questionário.

Mostra uma pergunta de cada vez (com as respetivas opções como botões).
As respostas são guardadas em memória; no fim, o modelo Quizz calcula o
resultado (ranking de afinidade ou pontuação de conhecimento) e o
ResultScreen apresenta-o.
"""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Label, Static

from models.quizz import Quizz
from screens.result_screen import ResultScreen


class QuizScreen(Screen):
    """Percorre as perguntas do quiz e recolhe as respostas."""

    # Escape volta ao início sem guardar resultado.
    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
    ]

    def __init__(self, quick: bool = False, quiz_id: int = 1):
        super().__init__()
        # A variante rápida usa só as perguntas marcadas com quickQuizz.
        self.quick = quick
        self.quiz = Quizz.quick(quiz_id) if quick else Quizz.get(quiz_id)
        self.index = 0
        # answers: {id_pergunta: chave_da_opcao}
        self.answers = {}

    @property
    def question(self) -> dict:
        """Pergunta atual."""
        return self.quiz.questions[self.index]

    def compose(self) -> ComposeResult:
        """Constrói o ecrã com a pergunta atual e as suas opções."""
        question = self.question
        total = len(self.quiz.questions)

        yield Header(show_clock=True)
        with VerticalScroll(id="quiz-box"):
            yield Label(self.quiz.title, id="quiz-title")
            yield Label(f"Question {self.index + 1} of {total}", id="quiz-progress")
            yield Label(question["part"], id="quiz-part")
            yield Static(question["text"], id="quiz-question")
            # Cada opção é um botão; o id guarda a chave da opção (A, B, ...).
            for option in question["options"]:
                yield Button(
                    f"{option['key']}) {option['text']}",
                    id=f"opt-{option['key']}",
                    classes="option",
                )
        yield Footer()

    @on(Button.Pressed)
    def _answer(self, event: Button.Pressed) -> None:
        """Guarda a resposta e avança para a próxima pergunta."""
        button_id = event.button.id or ""
        if not button_id.startswith("opt-"):
            return

        key = button_id[len("opt-"):]
        self.answers[self.question["id"]] = key

        if self.index + 1 < len(self.quiz.questions):
            # Ainda há perguntas: avança e reconstrói o ecrã.
            self.index += 1
            self.refresh(recompose=True)
        else:
            # Era a última pergunta: calcula e mostra o resultado.
            self._finish()

    def _finish(self) -> None:
        """Calcula o resultado e, no quiz de afinidade, guarda a tradição."""
        result = self.quiz.score(self.answers)
        if result.get("mode") == "knowledge":
            # O quiz de conhecimento não altera o perfil do utilizador.
            self.app.push_screen(ResultScreen(result))
            return
        winner = result["winner"]
        # O Quick Quizz é exploratório: não altera o perfil do utilizador.
        if winner and not self.quick:
            # Grava o id da religião mais compatível no users.json.
            self.app.current_user.set_most_prone_religion(winner["religion_id"])
        self.app.push_screen(ResultScreen(result, quick=self.quick))

    def action_cancel(self) -> None:
        """Cancela o quiz e volta ao ecrã principal."""
        from screens.home_screen import HomeScreen

        self.app.switch_screen(HomeScreen())
