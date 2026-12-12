"""Modelo de utilizador.

Segue uma abordagem MVC simples: a classe User é a "model" e é também
responsável por ler e escrever os dados no ficheiro users.json,
que funciona como a nossa base de dados.
"""

import json
from pathlib import Path

# Caminho para o users.json, na raiz do projeto.
# É calculado a partir da localização deste ficheiro para funcionar
# independentemente da pasta a partir da qual a app é executada.
USERS_FILE = Path(__file__).resolve().parent.parent / "users.json"


class User:
    """Representa um utilizador com id, username, password e tradição.

    `most_prone_religion` guarda o id da religião/tradição com maior
    afinidade depois de o utilizador fazer o quiz (None se ainda não fez).
    """

    def __init__(
        self,
        id: int,
        username: str,
        password: str,
        most_prone_religion: int | None = None,
    ):
        self.id = id
        self.username = username
        self.password = password
        self.most_prone_religion = most_prone_religion

    @staticmethod
    def all() -> list[dict]:
        """Devolve a lista de todos os utilizadores guardados no JSON.

        Se o ficheiro ainda não existir (por exemplo num clone novo do
        projeto, já que o users.json está no .gitignore) ou estiver
        inválido, devolve uma lista vazia em vez de rebentar.
        """
        if not USERS_FILE.exists():
            return []
        with USERS_FILE.open("r", encoding="utf-8") as file:
            try:
                return json.load(file)
            except json.JSONDecodeError:
                return []

    @classmethod
    def register(cls, username: str, password: str) -> "User":
        """Cria um novo utilizador e grava-o no users.json.

        Levanta ValueError se os campos estiverem vazios ou se o
        username já existir (erros mostrados na UI do login).
        """
        # Remove espaços acidentais à volta do username.
        username = username.strip()
        if not username or not password:
            raise ValueError("Username and password are required")

        users = cls.all()

        # Não permitir dois utilizadores com o mesmo username.
        if any(user["username"] == username for user in users):
            raise ValueError("Username already exists")

        # Gera um id sequencial: o maior id existente + 1 (ou 1 se vazio).
        new_id = max((user.get("id", 0) for user in users), default=0) + 1

        # Acrescenta o novo registo e reescreve o ficheiro todo.
        users.append({
            "id": new_id,
            "username": username,
            "password": password,
            "most_prone_religion": None,
        })
        USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")
        return cls(new_id, username, password, None)

    @classmethod
    def login(cls, username: str, password: str) -> "User":
        """Valida as credenciais e devolve o utilizador correspondente.

        Levanta ValueError se o par username/password não coincidir
        com nenhum registo guardado.
        """
        for user in cls.all():
            if user["username"] == username.strip() and user["password"] == password:
                return cls(
                    user.get("id", 0),
                    user["username"],
                    user["password"],
                    user.get("most_prone_religion"),
                )
        raise ValueError("Invalid username or password")

    def set_most_prone_religion(self, religion_id: int) -> None:
        """Guarda a tradição mais compatível deste utilizador no JSON."""
        self.most_prone_religion = religion_id
        users = self.all()
        for user in users:
            if user.get("id") == self.id:
                user["most_prone_religion"] = religion_id
                break
        USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")

    def update_username(self, username: str) -> None:
        """Troca o username deste utilizador e grava a alteração no JSON.

        Levanta ValueError se o username ficar vazio ou já pertencer a
        outro utilizador (erros mostrados no ecrã de definições).
        """
        username = username.strip()
        if not username:
            raise ValueError("Username is required")

        users = self.all()

        # O username tem de ser único; o próprio utilizador pode mantê-lo.
        if any(
            user.get("id") != self.id and user["username"] == username
            for user in users
        ):
            raise ValueError("Username already exists")

        self.username = username
        for user in users:
            if user.get("id") == self.id:
                user["username"] = username
                break
        USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")

    def update_password(self, password: str) -> None:
        """Troca a password deste utilizador e grava a alteração no JSON."""
        if not password:
            raise ValueError("Password is required")

        self.password = password
        users = self.all()
        for user in users:
            if user.get("id") == self.id:
                user["password"] = password
                break
        USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")
