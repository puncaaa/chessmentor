# ChessMentor

A web app that helps chess coaches track their students' progress. A coach signs in,
adds students with their Lichess / Chess.com usernames, and the app downloads their
games, checks every move with the Stockfish engine and shows:

- **Games**: each game with its mistakes marked `??` (blunder), `?` (mistake) and `?!` (inaccuracy),
  a trainer mode where the student finds the best move on an interactive board, and a replay
  mode with a clickable scoresheet. **Quiet review** hides the played move and the size of the
  mistake until the student has tried, so a child isn't upset before thinking.
- **Progress**: score, average accuracy, accuracy game by game, where mistakes happen
  (opening / middlegame / endgame), weakest tactical themes and the opening repertoire, plus:
  - **Blind-spot map**: mistakes as a heatmap of tactical theme × game stage, with the side of
    the board and how many happened in time trouble;
  - **Tilt index**: accuracy in games played right after a loss in the same session (games less
    than two hours apart) compared with all other games. With fewer than two games in either
    group it says there is not enough data instead of guessing.
- **Reports**: a review for the coach and a plain-language letter for parents (written by
  OpenAI if a key is set, otherwise from data-driven templates), plus PDF downloads. The parent
  letter includes a **skills card** that turns the numbers into learning skills (attention, time
  planning, consistency, preparation) using simple fixed thresholds, not an age norm.
- **Students**: each coach manages only their own students (name, gender, age, accounts).

The interface is available in **Russian, Kazakh and English** (switch in the sidebar; the choice is
kept in the page address, e.g. `?lang=kk`). Reports are written in the chosen language too. **Appearance** in the sidebar switches between a
day (tournament hall) and an evening (dark) theme and three board colours: tournament, wood and
marble (`?theme=evening&board=wood`).

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Chess engine (needed to analyse games)
brew install stockfish             # macOS; Linux: sudo apt install stockfish

cp .env.example .env               # then check STOCKFISH_PATH in .env
python scripts/seed_demo_coaches.py   # optional demo data
streamlit run app/ui/dashboard.py
```

Open http://localhost:8501. Demo coaches: **Alan** (password `alan123`, 5 students) and
**Aisara** (password `aisara123`, 3 students). The demo students have no chess usernames yet:
add real ones on the **Students** tab, then press **Load and analyze games**.

New coaches register with **I'm a new coach** in the sidebar.

## Configuration (`.env`)

| Setting | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./chess.db` | PostgreSQL also works: `postgresql://user:pass@host:5432/db`. If it is unreachable the app logs a warning and uses the local SQLite file. |
| `STOCKFISH_PATH` | `/opt/homebrew/bin/stockfish` | Path to the Stockfish binary. Without it games still load, but are not analysed; the sidebar says so and offers to re-check them later. |
| `STOCKFISH_DEPTH` | `12` | Engine depth per move. |
| `STOCKFISH_MAX_PLIES` | `160` | Half-moves analysed per game (160 = first 80 moves). |
| `OPENAI_API_KEY` | empty | Optional. Only initials of the student are sent to OpenAI, never the full name. |

## Project structure

```
app/
├── core/config.py              Settings from .env
├── db/session.py               Database connection; adds new columns to older databases
├── models/chess.py             Tables: Coach, StudentProfile, StudentChessAccount, Game, ChessErrorEvent
├── schemas/                    Pydantic models for analysis results and reports
├── services/
│   ├── coach_service.py        Coach sign-in, adding / editing / removing students (with validation)
│   ├── chess_sync.py           Downloading games from Lichess and Chess.com
│   ├── game_service.py         Saving games (without duplicates) and analysis results
│   ├── chess_analyzer.py       Stockfish analysis: accuracy, centipawn loss, mistakes, game phase
│   ├── opening_analyzer.py     Opening repertoire: results and early mistakes per opening
│   ├── insights.py             Blind spots, tilt index, parent skills (pure logic, tested)
│   ├── puzzle_service.py       Lichess puzzle themes matched to the student's mistakes
│   ├── llm_reporter.py         Statistics for reports, coach and parent reports (OpenAI or templates)
│   ├── pdf_generator.py        Parent report PDF
│   └── worksheet_generator.py  A4 puzzle sheet PDF from the student's own mistakes
├── tasks/                      Celery tasks (sync and analysis); the web app runs them in-process
└── ui/
    ├── dashboard.py            Entry point: page setup, sidebar, header, tabs
    ├── i18n.py                 All interface text in Russian and English
    ├── i18n_kk.py              Kazakh translation of the same keys
    ├── theme.py, styles/       Design tokens and styles (theme.css = day, evening.css = dark), board palettes
    ├── static/                 Club logo, served by Streamlit (enableStaticServing)
    ├── charts.py               The accuracy chart (SVG), rating figure and slim bar lists
    ├── components/chessboard/  Interactive board (chessboard.js) with scoresheet
    └── views/                  One module per tab + sidebar
scripts/
├── seed_demo_coaches.py        Demo coaches and students
└── sync_pipeline_check.py      End-to-end check against real Lichess (needs internet + Stockfish; uses a temporary database)
test_*.py                       Unit tests (no internet or Stockfish needed)
```

`migrations/001_initial_schema.sql` is an early PostgreSQL design draft (organisations, roles,
parents). The app itself creates its tables from `app/models/chess.py`, so this file does not
match the current schema.

## Tests

```bash
pytest
```

They cover coach and student management, translations (every key exists in all three languages
with the same placeholders), the theme files, the report templates (no invented claims, no Russian in English
reports), the new insights (blind spots, tilt, skills) and parts of the engine analysis (using a
fake engine).

## Design

The interface follows one set of rules, written down at the top of `app/ui/styles/theme.css`:

- **One accent colour** (green) means "act here / chosen / good": the main button, the active tab,
  the selected student, links and wins. Red is used only for blunders and losses, amber only for
  mistakes. Everything else is black ink on an off-white page.
- **No cards or shadows.** Sections are separated by space and thin rules.
- **Three typefaces with fixed jobs:** Unbounded for the student's name and the welcome title,
  Onest for the interface and reading text, JetBrains Mono for every number and chess move
  (so digits line up). All three support Russian and Kazakh letters.
- **A fixed type scale:** 13, 14, 16, 20, 28 and 44 px; weights 400, 500 and 600.
- **Most important things first:** the sidebar starts with the students and the "Load games"
  button; language, theme, board colours and sign-out are at the bottom.

The evening theme (`evening.css`) redefines the same colour tokens. `test_theme.py` checks that both
themes define every token and that no stylesheet contains `<` (Streamlit's HTML sanitiser would
silently drop the whole stylesheet).

## Performance notes

- The trainer runs as a Streamlit fragment: moving a piece reruns only the board panel, not the page.
- Scoresheet data, the puzzle-sheet PDF and the theme CSS are cached; the parent PDF is built once
  when the report is created.
- One Stockfish process is shared for quick position checks instead of starting a new one per move.
- Loading games shows each stage (download, found, checking game N of M) with a progress bar.

## Known limitations

- PDF files are generated in Russian only. They need a font with Cyrillic: Arial (macOS, Windows)
  or DejaVu Sans (Linux) is picked up automatically.
- Analysis covers the first 80 moves by default (`STOCKFISH_MAX_PLIES=160`); raise it for longer games
  at the cost of analysis time.
- Opening names come from the platforms as-is (usually English).
- The Kazakh translation was written without a native-speaker review yet; corrections go in `app/ui/i18n_kk.py`.

## Credits

Built by students of **Coventry Chess Club** · Instagram [@chess_cuk](https://www.instagram.com/chess_cuk/)
