# Roteiro de apresentação da aplicação soulSyntax

**Duração sugerida:** 12–15 minutos

**Formato:** apresentação oral acompanhada por uma demonstração no terminal

**Objetivo:** explicar o propósito da aplicação, a experiência de utilização e as decisões técnicas mais importantes.

Os textos da interface e das perguntas estão em inglês, tal como definidos no projeto. Este roteiro está em português europeu e os excertos de código são retirados ou resumidos fielmente do código existente.

## 1. Abertura: o que é a aplicação

**Dizer:**

> A soulSyntax é uma aplicação de terminal interativa, desenvolvida em Python com a biblioteca Textual. Permite criar uma conta local, responder a questionários sobre crenças e tradições e consultar textos associados a várias tradições religiosas e filosóficas.
>
> A aplicação tem dois objetivos diferentes: estimar afinidade entre as respostas e um conjunto de tradições, e testar conhecimentos através de respostas certas ou erradas. O resultado de afinidade é exploratório: não é um diagnóstico, não determina a identidade de ninguém e não mede cientificamente a pertença religiosa.

**Mostrar:** o ecrã de autenticação e, se possível, o ecrã inicial.

**Pontos a sublinhar:**

- É uma TUI, isto é, uma interface de utilizador em terminal, e não uma aplicação Web.
- Os dados da conta e dos questionários ficam em ficheiros JSON; não existe uma base de dados externa.
- A aplicação inclui 19 tradições religiosas e filosóficas, um questionário de afinidade com 50 perguntas, uma versão rápida com 20 perguntas e um questionário de conhecimento com 19 perguntas.

## 2. Como está organizada

**Dizer:**

> A organização separa a entrada da aplicação, os ecrãs, os modelos e os dados. Os ecrãs tratam da interação com a pessoa; os modelos tratam da leitura, validação e cálculo dos dados. A aplicação Textual coordena o estado global e a navegação.

**Mostrar:** a árvore de ficheiros na raiz do projeto.

```text
main.py                 entrada do programa
app.py                  aplicação Textual e utilizador ativo
screens/                autenticação, início, questionários, resultados, livros e definições
models/                 utilizador, tradições, questionários, gráfico e fornecedores de textos
religions.json          tradições, descrições e endereços das fontes de textos
quizzes.json            perguntas, opções, pesos e respostas corretas
styles.tcss             apresentação visual dos ecrãs
```

**Explicar:**

- `main.py` cria e executa a aplicação.
- `app.py` guarda a referência ao utilizador autenticado em `current_user` e abre o ecrã de autenticação.
- `screens/` contém as vistas. Os eventos dos botões e os atalhos chamam métodos que tratam da ação correspondente.
- `models/` contém a lógica e o acesso aos dados.
- `styles.tcss` concentra o estilo, separado do código Python.
- A arquitetura é semelhante a MVC, mas simples: os ecrãs funcionam como vistas, os modelos concentram dados e regras, e a classe da aplicação coordena o conjunto.

**Excerto: entrada e arranque** (`main.py` e `app.py`):

```python
from app import soulSyntax

if __name__ == "__main__":
    soulSyntax().run()
```

```python
class soulSyntax(App):
    TITLE = "soulSyntax Quiz"

    def __init__(self):
        super().__init__()
        self.current_user = None

    def on_mount(self) -> None:
        self.push_screen(AuthScreen())
```

**Dizer:**

> Quando a aplicação é iniciada, o Textual monta o primeiro ecrã. O utilizador fica inicialmente a `None`; depois de autenticar, os outros ecrãs consultam o estado partilhado em `self.app.current_user`.

## 3. Autenticação e persistência de contas

**Mostrar:** registo, início de sessão e, se for adequado, uma conta de demonstração.

**Dizer:**

> O ecrã de autenticação recolhe nome de utilizador e palavra-passe. O ecrã não manipula diretamente o ficheiro: delega essa responsabilidade ao modelo `User`. O modelo cria identificadores sequenciais, rejeita nomes repetidos e valida as credenciais no início de sessão.

**Excerto** (`models/user.py`):

```python
users = cls.all()
if any(user["username"] == username for user in users):
    raise ValueError("Username already exists")

new_id = max((user.get("id", 0) for user in users), default=0) + 1
users.append({
    "id": new_id,
    "username": username,
    "password": password,
    "most_prone_religion": None,
    "top_traditions": [],
})
cls._save(users)
```

**Explicar o fluxo:**

1. A pessoa seleciona **Register** ou **Log in**.
2. `AuthScreen` obtém os campos e chama `User.register()` ou `User.login()`.
3. O modelo devolve um objeto `User` ou levanta `ValueError` para uma entrada inválida.
4. Em caso de sucesso, o ecrã guarda o objeto em `app.current_user` e muda para `HomeScreen`.

Os dados incluem o identificador, o nome, a palavra-passe, a tradição mais compatível e o top 3 da última avaliação completa. O programa reescreve o ficheiro JSON quando guarda alterações. Se ainda não houver `users.json`, o primeiro registo cria o ficheiro.

**Limitação importante:** as palavras-passe são guardadas em texto simples. O ficheiro está excluído do Git, mas isso não equivale a proteção criptográfica. É uma limitação aceitável apenas no âmbito local/escolar descrito pelo projeto; uma versão destinada a utilização real deveria guardar hashes seguros de palavras-passe.

## 4. Ecrã inicial e navegação

**Mostrar:** a barra lateral e o perfil no ecrã inicial.

**Dizer:**

> O ecrã inicial apresenta uma saudação, o perfil e as ações disponíveis. Antes de existir um resultado completo, sugere iniciar o questionário de afinidade. Depois de o terminar, mostra a tradição vencedora e um gráfico horizontal do top 3.

O menu permite abrir o questionário completo, o questionário rápido, o de conhecimento, a consulta de livros e as definições. A ação de terminar sessão limpa `current_user` da memória e regressa ao ecrã de autenticação; não apaga a conta nem os resultados guardados.

**Explicar a navegação Textual:**

- `push_screen(...)` abre um ecrã por cima do atual, por exemplo, ao iniciar um questionário.
- `switch_screen(...)` substitui o ecrã atual, por exemplo, ao terminar sessão ou regressar ao início.
- Os ecrãs usam eventos como `@on(Button.Pressed, "#quiz")` e atalhos definidos em `BINDINGS`.

O gráfico é um widget próprio em `models/chart.py`. Usa `rich.text.Text` e caracteres de bloco para desenhar as barras, limitando os valores à escala de 0 a 100%. O estilo das barras é definido em `styles.tcss`.

## 5. Questionários: recolha das respostas

**Dizer:**

> As perguntas e opções não estão codificadas diretamente nos ecrãs. Estão em `quizzes.json`, o que permite alterar o conteúdo sem alterar a lógica da interface. `QuizScreen` carrega uma pergunta de cada vez e guarda as respostas apenas em memória durante a sessão do questionário.

**Excerto** (`screens/quiz_screen.py`):

```python
self.quiz = Quizz.quick(quiz_id) if quick else Quizz.get(quiz_id)
self.index = 0
self.answers: dict[int, str] = {}
```

Quando a pessoa escolhe uma opção, o identificador do botão contém a chave da opção, como `A` ou `C`. O ecrã guarda essa chave associada ao identificador da pergunta e avança. A tecla `Escape` cancela o questionário e regressa ao início sem guardar um resultado.

Há três variantes:

- **Afinidade completa:** questionário 1, com 50 perguntas em 10 partes temáticas. O resultado é guardado no perfil.
- **Questionário rápido:** usa o mesmo questionário e cálculo, mas mantém apenas as 20 perguntas com `"quickQuizz": true`. O resultado é exploratório e não altera o perfil.
- **Conhecimento:** questionário 2, com 19 perguntas em três partes. Cada pergunta tem a chave da resposta correta; o resultado não altera a afinidade guardada.

## 6. Como é calculada a afinidade

**Dizer:**

> Cada opção do questionário de afinidade tem um mapa de pesos por tradição. Quando a pessoa escolhe uma opção, esses pesos são somados às tradições correspondentes. A pontuação obtida é depois comparada com o máximo que cada tradição poderia ter recebido nas perguntas apresentadas.

**Mostrar:** um exemplo reduzido de `quizzes.json`:

```json
{
  "id": 1,
  "quickQuizz": true,
  "part": "Part I — God and divinity",
  "text": "Which of these statements is closest to what you believe?",
  "options": [
    {
      "key": "A",
      "text": "There is only one God, conscious, personal and creator of everything.",
      "weights": {"1": 3, "2": 3, "8": 3}
    }
  ]
}
```

As chaves de `weights` são identificadores de tradições convertidos de texto para número durante o cálculo. Por exemplo, a opção `A` acima contribui com 3 pontos para as tradições 1, 2 e 8.

**Excerto simplificado do cálculo** (`models/quizz.py`):

```python
if option["key"] == chosen:
    raw[religion_id] += weight

percentage = round(100 * score / max_score) if max_score else 0
```

Em termos matemáticos, para cada tradição:

```text
percentagem = arredondar(100 × soma dos pesos escolhidos / soma dos máximos por pergunta)
```

O programa ordena as tradições por percentagem decrescente; em caso de empate, ordena pelo nome. A primeira é a vencedora e as três primeiras formam o top 3. Uma resposta é assinalada como conflito se o peso escolhido para a tradição vencedora for inferior a metade do melhor peso que essa tradição podia receber nessa pergunta.

**Enfatizar a interpretação:**

> O resultado depende dos pesos configurados no ficheiro e das respostas dadas. A percentagem não é uma probabilidade, não é uma medida científica e não demonstra que alguém pertença a determinada religião.

## 7. Questionário de conhecimento e tipos de resultado

**Dizer:**

> O questionário de conhecimento usa uma regra diferente: compara cada chave escolhida com o campo `correct` da pergunta. A aplicação calcula o número de respostas certas e a percentagem, e mantém informação suficiente para rever cada resposta.

**Excerto** (`models/quizz.py`):

```python
correct = question.get("correct", "")
is_correct = chosen == correct
if is_correct:
    correct_count += 1
```

Os resultados são representados por dataclasses imutáveis em `models/quiz_result.py`, em vez de dicionários sem estrutura. `AffinityResult` contém ranking, top 3, vencedora e conflitos; `KnowledgeResult` contém pontuação e revisão das perguntas. `ResultScreen` verifica o tipo recebido e apresenta o formato adequado.

**Dizer:**

> Só o resultado de afinidade completo chama `set_affinity_result()`. O método guarda no perfil o identificador e a percentagem das três tradições, e atualiza `most_prone_religion`. Nem o questionário rápido nem o de conhecimento fazem essa atualização.

O ecrã de resultados apresenta, para afinidade, o resumo, o top 3, as análises teológica, filosófica e espiritual, a classificação completa e até oito conflitos. Para conhecimento, apresenta a pontuação, a revisão por pergunta e o desempenho por parte. Abaixo de 110 colunas, as secções passam de uma disposição horizontal para uma disposição vertical.

## 8. Consulta de livros e textos

**Mostrar:** abrir **Books**, selecionar uma tradição, um livro e um capítulo.

**Dizer:**

> A secção Books consulta fontes externas. O endereço da fonte está no campo `book` de cada tradição em `religions.json`. A classe `Religion` transforma esse endereço num fornecedor adequado, sem obrigar o ecrã a conhecer os detalhes de cada API.

**Excerto** (`models/religion.py` e `models/books/base.py`):

```python
@property
def provider(self) -> Provider | None:
    api_url = (self.book or "").strip()
    return provider_from_api_url(api_url) if api_url else None
```

Todos os fornecedores implementam a mesma interface: listar livros, listar capítulos e obter passagens. Os modelos comuns são `Book` e `Passage`; assim, o ecrã recebe dados com o mesmo formato, mesmo quando as fontes são diferentes.

As fontes estão organizadas em famílias, incluindo APIs JSON diretas, MediaWiki (Wikisource e Wikipédia) e Project Gutenberg/Gutendex. O fornecedor é escolhido pelo domínio do URL. Para fontes MediaWiki, a coleção tem de ser indicada por uma chave reconhecida, para evitar mostrar livros de outra tradição por engano.

**Explicar o trabalho em segundo plano:**

> As chamadas HTTP podem demorar. Por isso, o ecrã usa workers do Textual para carregar livros, capítulos e passagens sem bloquear a interface. Quando o pedido termina, o resultado é aplicado na thread da interface. Os identificadores de pedido permitem ignorar uma resposta antiga se a pessoa já tiver selecionado outra tradição ou capítulo.

O ecrã mantém caches em memória para livros e capítulos. As passagens formatadas usam uma cache LRU limitada a 64 capítulos; isto reduz pedidos repetidos e evita guardar indefinidamente conteúdo volumoso. O cliente HTTP usa `requests` se estiver instalado e, caso contrário, usa `urllib`. Em ambos os casos envia um `User-Agent` descritivo e aplica um tempo limite de 20 segundos.

**Limitações desta área:** precisa de ligação à Internet e depende da disponibilidade e do formato das APIs externas. Os erros são apresentados como mensagens controladas, em inglês, em vez de expor diretamente respostas arbitrárias dos serviços.

## 9. Definições e apresentação visual

**Mostrar:** abrir **Settings**, alterar o nome ou alternar o tema.

**Dizer:**

> Nas definições é possível alterar o nome de utilizador, mudar a palavra-passe com confirmação e escolher o tema claro ou escuro. As alterações da conta são guardadas através do modelo `User`. A escolha do tema altera `app.theme` durante a execução.

Os estilos da interface estão em `styles.tcss`, usando identificadores e classes estáveis como `#auth-box`, `#quiz-box`, `.option` e `#result-sections`. Esta separação permite ajustar dimensões, cores, espaçamentos e disposição sem misturar regras visuais com a lógica do questionário.

Os ecrãs usam componentes Textual como `Screen`, `Button`, `Input`, `Select`, `OptionList`, `VerticalScroll` e `Static`. A biblioteca Rich é usada para tabelas e texto formatado.

## 10. Ficheiros, execução e distribuição

**Dizer:**

> Em modo de código-fonte, os ficheiros de recursos são resolvidos a partir da pasta do projeto. Numa distribuição PyInstaller, os recursos só de leitura vêm do bundle; o ficheiro dos utilizadores fica numa pasta persistente do sistema, para não se perder quando o executável temporário é substituído.

`models/paths.py` implementa essa distinção. Num executável no Windows, os dados persistentes ficam em `%LOCALAPPDATA%\soulSyntax\users.json`; noutros sistemas, usa `XDG_DATA_HOME` ou `~/.local/share/soulSyntax`. Em modo de código-fonte, os dados ficam na pasta do projeto. Os ficheiros `religions.json`, `quizzes.json` e `styles.tcss` são recursos incluídos no bundle PyInstaller.

Para executar a partir do código-fonte, com Python e Textual instalados:

```bash
python main.py
```

O `README.md` documenta a criação do executável para Windows com `build_windows.ps1` e existe um fluxo de GitHub Actions em `.github/workflows/build-windows-exe.yml`. No estado atual do espaço de trabalho, porém, `build_windows.ps1` está removido. Como o fluxo também tenta executar esse script, a compilação local descrita no README não pode ser verificada nem executada a partir deste checkout e o fluxo não consegue concluir a compilação sem que o script volte a estar disponível. Não há ficheiro de dependências (`requirements.txt` ou `pyproject.toml`) nem testes automatizados configurados no projeto.

## 11. Limitações e cuidados

**Dizer:**

> Para interpretar a aplicação corretamente, é importante conhecer as suas limitações. O cálculo de afinidade é uma interpretação dos pesos definidos pelo projeto; os dados locais não têm validação completa de esquema; as palavras-passe estão em texto simples; e a secção de textos depende de serviços externos.

Outros pormenores a mencionar se houver tempo:

- Um ficheiro em falta ou com JSON sintaticamente inválido é tratado como vazio, mas um JSON válido com campos em falta pode provocar erros.
- Os ficheiros JSON são reescritos por inteiro e não há bloqueio ou escrita atómica; o projeto assume uma única instância em execução.
- As respostas dos questionários não são persistidas à medida que a pessoa responde; só os resultados previstos para o perfil são guardados.
- A interface está em inglês, embora este roteiro e alguns comentários internos estejam em português.

## 12. Demonstração prática sugerida

Executar esta sequência enquanto se apresenta o funcionamento:

1. Iniciar a aplicação e explicar o ecrã de autenticação.
2. Registar uma conta de demonstração ou iniciar sessão numa conta existente.
3. Mostrar o perfil inicial e explicar que o resultado completo ainda não existe.
4. Abrir o **Quick Quiz**, responder às perguntas e observar o resultado sem alterar o perfil.
5. Se o tempo permitir, concluir o questionário completo e mostrar o top 3 guardado no ecrã inicial.
6. Abrir o **Knowledge Quiz** e apontar a correção por pergunta e o desempenho por parte.
7. Abrir **Books**, selecionar uma tradição, livro e capítulo, destacando o carregamento assíncrono.
8. Abrir **Settings**, mostrar a validação de confirmação da palavra-passe ou a alteração do tema.
9. Terminar sessão e explicar que a conta permanece guardada.

**Preparação:** como a secção Books depende da Internet, convém testar previamente a fonte escolhida. Para uma demonstração curta, pode usar-se uma conta já criada e uma tradição cuja API esteja acessível.

## 13. Encerramento

**Dizer:**

> Em resumo, a soulSyntax combina uma interface de terminal orientada a eventos, modelos Python, dados configuráveis em JSON e fornecedores polimórficos para serviços externos. O ponto central é separar o que a pessoa vê da lógica que calcula resultados e da forma como os dados são obtidos. A aplicação serve como ferramenta exploratória e educativa, não como instrumento científico ou aconselhamento religioso.

## Referência rápida aos módulos

| Área | Ficheiros principais | Responsabilidade |
|---|---|---|
| Arranque e estado global | `main.py`, `app.py` | Executar Textual, guardar `current_user` e abrir autenticação |
| Autenticação e conta | `screens/auth_screen.py`, `screens/settings_screen.py`, `models/user.py` | Registar, iniciar sessão e atualizar dados locais |
| Ecrã inicial | `screens/home_screen.py`, `models/chart.py` | Perfil, navegação, sugestões e gráfico do top 3 |
| Questionários | `screens/quiz_screen.py`, `models/quizz.py`, `models/quiz_result.py` | Recolher respostas, calcular e tipar os resultados |
| Resultados | `screens/result_screen.py` | Apresentar afinidade ou correção de conhecimento |
| Tradições e dados | `models/religion.py`, `religions.json`, `quizzes.json` | Descrever tradições e configurar perguntas/fontes |
| Livros e HTTP | `screens/books_screen.py`, `models/books/` | Consultar APIs, normalizar texto, gerir workers e caches |
| Apresentação | `styles.tcss` | Definir o estilo e o comportamento responsivo dos ecrãs |
| Caminhos e distribuição | `models/paths.py`, `.github/workflows/build-windows-exe.yml` | Resolver recursos e definir o fluxo de compilação Windows, dependente do script removido |
