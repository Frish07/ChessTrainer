# Chess Trainer 0.2 — FrishFish Studio

Offline Russian-language desktop chess trainer for Windows / Linux. Original UI, inspired by the learning workflow of chess review applications, not a copy of their interface or private rating algorithm.

## Quick start

```powershell
git clone -b feature/desktop-trainer-mvp https://github.com/Frish07/ChessTrainer.git
cd ChessTrainer
python -m pip install -r requirements.txt
python main.py
```

- Click a piece, then a highlighted square. You play White; promotion allows all four pieces.
- Each turn is analyzed in a background worker; the coach explains your move first.
- **Game Review** recalculates every half-move at a larger budget. Navigate the saved analysis with the move list or arrows. **Report** opens a standalone, offline HTML report with a board, alternatives, evaluation chart and grade counts.
- **Save**, open and delete games in SQLite. Existing v0.1 databases are migrated without dropping games. Repeated saves update the same game.
- Select beginner, intermediate or advanced before playing or recalculating the review.

## Engine: C++ FrishFish / Python fallback

The source of the C++ engine is [Frish07/Chess](https://github.com/Frish07/Chess), pinned to commit `4bed73335a395ebeb8fe87e24b466e5b901a3d04`. Build from the original GPLv3 sources with the original build script and NNUE checksums. On Windows use the MSYS2 UCRT64 terminal and prerequisites in [FrishFish README](https://github.com/Frish07/Chess/tree/main/frishfish).

```bash
python scripts/build_engine.py --arch x86-64 --jobs 2
```

Alternatively use a prebuilt FrishFish UCI binary:

```powershell
$env:FRISHFISH_ENGINE = "C:\path\to\enhanced.exe"
python main.py
```

The app auto-detects the locally built enhanced binary. UCI review uses standard Classic search inside FrishFish so scores are comparable rather than deliberately favoring trap moves. One thread and 32 MB hash are requested. For the fallback, the included original `trainer/native.py` (from the same Chess commit) performs equal-depth full-window root searches. No runtime network calls or external AI API are required. The C++ binary isn't redistributed here; the original repository contains source, patches, author notices and GPL license.

## Review methodology

- Engine scores are from the mover's perspective, and played and best alternatives share the same root. UCI MultiPV is used, including restricted-root reanalysis if the played move is missing. Incomplete/mismatched depth results are rejected, not assigned a fake grade.
- Python fallback evaluates every legal root at the last fully completed shared depth (up to 4), using the original search. Practical UCI strength is substantially higher.
- Mate scores stay separate from centipawns. Approximate grades include brilliant, great, best, excellent, good, book, forced, inaccuracy, mistake, missed opportunity, blunder and checkmate. Thresholds are project-specific, not official Chess.com.
- Concrete motifs include absolute pin, geometric double attack, fork payoff shown by a legal PV, check, capture, center control, development, castling, material loss in the engine line and candidate sacrifice with retained evaluation. A PV is evidence of a calculated continuation, not a proof over all replies. A geometric attack is not necessarily a winning threat.
- The small opening book comes from the original Chess repository's `frishfish/data/openings.pgn`. Book grades require a reasonable engine score.
- Saved JSON evidence includes the actual line, alternatives, depths, motifs, mover-relative scores, engine identity and White-relative chart score. Mean loss excludes mate-only evaluations; it is **not** Chess.com accuracy.

## Technologies and optional tools

| Language | Role |
|---|---|
| C++ | Original FrishFish UCI engine, built from pinned source |
| Python | Desktop shell, legal moves, analysis, coach, PGN, database |
| SQL | SQLite games and review records |
| Go | Offline review aggregation, independently testable CLI |
| C# | Offline Windows SAPI narration |
| HTML + JavaScript | Interactive offline review report |

Build the optional statistics executable (Go 1.21+):

```powershell
cd tools/stats
go build -o chess-stats.exe .
cd ../..
```

Linux: build to `chess-stats`. Set `CHESS_STATS` to an alternate executable. If missing, the Python aggregator yields the same report.

Build the Windows speech helper with .NET 8 SDK:

```powershell
dotnet build tools/Speech -c Release
```

Press **Озвучить**. It uses installed Windows voices, prefers Russian if present, and does not send text elsewhere. A different executable may be selected with `CHESS_SPEECH`.

## Testing

```bash
python -m unittest discover -s tests -v
node --check trainer/web/review.js
cd tools/stats && go test ./...
```

CI runs Python/Qt, JavaScript syntax, Go tests and Windows C# build. For an optional UCI integration test set `CHESS_TEST_UCI` to an engine binary. 

## Limitations

This is an experimental trainer; no guaranteed tactical proof beyond legal PV evidence, complete opening encyclopedia, rating calibration, drag/drop, time controls or native Windows installer. UCI engine and speech helper must be built separately. The evaluation graph omits matings rather than inventing centipawn values. The default local native fallback is limited to shallow search.

## Windows portable download (no installations)

Open [Releases](https://github.com/Frish07/ChessTrainer/releases/latest), download
`ChessTrainer.exe` and double-click it on **Windows 10/11 x64**. No Python,
Qt, Go, .NET SDK, Git, MSYS2 or separate chess engine installation is required.
The EXE extracts its embedded resources into a temporary directory on startup;
game data remains in `%USERPROFILE%\.chesstrainer\games.sqlite3`.

The portable release contains FrishFish C++, the Go statistics helper, and a
self-contained .NET speech helper. The local report opens in the default Windows
browser and narration uses the voices already installed in Windows. The
initial startup may take a few seconds. The executable is unsigned;
Windows may show a SmartScreen warning. SHA-256 is published alongside it.

Every push to `main` invokes the Windows portable workflow. Publication is
gated on a test of the actual frozen EXE, from a different working directory
with a minimal system PATH, including a real game against the bundled C++
engine, database replay, HTML and Go report, and speech-runtime startup.
The release has an optional matching engine-source archive. The program itself
is the only file needed for use.
