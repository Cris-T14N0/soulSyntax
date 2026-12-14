"""Modelo de utilizador.

Segue uma abordagem MVC simples: a classe User é a "model" e é também
responsável por ler e escrever os dados no ficheiro users.json,
que funciona como a nossa base de dados.
"""

import json

from models.paths import user_data_path

# Em execução normal, o ficheiro fica na raiz do projeto; no EXE, fica em AppData.
USERS_FILE = user_data_path("users.json")


class User:
    """Representa um utilizador com id, username, password e tradição.

    `most_prone_religion` guarda o id da religião/tradição com maior
    afinidade depois de o utilizador fazer o quiz (None se ainda não fez).
    `top_traditions` guarda o top 3 (id e percentagem) desse mesmo quiz.
    """

    def __init__(
        self,
        id: int,
        username: str,
        password: str,
        most_prone_religion: int | None = None,
        top_traditions: list[dict] | None = None,
    ):
        self.id = id
        self.username = username
        self.password = password
        self.most_prone_religion = most_prone_religion
        # Top 3 guardado no último quiz completo de afinidade. Cada item
        # tem apenas o id da tradição e a percentagem obtida.
        self.top_traditions = top_traditions or []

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
            "top_traditions": [],
        })
        cls._save(users)
        return cls(new_id, username, password, None, [])

    @staticmethod
    def _save(users: list[dict]) -> None:
        """Persist users and create the per-user data directory if needed."""
        USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
        USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")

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
                    user.get("top_traditions") or [],
                )
        raise ValueError("Invalid username or password")

    def set_affinity_result(self, top3: list[dict]) -> None:
        """Guarda o top 3 do último quiz completo de afinidade no JSON.

        Apenas os ids e as percentagens são persistidos; os nomes são
        novamente obtidos de ``religions.json`` quando o gráfico é montado.
        """
        top_traditions = [
            {
                "religion_id": item["religion_id"],
                "percentage": item.get("percentage", 0),
            }
            for item in top3[:3]
            if item.get("religion_id") is not None
        ]
        self.top_traditions = top_traditions
        self.most_prone_religion = (
            top_traditions[0]["religion_id"] if top_traditions else None
        )

        users = self.all()
        for user in users:
            if user.get("id") == self.id:
                user["most_prone_religion"] = self.most_prone_religion
                user["top_traditions"] = top_traditions
                break
        self._save(users)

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
        self._save(users)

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
        self._save(users)
