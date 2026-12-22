#!/usr/bin/env python3
"""Run Stockfish over every game. Results are cached, so reruns resume.

Pass 1: every position, quick search.
Pass 2: every suspected mistake by the player, deeper search with two lines,
        plus a check of which follow-up moves are forced (for puzzles).
"""
import argparse
import gzip
import json
import multiprocessing as mp
import shutil

import chess
import chess.engine

from common import CACHE_DIR, load_games, win_pct
from motifs import classify

PASS1_NODES = 100_000
PASS2_NODES = 600_000
CANDIDATE_DROP = 9      # win-% lost in pass 1 to deserve a second look
UNIQUE_GAP = 15         # win-% the best move must beat the second best by
MAX_SOLVER_MOVES = 4

engine = None


def start_engine(path):
    global engine
    engine = chess.engine.SimpleEngine.popen_uci(path)
    engine.configure({"Threads": 1, "Hash": 64})


def pack(info, board):
    """Engine info -> JSON-friendly dict."""
    if board.is_checkmate():
        value = -1 if board.turn == chess.WHITE else 1
        return {"score": ["mate", value], "pv": []}
    score = info["score"].white()
    packed = ["mate", score.mate()] if score.is_mate() else ["cp", score.score()]
    return {"score": packed, "pv": [m.uci() for m in info.get("pv", [])[:12]]}


def search(board, nodes, multipv=1):
    if board.is_game_over():
        if board.is_checkmate():
            return [pack(None, board)]
        return [{"score": ["cp", 0], "pv": []}]
    infos = engine.analyse(board, chess.engine.Limit(nodes=nodes), multipv=multipv,
                           game=object())
    return [pack(i, board) for i in infos]


def pass1(job):
    gid, start_fen, moves = job
    board = chess.Board(start_fen)
    evals = [search(board, PASS1_NODES)[0]]
    for uci in moves:
        board.push_uci(uci)
        evals.append(search(board, PASS1_NODES)[0])
    return {"id": gid, "evals": evals}


def forced_line(board, first_lines):
    """Extend the solution while the solver still has one clearly best move."""
    color = board.turn
    board = board.copy(stack=False)
    lines, solution = first_lines, []
    for n in range(MAX_SOLVER_MOVES):
        best = lines[0]
        if not best["pv"]:
            break
        if len(lines) > 1:
            gap = win_pct(best["score"], color) - win_pct(lines[1]["score"], color)
            if gap < UNIQUE_GAP:
                break
        solution.append(best["pv"][0])
        board.push_uci(best["pv"][0])
        if board.is_game_over() or len(best["pv"]) < 2 or n == MAX_SOLVER_MOVES - 1:
            break
        reply = best["pv"][1]
        after_reply = board.copy(stack=False)
        after_reply.push_uci(reply)
        if after_reply.is_game_over():
            break
        lines = search(after_reply, PASS2_NODES // 2, multipv=2)
        solution.append(reply)
        board = after_reply
    if len(solution) % 2 == 0:
        solution = solution[:-1]   # always end on a solver move
    return solution


def pass2(job):
    key, fen, played = job
    board = chess.Board(fen)
    lines = search(board, PASS2_NODES, multipv=2)
    solution = forced_line(board, lines)
    board.push_uci(played)
    after = search(board, PASS2_NODES)[0]
    return {"key": key, "lines": lines, "after": after, "solution": solution}


def pass3(job):
    """For my blunders: is there one clear way for the opponent to punish it?"""
    key, fen = job
    board = chess.Board(fen)
    lines = search(board, PASS2_NODES, multipv=2)
    return {"key": key, "lines": lines, "solution": forced_line(board, lines)}


def read_cache(path, key):
    done = {}
    if path.exists():
        with path.open() as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                done[row[key]] = row
    return done


def run(jobs, fn, path, engine_path, workers, label):
    print(f"{label}: {len(jobs)} to do", flush=True)
    with path.open("a") as fh, mp.Pool(workers, start_engine, (engine_path,)) as pool:
        for n, row in enumerate(pool.imap_unordered(fn, jobs), 1):
            fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            fh.flush()
            if n % 100 == 0 or n == len(jobs):
                print(f"{label}: {n}/{len(jobs)}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("username")
    ap.add_argument("--engine", default=shutil.which("stockfish") or "/usr/games/stockfish")
    ap.add_argument("--workers", type=int, default=mp.cpu_count())
    args = ap.parse_args()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    games = list(load_games(args.username))
    p1_path = CACHE_DIR / "pass1.jsonl"
    done = read_cache(p1_path, "id")
    jobs = [(gid, g.board().fen(), [m.uci() for m in g.mainline_moves()])
            for gid, g, _ in games if gid not in done]
    run(jobs, pass1, p1_path, args.engine, args.workers, "pass1")

    done = read_cache(p1_path, "id")
    p2_path = CACHE_DIR / "pass2.jsonl"
    done2 = read_cache(p2_path, "key")
    jobs = []
    for gid, game, color in games:
        evals = done[gid]["evals"]
        board = game.board()
        for ply, move in enumerate(game.mainline_moves()):
            if board.turn == color:
                before, after = evals[ply], evals[ply + 1]
                drop = win_pct(before["score"], color) - win_pct(after["score"], color)
                key = f"{gid}#{ply}"
                if (drop >= CANDIDATE_DROP and before["pv"]
                        and before["pv"][0] != move.uci() and key not in done2):
                    jobs.append((key, board.fen(), move.uci()))
            board.push(move)
    run(jobs, pass2, p2_path, args.engine, args.workers, "pass2")
    done2 = read_cache(p2_path, "key")
    p3_path = CACHE_DIR / "pass3.jsonl"
    done3 = read_cache(p3_path, "key")
    jobs = []
    for gid, game, color in games:
        board = game.board()
        for ply, move in enumerate(game.mainline_moves()):
            key = f"{gid}#{ply}"
            board.push(move)
            row = done2.get(key)
            if not row or key in done3 or board.is_game_over():
                continue
            drop = (win_pct(row["lines"][0]["score"], color)
                    - win_pct(row["after"]["score"], color))
            if drop >= 15 and classify(board, row["after"]["pv"], row["after"]["score"]):
                jobs.append((key, board.fen()))
    run(jobs, pass3, p3_path, args.engine, args.workers, "pass3")
    print("analysis complete", flush=True)


if __name__ == "__main__":
    main()
