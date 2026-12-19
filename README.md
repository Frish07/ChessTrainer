# Chess Trainer

Desktop chess trainer with local position analysis, a UCI connection to [FrishFish](https://github.com/Frish07/Chess), and SQLite game history.

## Run (Windows / Linux)

```bash
python -m pip install -r requirements.txt
python main.py
```

The initial version uses a PySide6 desktop interface and python-chess for chess rules and PGN. For the strongest local analysis, build FrishFish from the Chess repository and set `FRISHFISH_ENGINE` to its executable path before starting. The program can also find a `stockfish` binary on PATH. Without a UCI executable it uses the `Chess/native.py` search module, which is automatically downloaded from the public Chess repository only if you explicitly fetch it using `python scripts/sync_native.py`.

No cloud AI API is used. Coach explanations are generated from engine scores and observable board features, not a language model. Scores depend on depth and engine.

## Project components

- `main.py` — desktop entrypoint.
- `trainer/` — engine integration, position commentary, games database, UI.
- `schema.sql` — SQL schema.
- `scripts/sync_native.py` — fetch the optional native fallback from Chess.

The project is under active development; see the source and tests for supported features.
