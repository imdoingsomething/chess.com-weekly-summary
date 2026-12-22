#!/usr/bin/env python3
"""Turn cached engine analysis into reports/stats.md, mistakes.csv and puzzle PGNs."""
import argparse
import collections
import csv
import datetime as dt
import json
import re
import shutil

import chess
import chess.pgn

from common import CACHE_DIR, ROOT, load_games, win_pct
from motifs import classify

INACCURACY, MISTAKE, BLUNDER = 5, 10, 20
CHAPTERS = 64   # Lichess study limit per file
DRAWS = {"Game drawn by repetition", "Game drawn by agreement", "Game drawn by stalemate"}


def read_cache(name, key):
    out = {}
    path = CACHE_DIR / name
    if path.exists():
        for line in path.open():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:   # half-written line from an interrupted run
                continue
            out[row[key]] = row
    return out


def time_class(tc):
    if "/" in tc:
        return "daily"
    base, _, inc = tc.partition("+")
    total = int(base) + 40 * int(inc or 0)
    return "bullet" if total < 180 else "blitz" if total < 600 else "rapid"


def phase(board):
    pieces = chess.popcount(board.occupied & ~board.pawns & ~board.kings)
    if pieces <= 6:
        return "endgame"
    return "opening" if board.fullmove_number <= 12 else "middlegame"


def opening_name(headers):
    slug = headers.get("ECOUrl", "").rsplit("/", 1)[-1]
    slug = re.split(r"-?\d+\.", slug)[0]
    words = slug.split("-")
    for n, word in enumerate(words):
        if word in ("Opening", "Defense", "Game", "Gambit", "Attack", "System"):
            return " ".join(words[:n + 1])
    return " ".join(words[:3]) or "Unknown"


def result_for(headers, color):
    r = headers.get("Result")
    if r == "1/2-1/2":
        return 0.5
    return 1.0 if (r == "1-0") == (color == chess.WHITE) else 0.0


def collect(username):
    p1 = read_cache("pass1.jsonl", "id")
    p2 = read_cache("pass2.jsonl", "key")
    games, moves = [], []
    for gid, game, color in load_games(username):
        if gid not in p1:
            continue
        h = game.headers
        evals = p1[gid]["evals"]
        side = "White" if color == chess.WHITE else "Black"
        info = {
            "id": gid, "date": h.get("UTCDate", h.get("Date", "")).replace(".", "-"),
            "color": side, "tc": time_class(h.get("TimeControl", "600")),
            "rating": int(h.get(f"{side}Elo", 0) or 0), "result": result_for(h, color),
            "termination": h.get("Termination", ""), "opening": opening_name(h),
            "best_win": 0.0, "worst_win": 100.0, "win12": None, "plies": len(evals) - 1,
        }
        base, _, inc = h.get("TimeControl", "").partition("+")
        inc = int(inc or 0)
        clocks = {chess.WHITE: None, chess.BLACK: None}
        if base.isdigit():
            clocks = {chess.WHITE: float(base), chess.BLACK: float(base)}
        node, board, prev_drop = game, game.board(), 0.0
        for ply, child in enumerate(game.mainline()):
            move, mover = child.move, board.turn
            w_before = win_pct(evals[ply]["score"], color)
            w_after = win_pct(evals[ply + 1]["score"], color)
            info["best_win"] = max(info["best_win"], w_after)
            info["worst_win"] = min(info["worst_win"], w_after)
            if ply == 23:
                info["win12"] = w_after
            clock = child.clock()
            left = clocks[mover]
            spent = None
            if clock is not None and left is not None:
                spent = max(0.0, left - clock + inc)
            if clock is not None:
                clocks[mover] = clock
            if mover != color:
                prev_drop = max(0.0, w_after - w_before)  # what the opponent gave away
            else:
                m = {"game": info, "key": f"{gid}#{ply}", "ply": ply, "fen": board.fen(),
                     "move": move.uci(), "san": board.san(move), "phase": phase(board),
                     "move_no": board.fullmove_number, "clock": left, "spent": spent,
                     "base": int(base) if base.isdigit() else None,
                     "piece": chess.piece_name(board.piece_type_at(move.from_square)),
                     "drop": max(0.0, w_before - w_after), "after_opp_error": prev_drop >= MISTAKE,
                     "missed": None, "allowed": None, "best": None, "solution": []}
                if evals[ply]["pv"][:1] == [move.uci()]:
                    m["drop"] = 0.0     # you played the engine's choice; the gap is noise
                row = p2.get(m["key"])
                if row:
                    best, after = row["lines"][0], row["after"]
                    m["win_before"] = win_pct(best["score"], color)
                    m["win_after"] = win_pct(after["score"], color)
                    m["drop"] = max(0.0, m["win_before"] - m["win_after"])
                    if best["pv"] and best["pv"][0] == move.uci():
                        m["drop"] = 0.0
                    if m["drop"] >= MISTAKE:
                        m["best"] = best["pv"][0]
                        m["best_line"] = best
                        m["solution"] = row["solution"]
                        m["missed"] = classify(board, best["pv"], best["score"])
                        reply = board.copy(stack=False)
                        reply.push(move)
                        m["allowed"] = classify(reply, after["pv"], after["score"])
                moves.append(m)
            board.push(move)
        games.append(info)
    return games, moves


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "-"


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def error_rows(moves, key, order=None):
    groups = collections.defaultdict(list)
    for m in moves:
        k = key(m)
        if k is not None:
            groups[k].append(m)
    keys = order or sorted(groups, key=lambda k: -len(groups[k]))
    return [(k, len(g), pct(sum(x["drop"] >= BLUNDER for x in g), len(g)),
             pct(sum(x["drop"] >= MISTAKE for x in g), len(g)),
             f"{sum(x['drop'] for x in g) / len(g):.2f}")
            for k in keys if (g := groups.get(k))]


ERR = ["moves", "blunder rate", "mistake+ rate", "avg win% lost"]


def score(games):
    return pct(sum(g["result"] for g in games), len(games))


def build_stats(games, moves, recent_from):
    out = ["# Statistics", "",
           f"{len(games)} standard games, {len(moves)} of your moves analysed. "
           f"\"Recent\" means since {recent_from}. A mistake loses at least "
           f"{MISTAKE} points of winning chance; a blunder at least {BLUNDER}.", ""]

    def section(title, headers, rows):
        out.extend([f"## {title}", "", table(headers, rows)])

    by = collections.defaultdict(list)
    for g in games:
        by[(g["tc"], g["date"][:4])].append(g)
    section("Results and rating by time control and year",
            ["time control", "year", "games", "score", "first rating", "last rating"],
            [(tc, y, len(v), score(v), v[0]["rating"], v[-1]["rating"])
             for (tc, y), v in sorted((k, sorted(v, key=lambda g: g["date"]))
                                      for k, v in by.items())])

    recent = [m for m in moves if m["game"]["date"] >= recent_from]
    for label, subset in (("all", moves), ("recent", recent)):
        errors = [m for m in subset if m["drop"] >= MISTAKE]
        for kind, title in (("missed", "Patterns you missed"),
                            ("allowed", "Patterns you allowed against yourself")):
            c = collections.Counter(m[kind] for m in errors if m[kind])
            b = collections.Counter(m[kind] for m in errors if m[kind] and m["drop"] >= BLUNDER)
            section(f"{title} ({label} games)",
                    ["pattern", "times", "of which blunders", "per 100 games"],
                    [(k, v, b[k], f"{100 * v / len({m['game']['id'] for m in subset}):.1f}")
                     for k, v in c.most_common()])
        section(f"Errors with no tactic on either side ({label} games)",
                ["phase", "count"],
                collections.Counter(m["phase"] for m in errors
                                    if not m["missed"] and not m["allowed"]).most_common())

    section("By phase", ["phase", *ERR],
            error_rows(moves, lambda m: m["phase"], ["opening", "middlegame", "endgame"]))
    section("By time control", ["time control", *ERR], error_rows(moves, lambda m: m["game"]["tc"]))
    section("By piece you moved", ["piece", *ERR], error_rows(moves, lambda m: m["piece"]))

    def clock_left(m):
        if not m["base"] or m["clock"] is None or m["game"]["tc"] == "daily":
            return None
        f = m["clock"] / m["base"]
        return "over 50%" if f > .5 else "25-50%" if f > .25 else "10-25%" if f > .1 else "under 10%"

    def spent(m):
        if m["spent"] is None or m["game"]["tc"] != "rapid":
            return None
        s = m["spent"]
        return "under 3s" if s < 3 else "3-10s" if s < 10 else "10-30s" if s < 30 else "over 30s"

    mid = [m for m in moves if m["move_no"] > 8]
    section("By clock remaining (after move 8)", ["clock left", *ERR],
            error_rows(mid, clock_left, ["over 50%", "25-50%", "10-25%", "under 10%"]))
    section("By time spent on the move (rapid, after move 8)", ["time spent", *ERR],
            error_rows(mid, spent, ["under 3s", "3-10s", "10-30s", "over 30s"]))
    section("Right after your opponent made a mistake", ["situation", *ERR],
            error_rows(moves, lambda m: "opponent just erred" if m["after_opp_error"]
                       else "otherwise"))

    for side in ("White", "Black"):
        groups = collections.defaultdict(list)
        for g in games:
            if g["color"] == side and g["plies"] >= 2:
                groups[g["opening"]].append(g)
        rows = []
        for name, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:12]:
            w = [g["win12"] for g in v if g["win12"] is not None]
            rows.append((name, len(v), score(v), f"{sum(w) / len(w):.0f}" if w else "-"))
        section(f"Openings as {side}", ["opening", "games", "score", "avg win% after move 12"], rows)

    ahead = [g for g in games if g["best_win"] >= 80]
    behind = [g for g in games if g["worst_win"] <= 20]
    section("Converting and fighting back", ["situation", "games", "won", "drawn", "lost"],
            [(n, len(v), *(pct(sum(g["result"] == r for g in v), len(v)) for r in (1.0, .5, 0.0)))
             for n, v in (("You reached 80% winning chance", ahead),
                          ("You fell to 20% winning chance", behind))])

    def how(g):
        t = g["termination"]
        for word in ("checkmate", "resignation", "on time", "abandoned"):
            if word in t:
                return word
        return "other"

    lost = [g for g in games if g["result"] == 0]
    section("How you lose", ["ending", "games", "share"],
            [(k, v, pct(v, len(lost))) for k, v in collections.Counter(map(how, lost)).most_common()])
    return "\n".join(out)


def puzzle(fen, solution, theme, m, comment):
    board = chess.Board(fen)
    game = chess.pgn.Game()
    game.setup(board)
    g = m["game"]
    game.headers.update({"Event": theme, "Site": g["id"], "Date": g["date"].replace("-", "."),
                         "White": "White to move" if board.turn else "Black to move",
                         "Black": f"move {m['move_no']}, {g['tc']}", "Result": "*",
                         "Orientation": "white" if board.turn else "black"})
    game.comment = comment
    node = game
    for uci in solution:
        node = node.add_variation(chess.Move.from_uci(uci))
    return str(game)


def finish_mate(fen, solution, line):
    """A mate puzzle must end in mate, even if later moves had alternatives."""
    board = chess.Board(fen)
    mating = board.turn == (line["score"][1] > 0) if line["score"][0] == "mate" else False
    if not mating or len(line["pv"]) > 2 * 4:
        return solution
    for uci in line["pv"]:
        board.push_uci(uci)
    return line["pv"] if board.is_checkmate() else solution


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def write_set(folder, themes, recent_from):
    folder.mkdir(parents=True)
    for theme, items in sorted(themes.items()):
        # recent first, then the costliest
        items.sort(key=lambda x: (x[0]["game"]["date"] >= recent_from, x[0]["drop"]), reverse=True)
        for n in range(0, len(items), CHAPTERS):
            part = f"-{n // CHAPTERS + 1}" if len(items) > CHAPTERS else ""
            (folder / f"{slug(theme)}{part}.pgn").write_text(
                "\n\n".join(p for _, p in items[n:n + CHAPTERS]) + "\n")


def build_puzzles(moves, recent_from):
    p3 = read_cache("pass3.jsonl", "key")
    find, punish, seen = collections.defaultdict(list), collections.defaultdict(list), set()
    for m in moves:
        if m["drop"] < MISTAKE:
            continue
        board = chess.Board(m["fen"])
        epd = board.epd()
        best_is_quiet = not m["missed"]
        if (m["solution"] and epd not in seen and m["win_before"] >= 35
                and (not best_is_quiet or (m["allowed"] and m["drop"] >= BLUNDER))):
            seen.add(epd)
            theme = m["missed"] or f"Defence - avoid {m['allowed']}"
            note = f"You played {m['san']}."
            m["solution"] = finish_mate(m["fen"], m["solution"], m["best_line"])
            find[theme].append((m, puzzle(m["fen"], m["solution"], theme, m, note)))
        row = p3.get(m["key"])
        if row and row["solution"] and m["allowed"]:
            board.push_uci(m["move"])
            if board.epd() not in seen:
                seen.add(board.epd())
                note = f"This followed your move {m['san']}. Find the punishment."
                line = finish_mate(board.fen(), row["solution"], row["lines"][0])
                punish[m["allowed"]].append(
                    (m, puzzle(board.fen(), line, m["allowed"], m, note)))

    out = ROOT / "puzzles"
    shutil.rmtree(out, ignore_errors=True)
    write_set(out / "find-the-move", find, recent_from)
    write_set(out / "spot-the-threat", punish, recent_from)
    # one starter file: newest, costliest puzzles from the most frequent themes
    common = sorted((t for t in find if not t.startswith("Other")), key=lambda t: -len(find[t]))[:8]
    starter = []
    for theme in common:
        ranked = sorted(find[theme], reverse=True,
                        key=lambda x: (x[0]["game"]["date"] >= recent_from, x[0]["drop"]))
        starter += [p for _, p in ranked[:CHAPTERS // len(common)]]
    (out / "start-here.pgn").write_text("\n\n".join(starter) + "\n")
    return {"find-the-move": {k: len(v) for k, v in find.items()},
            "spot-the-threat": {k: len(v) for k, v in punish.items()}}


def build_repeats(moves, recent_from, min_times=3):
    """Positions where you have gone wrong again and again, with the engine's move."""
    groups = collections.defaultdict(list)
    for m in moves:
        if m["drop"] >= MISTAKE:
            groups[(chess.Board(m["fen"]).epd(), m["san"])].append(m)
    chapters = []
    ranked = sorted(groups.values(), reverse=True, key=lambda v: (
        sum(m["game"]["date"] >= recent_from for m in v), len(v)))
    for v in ranked:
        if len(v) >= min_times:
            m = v[-1]
            note = f"You have played {m['san']} here {len(v)} times."
            line = m["best_line"]["pv"][:3]
            line = line[:len(line) - 1 + len(line) % 2]    # end on your own move
            chapters.append(puzzle(m["fen"], line, "Repeated mistake", m, note))
    (ROOT / "puzzles" / "repeated-mistakes.pgn").write_text("\n\n".join(chapters[:CHAPTERS]) + "\n")
    return len(chapters)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("username")
    args = ap.parse_args()
    recent_from = (dt.date.today() - dt.timedelta(days=365)).isoformat()
    games, moves = collect(args.username)
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "stats.md").write_text(build_stats(games, moves, recent_from))
    with (reports / "mistakes.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "game", "time_control", "move_no", "phase", "fen", "played",
                    "best_uci", "win_chance_lost", "missed", "allowed", "clock_seconds"])
        for m in moves:
            if m["drop"] >= MISTAKE:
                w.writerow([m["game"]["date"], m["game"]["id"], m["game"]["tc"], m["move_no"],
                            m["phase"], m["fen"], m["san"], m["best"], round(m["drop"], 1),
                            m["missed"], m["allowed"], m["clock"]])
    print(json.dumps(build_puzzles(moves, recent_from), indent=1))
    print("repeated-mistake positions:", build_repeats(moves, recent_from))


if __name__ == "__main__":
    main()
