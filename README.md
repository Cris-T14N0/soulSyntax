# soulSyntax

Terminal-based religious affinity quiz app built with
[Textual](https://textual.textualize.io/).

Users can register/log in, take a 50-question questionnaire and discover
which of 19 religious and philosophical traditions is closest to their
beliefs. A separate 19-question quiz tests knowledge of sacred texts and
religious traditions. Everything is stored in local JSON files (no external
database).

## Features

- Login and registration with per-user persistence.
- User ids and automatic sequential id generation.
- 50-question religious affinity quiz (10 thematic parts).
- Quick Quiz variant with 20 questions, repeatable and non-persistent.
- 19-question knowledge quiz about sacred texts and religious traditions,
  with per-question corrections and no changes to the user profile.
- Comparison against 19 religious/philosophical traditions.
- Ranking with compatibility percentages, top 3, winner, short
  theological/philosophical/spiritual analysis and detected contradictions.
- The most compatible tradition is stored on the user (`most_prone_religion`).
- Keyboard shortcuts (F1/F2 on auth, F1 on home/result, Escape to cancel the quiz).
- Fully commented Python source (Portuguese comments/docstrings).

## Project structure

```
soulSyntax/
├── main.py                 # Entry point (python main.py)
├── app.py                  # Textual App: holds current_user, opens AuthScreen
├── styles.tcss             # Textual CSS for all screens
├── users.json              # Local user "database" (git-ignored)
├── religions.json          # The 19 traditions and their descriptions
├── quizzes.json            # Quiz definition: questions, options, weights
├── models/
│   ├── user.py             # User model + users.json persistence
│   ├── religion.py         # Religion model + religions.json access
│   └── quizz.py            # Quizz model + affinity scoring logic
└── screens/
    ├── auth_screen.py      # Login / register
    ├── home_screen.py      # Dashboard / profile / take quiz / logout
    ├── quiz_screen.py      # One question at a time (affinity or knowledge)
    └── result_screen.py    # Ranking/analysis or knowledge corrections
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

## Application flow

1. `main.py` runs `soulSyntax` (the Textual `App`).
2. `AuthScreen` is pushed on mount.
3. **Register** creates a user in `users.json` with an auto-incremented `id`.
   **Log in** validates the credentials and loads the user.
4. On success, `app.current_user` is set and the app switches to `HomeScreen`.
5. From the home screen the user can start the affinity quiz (only shown while
   the quiz has not been taken yet), run the **Quick Quiz**, take the
   **Knowledge Quiz** (always available) or log out.
6. Each quiz answer is recorded; at the end `Quizz.score()` computes either
   the affinity ranking or the knowledge score. For the full affinity quiz,
   the winner is saved to the user and `ResultScreen` is shown. The Quick
   Quick Quiz uses only the questions flagged with `quickQuizz`; the Knowledge Quiz
   checks each question's `correct` key. Neither of those variants saves a
   winner to the user.
7. Back on `HomeScreen`, the profile shows the most compatible tradition.

## Data files

All three files are read/written with the standard `json` module. Paths are
resolved relative to the source file, so the app works regardless of the
current working directory.

### `users.json` (git-ignored)

```json
[
  {
    "id": 1,
    "username": "Cris",
    "password": "password",
    "most_prone_religion": 19
  }
]
```

- `id`: unique, sequential integer.
- `most_prone_religion`: id of the winning tradition, or `null` if the quiz
  has not been taken yet.
- Missing files or invalid JSON are handled gracefully (treated as empty).

### `religions.json`

A list of the 19 traditions:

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

### `quizzes.json`

A list of quizzes. Affinity quizzes use `"mode": "affinity"` (or omit
`mode`) and each option has a `weights` map of `religion_id -> weight`.
Knowledge quizzes use `"mode": "knowledge"` and each question has a
`"correct"` option key instead of weights. Questions can also carry
`"quickQuizz": true` to be included in the Quick Quiz variant:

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

## Models (MVC-style)

- **User** (`models/user.py`): the model for an authenticated user. It also
  handles its own persistence in `users.json` (`all`, `register`, `login`,
  `set_most_prone_religion`).
- **Religion** (`models/religion.py`): loads `religions.json` (`all`, `get`).
- **Quizz** (`models/quizz.py`): loads `quizzes.json` (`all`, `get`,
  `quick`) and owns both scoring modes (`score`, `_score_knowledge`,
  `_contradictions`).

Screens (`screens/`) are the "views" and the `App` wires everything together.

## How the affinity scoring works

For a given tradition, the app computes:

1. **Raw score**: sum of the weights that the user's chosen options assign to
   that tradition.
2. **Maximum possible score**: for each question, the highest weight that
   tradition could receive from any option; summed over all questions.
3. **Percentage**: `round(100 * raw_score / maximum_possible)`.

The ranking sorts all 19 traditions by percentage (ties broken by name).
The winner is the tradition with the highest percentage.

A **contradiction** is a question where the chosen option gives the winning
tradition less than half of the maximum weight it could have received for
that question. These are surfaced in the results to show where the user's
answers diverge from the winning tradition.

> Percentages are an interpretative measure of affinity with the answers,
> not a scientific probability nor an objective measure of religious
> belonging.

## How the knowledge scoring works

The Knowledge Quiz compares each answer with the question's `"correct"`
option key. The result stores the number of correct answers, the total, a
percentage, and a per-question detail (chosen answer, correct answer and
whether it was right). It does not modify `most_prone_religion`.

## Result format

`ResultScreen` displays:

- A **Quick Quiz** notice when the result comes from the 20-question variant.
- **Top 3** traditions with percentages.
- **Theological**, **philosophical**, and **spiritual** analysis of the winner.
- Full ranking with percentages.
- **Conflicting answers** (up to 8 questions).
- **Conclusion** identifying the most compatible tradition.

For the **Knowledge Quiz**, `ResultScreen` instead displays:

- Score (`correct/total`) and percentage.
- A short conclusion based on the score.
- Per-question correction, showing the chosen and correct answers.

## Keyboard shortcuts

| Screen        | Key      | Action        |
|---------------|----------|---------------|
| AuthScreen    | `F1`     | Log in        |
| AuthScreen    | `F2`     | Register      |
| AuthScreen    | `Enter`  | Next field / log in |
| HomeScreen    | `F1`     | Log out       |
| QuizScreen    | `Escape` | Cancel quiz   |
| ResultScreen  | `F1`     | Back to home  |

## Notes / limitations

- Passwords are stored in plain text in `users.json`, which is git-ignored.
  This is fine for a local school project but not for real use; hashing would
  be the next step.
- `users.json` is intentionally not committed (it contains user data). A fresh
  clone starts with no users and the file is created on first registration.
- UI styles are defined in `styles.tcss`.
