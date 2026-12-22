"""Shared game loading and scoring helpers."""
import io
import math
import pathlib

import chess
import chess.pgn

ROOT = pathlib.Path(__file__).resolve().parent.parent
PGN_DIR = ROOT / "data" / "pgn"
CACHE_DIR = ROOT / "data" / "cache"


def load_games(username):
    """Yield (game_id, chess.pgn.Game, my_color) for standard-chess games."""
    for path in sorted(PGN_DIR.glob("*.pgn")):
        handle = io.StringIO(path.read_text(encoding="utf-8"))
        while (game := chess.pgn.read_game(handle)) is not None:
            h = game.headers
            if h.get("Variant") or game.errors:
                continue
            if h.get("White", "").lower() == username.lower():
                color = chess.WHITE
            elif h.get("Black", "").lower() == username.lower():
                color = chess.BLACK
            else:
                continue
            gid = h.get("Link", "").rstrip("/") or f"{h.get('UTCDate')}-{h.get('UTCTime')}"
            yield gid, game, color


def win_pct(score, color):
    """Winning chance 0-100 for `color`. score = ['cp'|'mate', value], White's view."""
    kind, value = score
    if kind == "mate":
        white = 100.0 if value > 0 else 0.0
    else:
        white = 100 / (1 + math.exp(-0.00368208 * max(-2000, min(2000, value))))
    return white if color == chess.WHITE else 100 - white
