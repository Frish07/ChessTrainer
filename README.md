# Chess Trainer

Desktop chess trainer inspired by the learning workflow of Chess.com, with offline analysis using the [FrishFish chess project](https://github.com/Frish07/Chess) and SQLite game history.

## Installation

Python 3.10+ and a desktop environment are required.

```powershell
git clone https://github.com/Frish07/ChessTrainer
cd ChessTrainer
python -m pip install -r requirements.txt
python main.py
```

**Important:** Until the feature pull request is merged, switch to branch `feature/desktop-trainer-mvp` after cloning.

## Chess engine

The application can launch a UCI chess engine if `FRISHFISH_ENGINE` points to its executable:

```powershell
$env:FRISHFISH_ENGINE = "C:\path\to\enhanced.exe"
python main.py
```

Build FrishFish `enhanced` using [the original Chess project instructions](https://github.com/Frish07/Chess/tree/main/frishfish). It is a C++ engine built from Stockfish with FrishFish modifications. If no engine is configured, the application uses the copied `Chess/native.py` Python search. Neither mode uses an external AI API.

## MVP features

- Click-to-move chessboard; playing White against the local engine.
- Check, castling, en passant, and automatic queen promotion handled by python-chess.
- Local coach character and Russian move explanations linked to position features, engine evaluation and best alternatives.
- Approximate move grades (best / excellent / good / inaccuracy / mistake / blunder); not Chess.com proprietary review logic.
- Three explanation levels, a move list, game replay, SQLite archive, delete, and manual/automatic save.
- GitHub Actions unit tests for database and native move search.

### Current limitations

This is an initial implementation, not feature parity with Chess.com. The app has no clock, drag-and-drop, promotion dialog, opening encyclopedia, spoken voice or achievements. Fork/pin identification is heuristic. The fallback native search returns only one candidate line; stronger multi-line commentary requires a configured UCI engine. Engine analysis currently runs synchronously for coaching and can briefly freeze UI on slower computers. Games can be saved more than once. Tests were added but not executed locally in this workspace; GitHub Actions should validate them.

## Source layout

- `main.py` — desktop entry point.
- `trainer/ui.py` — PySide6 desktop interface.
- `trainer/core.py` — analysis, deterministic position commentary, SQLite archive.
- `trainer/native.py` — native search algorithm copied from `Frish07/Chess/native.py`.
- `schema.sql` — database schema.
- `tests/` — automated checks.

## Technology

Python / PySide6 for the desktop shell and game integration, SQLite SQL for persistence, C++ FrishFish for stronger engine play and analysis. HTML, JavaScript, Go and C# could serve optional future components, but are not part of this initial runnable path; introducing extra processes without a meaningful need would make the desktop app less reliable.
