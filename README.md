# soulSyntax

Aplicação de terminal para questionários de afinidade religiosa, construída
com [Textual](https://textual.textualize.io/).

Os utilizadores podem criar uma conta ou iniciar sessão, responder a um
questionário de 50 perguntas e descobrir qual das 19 tradições religiosas e
filosóficas é mais compatível com as suas respostas. Existe também um
questionário independente, com 19 perguntas, sobre textos sagrados e tradições
religiosas. Os dados são guardados localmente em ficheiros JSON, sem base de
dados externa. A interface e o conteúdo apresentado pela aplicação estão em
inglês.

## Funcionalidades

- Registo e início de sessão com dados guardados por utilizador.
- IDs de utilizador atribuídos automaticamente e de forma sequencial.
- Questionário de afinidade religiosa com 50 perguntas em 10 partes temáticas.
- **Quick Quiz** com 20 perguntas, repetível e sem guardar o resultado no perfil.
- Questionário de conhecimento com 19 perguntas e correção individual, sem
  alterar o perfil de afinidade.
- Comparação com 19 tradições religiosas e filosóficas.
- Resultados com percentagens, as três tradições mais compatíveis, a vencedora,
  análises teológicas, filosóficas e espirituais, e respostas em conflito.
- Gráfico horizontal do top 3 no ecrã inicial, com três barras na escala 0-100%.
- A tradição mais compatível é guardada no utilizador (`most_prone_religion`).
- O top 3 do último quiz completo é guardado em `top_traditions`.
- Atalhos de teclado: `F1`/`F2` na autenticação, `F1` no ecrã inicial e nos
  resultados, e `Escape` para cancelar um questionário.
- Código Python comentado, com comentários e docstrings maioritariamente em
  português europeu.

## Estrutura do projeto

```
soulSyntax/
├── main.py                 # Ponto de entrada (python main.py)
├── app.py                  # App Textual: guarda current_user e abre AuthScreen
├── styles.tcss             # Estilos Textual de todos os ecrãs
├── users.json              # Base de dados local de utilizadores (ignorada pelo Git)
├── religions.json          # As 19 tradições e respetivas descrições
├── quizzes.json            # Definição dos questionários, opções e pesos
├── models/
│   ├── user.py             # Modelo de utilizador e persistência em users.json
│   ├── religion.py         # Modelo de tradição e acesso a religions.json
│   ├── quizz.py            # Leitura e cálculo dos resultados dos questionários
│   ├── chart.py            # Gráfico horizontal do top 3 na HomeScreen
│   ├── sacred_texts.py     # Fachada e CLI dos provedores de textos sagrados
│   └── books/              # Provedores de livros e APIs de textos sagrados
│       ├── base.py         # Book, Passage, Provider (ABC) e fábrica
│       ├── http.py         # Cliente HTTP e fallback urllib
│       ├── html.py         # Limpeza de HTML e parser MediaWiki
│       ├── mediawiki.py    # Wikisource e Wikipédia
│       ├── gutenberg.py    # Project Gutenberg e textos chineses
│       └── providers.py    # Bíblia, Alcorão, Gita, Sefaria, BaniDB, SuttaCentral, Bahá'í
└── screens/
    ├── auth_screen.py      # Início de sessão e registo
    ├── home_screen.py      # Painel, perfil, questionários e saída
    ├── books_screen.py     # Consulta de livros, capítulos e passagens
    ├── settings_screen.py  # Alteração da conta e da aparência
    ├── quiz_screen.py      # Apresentação individual das perguntas
    └── result_screen.py    # Ranking, análises e correções
```

## Configuração

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install textual
```

## Executar

```bash
python main.py
```

## Criar executável Windows

Num computador Windows com Python 3.12 e o iniciador `py`, abre o PowerShell na
pasta do projeto e executa:

```powershell
.\build_windows.ps1
```

O script cria um executável de consola autónomo em `dist\soulSyntax.exe` e
inclui o Textual, os ficheiros JSON e os estilos. O utilizador final não precisa
de instalar Python. Os dados das contas ficam em
`%LOCALAPPDATA%\soulSyntax\users.json` e mantêm-se entre atualizações do EXE.

Também é possível iniciar a compilação no GitHub em **Actions > Build Windows
executable > Run workflow** e descarregar o artefacto `soulSyntax-windows`.

## Fluxo da aplicação

1. `main.py` inicia `soulSyntax`, a aplicação Textual.
2. Ao arrancar, a aplicação abre `AuthScreen`.
3. **Register** cria um utilizador em `users.json` com um `id` sequencial.
   **Log in** valida as credenciais e carrega o utilizador.
4. Após a autenticação, o utilizador é guardado em `app.current_user` e a
   aplicação muda para `HomeScreen`.
5. No ecrã inicial é possível iniciar o questionário de afinidade (disponível
   enquanto ainda não existir um resultado), jogar o **Quick Quiz**, fazer o
   **Knowledge Quiz** ou terminar a sessão.
6. As respostas são registadas e, no fim, `Quizz.score()` calcula o ranking de
   afinidade ou a pontuação de conhecimento. Só o questionário completo de
   afinidade guarda a tradição vencedora e o top 3 no perfil. O **Quick Quiz**
   usa apenas perguntas marcadas com `quickQuizz`; o **Knowledge Quiz** compara
   cada resposta com a chave `correct`. Estes dois não guardam um vencedor nem
   alteram o gráfico da Home.
7. Ao regressar a `HomeScreen`, o perfil apresenta a tradição mais compatível.

## Guia dos ecrãs

### Autenticação

O primeiro ecrã contém os campos de nome e palavra-passe, além dos botões
**Log in** e **Register**. O registo cria um utilizador local com um ID
sequencial. O início de sessão valida as credenciais em `users.json`; após
autenticação bem-sucedida, abre-se o ecrã inicial. `F1` executa **Log in** e
`F2` executa **Register**.

### Ecrã inicial

O ecrã inicial dá as boas-vindas ao utilizador autenticado e mostra o perfil.
Antes de concluir o questionário completo de afinidade, indica que ainda não
há resultado e apresenta **Take the quiz**. Depois, mostra a tradição mais
compatível, um gráfico horizontal com o top 3 em barras de 0 a 100% e
apresenta **Retake quiz**. A barra lateral também contém **Quick Quiz**,
**Knowledge Quiz**, **Books**, **Settings** e **Log out**. Quando existem
livros disponíveis, a área principal apresenta sugestões relacionadas com a
tradição guardada. `F1` termina a sessão.

### Questionários de afinidade

**Take the quiz** e **Retake quiz** abrem o mesmo questionário de 50 perguntas.
As perguntas são apresentadas uma de cada vez; ao selecionar uma opção, a sua
chave é guardada e o ecrã avança. No fim, a aplicação compara as opções
escolhidas com os pesos atribuídos às 19 tradições. Só este questionário
completo guarda a tradição vencedora e o top 3 no perfil.

O **Quick Quiz** usa o mesmo cálculo de afinidade, mas filtra as perguntas e
mantém apenas as 20 que têm `"quickQuizz": true`. O resultado é exploratório e
não é guardado no perfil.

### Questionário de conhecimento

O **Knowledge Quiz** tem 19 perguntas sobre textos sagrados, origens e tradições
religiosas. Cada pergunta define em `quizzes.json` a chave da opção correta. O
resultado mostra a pontuação, a percentagem e, para cada pergunta, a resposta
escolhida e a resposta correta. Este questionário não altera o perfil de afinidade.

### Resultados

Os resultados usam três secções horizontais com scroll independente
(**Summary**, **Full ranking** / **Question review** e **Conflicting answers** /
**Performance by part**) e uma **Conclusion** por baixo. Nos resultados de
afinidade, o resumo mostra a tradição vencedora, o top 3 e as análises
teológica, filosófica e espiritual; as outras secções mostram o ranking
completo e até oito respostas em conflito. A percentagem é uma interpretação
dos pesos definidos, não uma medida da identidade religiosa. Nos resultados de
conhecimento, o resumo mostra a pontuação, a revisão de cada pergunta e o
desempenho por parte. Em terminais estreitos, as secções passam a ficar
empilhadas na vertical. **Back to home** ou `F1` regressa ao ecrã inicial.

### Livros

No ecrã **Books**, o utilizador escolhe uma tradição e consulta os livros,
capítulos e passagens disponíveis. A fonte é determinada pelo URL `book` em
`religions.json`. Os pedidos são executados em segundo plano para que o
carregamento não bloqueie a interface. Quando a fonte tem livros disponíveis,
o ecrã também sugere livros da tradição guardada no perfil. `Escape` regressa
ao ecrã inicial; `F2` e `F3` mudam de capítulo.

### Definições

Em **Settings**, o utilizador autenticado pode alterar o nome de utilizador ou
a palavra-passe. A alteração da palavra-passe exige confirmação. Os botões
**Dark** e **Light** mudam o tema da aplicação, e **Back to home** regressa ao
ecrã inicial. As alterações da conta são guardadas em `users.json`.

### Terminar sessão

**Log out** limpa o utilizador autenticado da memória e regressa ao ecrã de
autenticação. A conta e o resultado de afinidade guardados não são eliminados.

## Ficheiros de dados

Os ficheiros de dados são processados com o módulo padrão `json`. Os caminhos
são resolvidos relativamente ao código-fonte, pelo que a aplicação funciona
independentemente da pasta de onde é iniciada. `users.json` é lido e escrito;
`religions.json` e `quizzes.json` são usados como dados de referência.

### `users.json` (ignorado pelo Git)

```json
[
  {
    "id": 1,
    "username": "Cris",
    "password": "password",
    "most_prone_religion": 19,
    "top_traditions": [
      { "religion_id": 19, "percentage": 67 },
      { "religion_id": 16, "percentage": 56 },
      { "religion_id": 15, "percentage": 40 }
    ]
  }
]
```

- `id`: número inteiro único e sequencial.
- `most_prone_religion`: ID da tradição vencedora ou `null` se o questionário
  ainda não tiver sido concluído.
- `top_traditions`: top 3 do último quiz completo de afinidade, guardado como
  pares `religion_id`/`percentage`. Os nomes são obtidos novamente de
  `religions.json`. Contas antigas sem este campo continuam a funcionar, mas só
  mostram o gráfico depois de repetirem o quiz completo.
- Ficheiros em falta ou JSON inválido são tratados como ficheiros vazios.

### `religions.json`

Lista das 19 tradições:

```json
[
  {
    "id": 1,
    "name": "Christianity",
    "name_pt": "Cristianismo",
    "theology": "...",
    "philosophy": "...",
    "spirituality": "..."
  }
]
```

O campo `name` contém o nome em inglês apresentado na interface. `name_pt` é
mantido nos dados, mas não é usado atualmente pelos ecrãs.

### `quizzes.json`

Lista de questionários. Os questionários de afinidade usam `"mode": "affinity"`
(ou omitem `mode`) e cada opção tem um mapa `weights` de
`religion_id -> weight`. Os questionários de conhecimento usam
`"mode": "knowledge"` e cada pergunta tem a chave da opção `"correct"` em vez
de pesos. Uma pergunta pode ainda ter `"quickQuizz": true` para ser incluída no
**Quick Quiz**:

```json
[
  {
    "id": 1,
    "mode": "affinity",
    "title": "Religious Affinity Test",
    "description": "...",
    "questions": [
      {
        "id": 1,
        "quickQuizz": true,
        "part": "Part I — God and divinity",
        "text": "Which of these statements is closest to what you believe?",
        "options": [
          { "key": "A", "text": "...", "weights": { "1": 3, "2": 3, "8": 3 } }
        ]
      }
    ]
  },
  {
    "id": 2,
    "mode": "knowledge",
    "title": "Religious Texts and Cultures Quiz",
    "description": "...",
    "questions": [
      {
        "id": 1,
        "part": "Sacred texts",
        "text": "Which text is associated with Judaism?",
        "correct": "B",
        "options": [
          { "key": "A", "text": "..." },
          { "key": "B", "text": "..." }
        ]
      }
    ]
  }
]
```

## Modelos (estilo MVC)

- **User** (`models/user.py`): representa o utilizador autenticado e trata da
  persistência em `users.json` (`all`, `register`, `login`,
  `set_affinity_result`).
- **Religion** (`models/religion.py`): carrega `religions.json` (`all`, `get`).
- **Quizz** (`models/quizz.py`): carrega `quizzes.json` (`all`, `get`, `quick`)
  e calcula os dois tipos de resultado (`score`, `_score_knowledge`,
  `_contradictions`).
- **TopTraditionsChart** (`models/chart.py`): desenha o top 3 em barras
  horizontais com `rich.text.Text` e estilos definidos em `styles.tcss`.

Os ecrãs (`screens/`) são as vistas; a `App` coordena os componentes.

## Cálculo da afinidade

Para cada tradição, a aplicação calcula:

1. **Pontuação obtida**: soma dos pesos que as opções escolhidas pelo utilizador
   atribuem à tradição.
2. **Pontuação máxima possível**: soma do peso mais alto que a tradição poderia
   receber em cada pergunta.
3. **Percentagem**: `round(100 * raw_score / maximum_possible)`.

O ranking ordena as 19 tradições por percentagem; em caso de empate, usa o
nome. A vencedora é a tradição com a percentagem mais alta.

Uma **resposta em conflito** é uma pergunta em que a opção escolhida atribui à
tradição vencedora menos de metade do peso máximo que poderia receber nessa
pergunta. Estas respostas são apresentadas para mostrar onde as escolhas do
utilizador divergem da tradição mais compatível.

> As percentagens são uma interpretação da afinidade entre as respostas e as
> tradições; não representam uma probabilidade científica nem uma medida
> objetiva de pertença religiosa.

## Cálculo do conhecimento

O **Knowledge Quiz** compara cada resposta com a chave `"correct"` da pergunta.
O resultado contém o número de respostas certas, o total, a percentagem e os
detalhes de cada pergunta (resposta escolhida, resposta correta e indicação de
acerto). Este questionário não altera `most_prone_religion`.

## Formato dos resultados

`ResultScreen` usa três secções horizontais (empilhadas em terminais com menos
de 110 colunas) e uma conclusão por baixo:

- **Summary**: indicação de **Quick Quiz** quando aplicável, tradição
  vencedora, top 3 e análises teológica, filosófica e espiritual.
- **Full ranking**: o ranking completo com percentagens.
- **Conflicting answers**: até oito respostas em conflito.
- **Conclusion**: identifica a tradição mais compatível.

No **Knowledge Quiz**, a mesma estrutura apresenta:

- **Summary**: título, pontuação (`correct/total`) e percentagem.
- **Question review**: a correção de cada pergunta, com a resposta escolhida e
  a resposta correta.
- **Performance by part**: acertos e percentagem por parte do quiz.
- **Conclusion**: uma breve conclusão baseada na pontuação.

## Atalhos de teclado

| Ecrã          | Tecla    | Ação          |
|---------------|----------|---------------|
| AuthScreen    | `F1`     | Log in        |
| AuthScreen    | `F2`     | Register      |
| AuthScreen    | `Enter`  | Campo seguinte / Log in |
| HomeScreen    | `F1`     | Log out       |
| QuizScreen    | `Escape` | Cancelar o questionário |
| BooksScreen   | `Escape` | Regressar ao ecrã inicial |
| BooksScreen   | `F2`     | Capítulo anterior |
| BooksScreen   | `F3`     | Capítulo seguinte |
| ResultScreen  | `F1`     | Regressar ao ecrã inicial |

## Notas e limitações

- As palavras-passe são guardadas em texto simples em `users.json`, que é
  ignorado pelo Git. É aceitável para um projeto escolar local, mas não para
  utilização real; o próximo passo seria guardar hashes.
- `users.json` não é incluído no repositório porque contém dados dos
  utilizadores. Num clone novo, o ficheiro é criado no primeiro registo.
- Os estilos da interface estão definidos em `styles.tcss`.
