import pathlib
import sys

import chess
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
from motifs import classify  # noqa: E402

CASES = [
    ("Fork (knight)", "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "d5c7 e8d7 c7a8", None),
    ("Hanging piece", "4k3/8/8/3r4/8/8/8/3QK3 w - - 0 1", "d1d5", None),
    ("Back-rank mate", "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "a1a8", 1),
    ("Smothered mate", "6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1", "g5f7", 1),
    ("Skewer", "8/4k2q/8/8/8/8/8/R5K1 w - - 0 1", "a1a7 e7f6 a7h7", None),
    ("Pin", "4k3/8/4q3/8/8/8/5K2/R7 w - - 0 1", "a1e1 e6e1 f2e1", None),
    ("Discovered attack", "3qk3/8/8/8/3N4/8/8/3R2K1 w - - 0 1", "d4c6 e8f7 d1d8", None),
    ("Capturing a more valuable piece", "4k3/8/5p2/6q1/7P/8/8/4K3 w - - 0 1", "h4g5 f6g5", None),
    (None, chess.STARTING_FEN, "e2e4 e7e5 g1f3", None),
]


@pytest.mark.parametrize("label,fen,pv,mate", CASES)
def test_classify(label, fen, pv, mate):
    score = ["mate", mate] if mate else ["cp", 100]
    assert classify(chess.Board(fen), pv.split(), score) == label
