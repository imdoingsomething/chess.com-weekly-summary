"""Heuristic tactical-pattern labels for an engine line.

classify(board, pv, score) describes what the side to move achieves with `pv`.
Returns None when the line neither mates nor wins material (a positional idea).
The labels are rules of thumb: each line gets one, the most specific that fits.
"""
import chess

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
         chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def material(board, color):
    return sum(VALUE[t] * (len(board.pieces(t, color)) - len(board.pieces(t, not color)))
               for t in range(chess.PAWN, chess.KING))


def material_gain(board, moves, max_plies=8):
    """Material won by the side to move, measured where the captures stop."""
    color, board = board.turn, board.copy(stack=False)
    start = material(board, color)
    gains = [0]
    captures = []
    for move in moves[:max_plies + 1]:
        captures.append(board.is_capture(move) or bool(move.promotion))
        board.push(move)
        gains.append(material(board, color) - start)
    for n in range(min(len(captures), max_plies), 0, -1):
        # quiet point: opponent has replied (even n) or nothing is left to recapture
        if (n == len(captures) or not captures[n]) and (n % 2 == 0 or len(captures) == n):
            return gains[n]
    return gains[min(len(gains) - 1, 1)]


def mate_label(board, moves):
    board = board.copy(stack=False)
    winner = board.turn
    for move in moves:
        board.push(move)
    n = (len(moves) + 1) // 2
    if not board.is_checkmate() or board.turn == winner:
        return "Long forced mate"
    king = board.king(board.turn)
    checkers = list(board.checkers())
    home = 0 if board.turn == chess.WHITE else 7
    step = 1 if board.turn == chess.WHITE else -1
    if chess.square_rank(king) == home:
        front = [s for s in chess.SquareSet(chess.BB_KING_ATTACKS[king])
                 if chess.square_rank(s) == home + step]
        blocked = sum(board.color_at(s) == board.turn for s in front)
        if blocked >= 2 and any(board.piece_type_at(c) in (chess.ROOK, chess.QUEEN)
                                and chess.square_rank(c) == home for c in checkers):
            return "Back-rank mate"
    if (len(checkers) == 1 and board.piece_type_at(checkers[0]) == chess.KNIGHT
            and all(board.color_at(s) == board.turn
                    for s in chess.SquareSet(chess.BB_KING_ATTACKS[king]))):
        return "Smothered mate"
    return f"Mate in {n}" if n <= 3 else "Long forced mate"


def is_target(board, square, attacker_value, color):
    """Is the enemy piece on `square` worth attacking?"""
    piece = board.piece_at(square)
    if piece.piece_type == chess.KING:
        return True
    return (VALUE[piece.piece_type] > attacker_value
            or (piece.piece_type != chess.PAWN and not board.attackers(not color, square)))


def line_pair(board, slider_sq, color):
    """Yield (front, behind) enemy piece values lined up on a slider's rays."""
    for front in board.attacks(slider_sq):
        if board.color_at(front) != (not color):
            continue
        xray = board.copy(stack=False)
        xray.remove_piece_at(front)
        for behind in xray.attacks(slider_sq) - board.attacks(slider_sq):
            if (xray.color_at(behind) == (not color)
                    and chess.BB_RAYS[slider_sq][front] & chess.BB_SQUARES[behind]):
                yield front, behind


def classify(board, pv, score):
    color = board.turn
    moves = []
    probe = board.copy(stack=False)
    for uci in pv:
        move = chess.Move.from_uci(uci)
        if not probe.is_legal(move):
            break
        moves.append(move)
        probe.push(move)
    if not moves:
        return None
    if score[0] == "mate" and (score[1] > 0) == (color == chess.WHITE):
        return mate_label(board, moves)
    gain = material_gain(board, moves)
    if gain < 1:
        return None

    first = moves[0]
    mover = board.piece_at(first.from_square).piece_type
    captured = board.piece_type_at(first.to_square)
    after = board.copy(stack=False)
    after.push(first)
    to = first.to_square
    later_captures = {m.to_square for m in moves[2::2] if board.piece_at(m.to_square)}

    if first.promotion:
        return "Promotion"
    if captured and captured != chess.PAWN and not board.attackers(not color, first.to_square):
        return "Hanging piece"
    if captured and VALUE[captured] > VALUE[mover] + 1:
        return "Capturing a more valuable piece"

    value = VALUE[mover]
    targets = [s for s in after.attacks(to)
               if after.color_at(s) == (not color) and is_target(after, s, value, color)]
    safe = not after.attackers(not color, to) or (
        after.attackers(color, to)
        and min(VALUE[after.piece_type_at(a)] for a in after.attackers(not color, to)) >= value)
    if len(targets) >= 2 and (safe or after.is_check()):
        return f"Fork ({chess.piece_name(mover)})"

    # discovered attack: another slider now hits something it did not before
    for sq in chess.SquareSet(after.occupied_co[color]):
        if sq == to or after.piece_type_at(sq) not in SLIDERS:
            continue
        for t in after.attacks(sq) - board.attacks(sq):
            if (after.color_at(t) == (not color)
                    and (t in later_captures or after.piece_type_at(t) == chess.KING)
                    and is_target(after, t, VALUE[after.piece_type_at(sq)], color)):
                return "Discovered attack"

    if mover in SLIDERS:
        slider_sq = to
        for front, behind in line_pair(after, to, color):
            f, b = VALUE[after.piece_type_at(front)], VALUE[after.piece_type_at(behind)]
            used = (front in later_captures or behind in later_captures    # or it must sell itself
                    or (len(moves) > 1 and moves[1].from_square == front
                        and moves[1].to_square == slider_sq))
            if not used or after.piece_type_at(front) == chess.PAWN:
                continue
            if b > f and b >= 5:
                return "Pin"
            if f > b >= 3 and behind in later_captures:
                return "Skewer"

    if after.is_pinned(not color, to) or any(
            after.is_pinned(not color, a) for a in after.attackers(not color, to)):
        return "Exploiting a pin"
    for t in chess.SquareSet(after.occupied_co[not color]):
        if after.is_pinned(not color, t) and t in later_captures:
            return "Exploiting a pin"

    if captured:
        guarded = [s for s in later_captures
                   if s != first.to_square and board.color_at(s) == (not color)
                   and first.to_square in board.attackers(not color, s)]
        if guarded:
            return "Removing the defender"

    for t in later_captures:
        if (after.color_at(t) == (not color) and t != to
                and after.piece_type_at(t) not in (chess.PAWN, chess.KING)
                and after.attackers(color, t) and trapped(after, t)):
            return "Trapped piece"

    if any(m.promotion for m in moves[:7:2]):
        return "Promotion"
    if gain < 2:
        return "Winning a pawn"
    if after.is_check():
        return "Check-driven combination"
    return "Other multi-move tactic"


def trapped(board, square):
    """True if the piece on `square` (side to move's) has no safe square."""
    piece = board.piece_at(square)
    if board.turn != piece.color or board.is_check():
        return False
    for move in board.legal_moves:
        if move.from_square != square:
            continue
        taken = board.piece_type_at(move.to_square)
        if taken and VALUE[taken] >= VALUE[piece.piece_type]:
            return False
        attackers = board.attackers(not piece.color, move.to_square)
        if not attackers or (
                board.attackers(piece.color, move.to_square) - chess.SquareSet([square])
                and min(VALUE[board.piece_type_at(a)] for a in attackers) >= VALUE[piece.piece_type]):
            return False
    return True
