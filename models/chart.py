"""Gráfico horizontal do top 3 de tradições mais compatíveis.

O Textual não inclui um gráfico de barras empilhadas nativo, por isso o
gráfico é desenhado com ``rich.text.Text`` e caracteres de bloco. Cada
barra usa uma escala fixa de 0 a 100%, independente das restantes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from rich.style import Style
from rich.text import Text
from textual import events
from textual.widgets import Static

# Caracteres usados no preenchimento e no fundo de cada barra.
_BAR_FILLED = "█"
_BAR_EMPTY = "░"
_MAX_BARS = 3
# Largura fixa do texto da percentagem, incluindo o símbolo "%".
_PERCENTAGE_WIDTH = 4


@dataclass(frozen=True)
class ChartEntry:
    """Uma linha do gráfico: nome da tradição e percentagem (0-100)."""

    name: str
    percentage: int


def _clamp_percentage(value: object) -> int:
    """Converte e limita uma percentagem ao intervalo 0-100."""
    try:
        percentage = int(round(float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, percentage))


def _truncate(text: str, width: int) -> str:
    """Trunca um texto com reticências para caber na largura indicada."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[: width - 1] + "…"


class TopTraditionsChart(Static):
    """Mostra o top 3 em três barras horizontais na escala 0-100%."""

    COMPONENT_CLASSES = {
        "chart--title",
        "chart--label",
        "chart--value",
        "chart--track",
        "chart--bar-1",
        "chart--bar-2",
        "chart--bar-3",
    }

    def __init__(
        self,
        entries: Sequence[ChartEntry],
        *,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__("", id=id, classes=classes)
        self.entries = list(entries)[:_MAX_BARS]

    def _style(self, component: str) -> Style:
        """Devolve o estilo Rich definido em styles.tcss para um componente."""
        return self.get_component_rich_style(
            component, partial=True, default=Style()
        )

    def render(self) -> Text:
        """Desenha o título e as barras de acordo com a largura disponível."""
        output = Text(no_wrap=True, overflow="crop")
        if not self.entries:
            return output

        width = self.size.width
        if width <= 0:
            return output

        # Largura das etiquetas: metade do espaço, mas nunca menor que 1.
        # A linha tem dois espaços fixos: um antes e outro depois da barra.
        max_label = max(
            len(f"{index}. {entry.name}")
            for index, entry in enumerate(self.entries, start=1)
        )
        label_width = max(1, min(max_label, max(10, width // 2)))
        bar_width = width - label_width - _PERCENTAGE_WIDTH - 2
        if bar_width < 3:
            label_width = max(1, width - _PERCENTAGE_WIDTH - 5)
            bar_width = width - label_width - _PERCENTAGE_WIDTH - 2
        if bar_width < 1:
            # Terminal muito estreito: esconde a etiqueta para preservar a barra.
            label_width = 0
            bar_width = max(1, width - _PERCENTAGE_WIDTH - 1)

        title_style = self._style("chart--title")
        label_style = self._style("chart--label")
        value_style = self._style("chart--value")
        track_style = self._style("chart--track")

        output.append("Top 3 traditions", style=title_style)
        output.append("\n\n")

        for index, entry in enumerate(self.entries, start=1):
            percentage = _clamp_percentage(entry.percentage)
            label = _truncate(f"{index}. {entry.name}", label_width)
            filled = round(bar_width * percentage / 100)
            if percentage > 0 and filled == 0:
                filled = 1
            filled = max(0, min(bar_width, filled))

            bar_style = self._style(
                f"chart--bar-{min(index, _MAX_BARS)}"
            )

            if label_width:
                output.append(label.ljust(label_width), style=label_style)
                output.append(" ")
            output.append(_BAR_FILLED * filled, style=bar_style)
            output.append(_BAR_EMPTY * (bar_width - filled), style=track_style)
            output.append(" ")
            output.append(f"{percentage:>3}%", style=value_style)

            # Pequeno espaçamento entre as barras.
            if index < len(self.entries):
                output.append("\n\n")

        return output

    def on_resize(self, event: events.Resize) -> None:
        """Redesenha o gráfico quando a largura do widget muda."""
        self.refresh()
