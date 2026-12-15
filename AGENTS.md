# AGENTS.md

soulSyntax is a Textual TUI religious-affinity and knowledge quiz. It is a plain
Python app with JSON files as its data store. A Windows console executable can
be built with `build_windows.ps1`; `README.md` covers features, data schemas,
scoring, and shortcuts, while this file records non-obvious operational details.

## Run

- Entry point: `py main.py` from the repo root. On this Windows machine `python`
  and `python3` are Microsoft Store stubs that fail; use `py`.
- The runtime dependency is `textual`, which pulls in `rich` (imported directly
  by the chart and result/book screens). `requests` is optional in
  `models/books/http.py`; without it the module falls back to `urllib`. There
  is no `requirements.txt` or `pyproject.toml`; install Textual with
  `py -3 -m pip install textual` on Windows, and optionally `requests`.
- All HTTP goes through `models/books/http.py`, which always sends a descriptive
  `User-Agent`; the Wikimedia API (Wikisource/Wikipedia providers) returns 403 to
  generic `Python-urllib`/`python-requests` agents, so removing it breaks those
  traditions. The PyInstaller build installs only `textual` and `pyinstaller`, so
  `dist/soulSyntax.exe` always uses the `urllib` path.
- There are no automated tests, linter, formatter, or typechecker. The Windows
  workflow builds an executable but does not run UI tests. Verify changes by
  launching the app and exercising the affected screen.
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
  `models/paths.py`. In source mode, data files resolve from the project root;
  in a PyInstaller bundle, read-only resources resolve from `_MEIPASS` and
  `users.json` is stored under `%LOCALAPPDATA%\soulSyntax`.
  `User` reads/writes `users.json`; `Religion` reads `religions.json`;
  `Quizz` reads `quizzes.json` and owns scoring. Scoring returns the frozen
  dataclasses in `models/quiz_result.py` (`AffinityResult`,
  `KnowledgeResult`); screens must consume those typed objects instead of
  dicts or `"mode"` strings.
- Sacred-text providers live in `models/books/`; all concrete providers are in
  `models/books/providers.py` (direct JSON APIs, MediaWiki and Project
  Gutenberg families). `models/books/__init__.py` is the public facade: it
  re-exports the models/factory and statically imports `providers` so the
  registry is populated.
  Each concrete provider declares `api_hosts` and registers itself via
  `Provider.__init_subclass__`; `Provider.from_url` (wrapped by
  `provider_from_api_url`) maps `religion.book` to the matching provider.
  There is no `PROVIDERS` slug mapping. Add a provider by declaring
  `api_hosts` + `build()` in `providers.py`; `models/books/__init__.py`
  imports that module statically so PyInstaller bundles it.
- `Religion.provider` (composition) returns the provider for the `book` flag;
  screens use it instead of parsing URLs. `Book`/`Passage` are frozen
  dataclasses, and provider failures raise `ProviderError`.

## Data invariants

- `religions.json` defines ids 1-20 except 5 (Traditional Chinese religions
  was removed; do not reuse id 5). `quizzes.json` weights use **stringified**
  religion ids. `Quizz.score` indexes `best_for_question[religion_id]`,
  so a weight referencing an id absent from `religions.json` raises `KeyError`.
- `QuizScreen` defaults to the full affinity quiz (`Quizz.get(1)`) and uses
  `Quizz.quick(1)` for the Quick Quiz; keep the affinity quiz id at 1. Only
  questions with `"quickQuizz": true` are included in the quick variant. The
  screen renders an "unavailable" state when the quiz is missing or has no
  questions, so data errors do not crash it.
- `Quizz.score` returns `AffinityResult` (tuple ranking/top3/contradictions)
  or `KnowledgeResult` (tuple question reviews). `QuizScreen` persists
  `result.top3` via `User.set_affinity_result`, which accepts
  `TraditionScore` objects and stores only `religion_id` + `percentage`.
- Gutendex-backed traditions (ids 9, 12, 15) encode their search term in
  `religions.json` as `https://gutendex.com/books?search=...`.
  `provider_from_api_url` reads it into `GutenbergProvider.search_query`; there
  is no static curated-book table and no unrelated fallback text. Gutendex
  errors propagate to the screen instead of returning an empty list.
- Wikisource and Wikipedia URLs must include `?collection=<key>` matching a key
  in the provider's `_COLLECTIONS` (id 6 uses `?collection=indigenous`); an
  unknown or missing collection is treated as an unsupported source, never as
  another tradition's books.
- The knowledge quiz is id 2. It has `"mode": "knowledge"`, and each question
  needs `"correct"` set to one of its option keys. Its results use the same
  `ResultScreen` but do not update `most_prone_religion`.
- Current data shape: 2 quizzes. Quiz 1 (affinity): 50 questions (20 flagged
  `quickQuizz`), 10 `part`s, option keys A-I, 19 religions. Quiz 2
  (knowledge): 19 questions across 3 parts, 4 options each.
- `users.json` is gitignored, created on first registration, and stores plaintext
  passwords on purpose (school project). Never commit it.
- All writes rewrite the entire file; there is no locking or atomic write. Assume a
  single running instance.
- Missing files and syntactically invalid JSON (`JSONDecodeError`) are treated as
  empty. Valid JSON with the wrong schema is **not** validated: `User`, `Religion`
  and `Quizz` still index expected keys, so schema mistakes can raise `KeyError`.

## Conventions

- All user-visible text, including quiz content, results, tradition labels, book
  provider names, and errors, must be in English. Internal comments and docstrings
  may remain in Portuguese.
- Styling lives only in `styles.tcss` and targets stable widget ids/classes
  (`#auth-box`, `#quiz-*`, `#result-*`, `.option`). Add styles there, not inline.
- Screens are `Screen` subclasses using per-screen `BINDINGS` and
  `@on(Button.Pressed, "#widget-id")` handlers; follow that pattern for new UI.
- `build_windows.ps1` creates `dist/soulSyntax.exe` with PyInstaller. It bundles
  `religions.json`, `quizzes.json`, and `styles.tcss`; the GitHub Actions workflow
  uploads the EXE as an artifact on pushes to `main`, `v*` tags, or manual runs.
