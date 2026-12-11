# AGENTS.md

soulSyntax is a Textual TUI religious-affinity quiz. Plain Python, no packaging,
with JSON files as the only storage. `README.md` covers features, data schemas,
scoring, and shortcuts; this file records the non-obvious operational details.

## Run

- Entry point: `py main.py` from the repo root. On this Windows machine `python`
  and `python3` are Microsoft Store stubs that fail; use `py`.
- Only runtime dependency is `textual` (nothing else imports third-party code).
  There is no `requirements.txt` / `pyproject.toml` despite what the README says.
  Install with `py -m pip install textual`; it is not currently installed here.
- No tests, linter, formatter, typechecker, CI, or build step exist. Don't invent
  commands. Verify changes by launching the app and exercising the affected screen.
- Imports are top-level packages (`models`, `screens`) with no install step; ad-hoc
  scripts that import them must run with the repo root on `sys.path`.

## Architecture

- `main.py` -> `app.soulSyntax` -> pushes `AuthScreen` on mount.
- Auth state lives on the App as `self.app.current_user`; screens never pass a user
  object around.
- Navigation: auth -> home uses `switch_screen`; quiz and results use
  `push_screen`; logout/back rebuild `HomeScreen`/`AuthScreen` with `switch_screen`.
- Screen cycles are broken intentionally with imports inside methods (e.g.
  `home_screen.action_quiz`). Keep the top-level screen import graph acyclic.
- Models own their JSON I/O via module-level paths built from
  `Path(__file__).resolve().parent.parent`, so data access works from any CWD.
  `User` reads/writes `users.json`; `Religion` reads `religions.json`;
  `Quizz` reads `quizzes.json` and owns scoring.

## Data invariants

- `religions.json` defines ids 1-20. `quizzes.json` weights use **stringified**
  religion ids (`"1"`..`"20"`). `Quizz.score` indexes `best_for_question[religion_id]`,
  so a weight referencing an id absent from `religions.json` raises `KeyError`.
- `QuizScreen` hardcodes `Quizz.get(1)` for the full quiz and uses
  `Quizz.quick(1)` for the Quick Quizz; keep the quiz id at 1. Only questions
  with `"quickQuizz": true` are included in the quick variant.
- Current data shape: 1 quiz, 50 questions (20 flagged `quickQuizz`), 10
  `part`s, option keys A-I, 20 religions.
- `users.json` is gitignored, created on first registration, and stores plaintext
  passwords on purpose (school project). Never commit it.
- All writes rewrite the entire file; there is no locking or atomic write. Assume a
  single running instance.
- Malformed/missing JSON is treated as empty, so a bad edit surfaces as "no data"
  rather than a crash.

## Conventions

- Portuguese for code comments, docstrings, quiz content, and result output; English
  for auth/home labels and model error messages ("Username already exists").
  Match the surrounding language rather than translating everything.
- Styling lives only in `styles.tcss` and targets stable widget ids/classes
  (`#auth-box`, `#quiz-*`, `#result-*`, `.option`). Add styles there, not inline.
- Screens are `Screen` subclasses using per-screen `BINDINGS` and
  `@on(Button.Pressed, "#widget-id")` handlers; follow that pattern for new UI.
