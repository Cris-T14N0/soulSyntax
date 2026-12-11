"""Ponto de entrada da aplicação soulSyntax.

Corre a app Textual a partir do terminal com: python main.py
"""

from app import soulSyntax

if __name__ == "__main__":
    # Só executa quando o ficheiro é corrido diretamente,
    # e não quando é importado por outro módulo.
    soulSyntax().run()
