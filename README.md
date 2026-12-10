# Chess Analysis Assistant

A Windows desktop app that reads a chess board from the screen (chess.com / lichess), analyzes
it with Stockfish and shows ranked moves as arrows on the board, plus plain-language explanations
in a floating panel.

## Why I built this

More and more of chess comes down to memorizing the right openings and knowing your endgame
technique. That's hard to pick up on your own if you're new to the game, and the chess
assistants that explain moves well usually need a subscription. I wanted a free tool that
shows the best moves and explains *why* they work, for players who want to learn properly
without paying for one.

It's also a learning project for me. I built it to try out things I hadn't done before, all in
one app:

- **Computer vision:** finding a board anywhere on several monitors with different scaling
  (per-monitor DPI), and recognizing pieces with templates the app learns from the starting
  position.
- **Engines:** driving Stockfish through UCI with python-chess (MultiPV, centipawns → win %,
  classifying moves as Best / Good / Mistake / Blunder).
- **Explanations with a local LLM:** python-chess computes facts about a move (threats, pins,
  forks, hanging pieces), a local model run with [Ollama](https://ollama.com) rewrites them as
  sentences, and a validator rejects text that contradicts those facts. Without Ollama it falls
  back to template sentences.
- **Desktop UI:** a click-through Qt overlay lined up to the pixel on the board (left out of
  screen capture, so the board reader never sees its own arrows), worker threads
  that drop stale results, global hotkeys, and Win32 window tweaks through ctypes.
- **Testing:** a pytest suite, with vision tests that run on synthetic boards.

## Fair play

Use it on the analysis board, in games against bots, or to review your own finished games.
**Don't use it in live games against people.** That's cheating, and chess.com and lichess
ban accounts for engine assistance.

## Setup (once)

Needs Windows 10 (2004+) and Python 3.13.

```powershell
py -3.13 -m venv $env:USERPROFILE\venvs\chess-bot
& $env:USERPROFILE\venvs\chess-bot\Scripts\Activate.ps1
pip install -r requirements.txt
```

Then:
1. Download [Stockfish](https://stockfishchess.org/download/) for Windows and put the `.exe`
   path in `config.toml` → `[engine] path`.
2. Optional: install [Ollama](https://ollama.com) for AI explanations. The app downloads the
   model named in `config.toml` → `[llm] model` the first time it's used (by hand:
   `ollama pull qwen3:8b`). Without Ollama the app shows template explanations instead.

## Run the assistant

Double-click **`Start Chess Assistant.bat`** (it expects the venv at
`%USERPROFILE%\venvs\chess-bot`), or from a terminal with the venv active:

```powershell
python -m chess_assistant.main            # add --no-llm for quick explanations only
```

- It looks for a chess.com (green) or lichess (brown) board on all monitors and draws the best
  moves on it as arrows for the side at the bottom of the board (change it with `[play] my_side`
  in `config.toml`: "white", "black" or "both").
- **First time per site:** open a board in the **starting position** once (e.g. a new analysis
  board). The app learns that site's pieces from it and remembers them.
- The floating panel shows the moves and explanations. Drag it anywhere and resize it from the
  bottom-right corner. Keep it next to the board, not on top of it, or it gets in the
  board reader's way.
- Buttons/hotkeys: **Flip** (Ctrl+Alt+F) if the board is upside down, **Side** (Ctrl+Alt+S) if
  the wrong side is to move, **Pause** (Ctrl+Alt+P), hide/show everything (Ctrl+Alt+O),
  look for the board again (Ctrl+Alt+R).
- Messages and errors go to `data\chess_assistant.log`.

**Without a browser:** a playable demo board. Click a piece, then a square.
```powershell
python -m chess_assistant.tools.demo_board
python -m chess_assistant.main --extra-theme demo
```

## Analyse one position (no screen)

```powershell
python -m chess_assistant.tools.analyze_fen "<FEN>"                  # engine table + AI explanation of the top move
python -m chess_assistant.tools.analyze_fen "<FEN>" --explain all    # explain every candidate
python -m chess_assistant.tools.analyze_fen "<FEN>" --no-llm         # template explanations only
python -m chess_assistant.tools.analyze_fen "<FEN>" --facts -v       # show the facts JSON and why AI text was rejected
```

## Project layout

```
chess_assistant/
  vision/    screen capture, DPI handling, board locator, piece recognizer, game-state tracker
  engine/    Stockfish wrapper, win %, move classification
  explain/   facts + tactics detection, LLM prompt, validator, template fallback, sqlite cache
  ui/        overlay, panel, hotkeys, worker threads, Win32 helpers
  tools/     analyze_fen, demo_board, test-data helpers
tests/       pytest suite (vision tests use synthetic boards)
```

## Tests

```powershell
pytest
$env:RUN_LIVE=1; pytest   # also calls your local Ollama
```

## License

GPL-3.0, the same license as [python-chess](https://github.com/niklasf/python-chess), which
this project uses. Stockfish is also GPL-3.0.
