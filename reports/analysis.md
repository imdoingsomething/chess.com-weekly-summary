# WizardinOzz: game analysis

1,990 standard games from the last five years, 49,430 of your moves, checked with
Stockfish 16. Full tables are in [stats.md](stats.md), and every mistake is listed
in [mistakes.csv](mistakes.csv).

A **mistake** loses at least 10 points of winning chance, a **blunder** at least 20.
"Recent" means since 22 December 2025 (135 games, so those figures are rougher).

## The short version

You are improving: blunders fell from 9.1% of moves (2022–24) to 8.2% (2025) and
7.3% (recent). Rapid rating went from 475 at the end of 2022 to 683.

The biggest leak is still **loose pieces**, both yours and your opponent's.

## Weak spots, in order

### 1. Leaving pieces to be taken

| what happened | times | per 100 games, all | per 100 games, recent |
|---|---|---|---|
| Piece left undefended and taken | 1,141 | 59 | 52 |
| Piece taken by a cheaper one | 600 | 31 | 26 |

Together that is about 23% of all your mistakes.

- Knights (422) and bishops (412) are what you hang most, then queens (180) and rooks (127).
- In 60% of the undefended cases it was **not** the piece you had just moved. You moved
  something else and left it behind.
- Only about a quarter of these moves were played in under 5 seconds, so moving
  too fast explains only part of it.

**Habit to build:** before moving, check every one of your pieces, not only the one
in your hand: what attacks it, and what defends it once you have moved?

### 2. Missing free material

You passed up an undefended piece 451 times and a capture of a more valuable
piece 166 times. After your opponent made a mistake, your own next move was a
mistake 40% of the time. (Part of that is natural, as there is more to lose in
those positions.)

**Habit to build:** after every opponent move, ask what it stopped defending.

### 3. Knight forks

You walked into 171 knight forks and missed 71 of your own. The rate against you
is higher in recent games (12.6 per 100) than overall (8.8), on a small sample.

### 4. Winning positions that slip away

You reached an 80% winning chance in 1,231 games and lost 32% of them (392 games):

| how those were lost | games |
|---|---|
| On time | 132 |
| Checkmate | 130 |
| Resignation | 102 |
| Abandoned | 28 |

Across all losses, **25% are on time and 11% are abandoned games**. No puzzle
fixes these. A time control with increment (such as 15+10) and finishing every
game you start would.

### 5. Openings, mainly as Black

After move 12 your average winning chance as Black is mostly 28–43%, against
roughly 45–65% as White.

Positions you still get wrong:

- **1. d4 e5 2. c4?** (you are White): take the pawn with `dxe5`.
- **1. d4 d5 2. c4 Nc6 3. Nc3 dxc4 4. e4?**: `d5` is better.

Older habits that have not shown up in the last year: `2... Bc5` (34 times) and
`2... f6` (20 times) after 1. e4 e5 2. Nf3, where `Nc6` defends the pawn.

## What did not stand out

- **Time trouble** does not raise your error rate: moves made with little clock
  left were no worse. Losing on the clock is the problem, as in point 4.
- **Pins and skewers** are far rarer in your games than loose pieces.
- **Endgames** have the lowest error rate (7% of moves, against 16–19% earlier in the
  game), though many endgame moves are easy ones.

## Training plan

1. `puzzles/repeated-mistakes.pgn`: 28 positions you have got wrong three or more
   times. Do these first.
2. `puzzles/start-here.pgn`: 64 puzzles from your most common missed patterns,
   newest and costliest first.
3. `puzzles/find-the-move/hanging-piece-*.pgn` and `capturing-a-more-valuable-piece*.pgn`.
4. `puzzles/spot-the-threat/hanging-piece-*.pgn` and `fork-knight*.pgn`: you play
   your opponent's side and punish your own error, to learn to see it coming.

## Puzzle files

- **find-the-move:** the position before your mistake. Find what you should have
  played. `defence-avoid-*` files are positions where the point was not to allow something.
- **spot-the-threat:** the position after your blunder, with your opponent to move.

Each puzzle is a PGN with the starting position and the solution as the main line,
at most 64 per file. They have not been test-imported into any particular trainer.

## How much to trust this

- Pattern names come from rules I wrote, not from the engine. They passed spot
  checks, but some will be wrong, especially in longer lines. "Winning a pawn" and
  "Other multi-move tactic" are catch-all groups.
- Each mistake gets one "missed" and one "allowed" label at most.
- The engine searched a fixed, modest amount per position. Big errors are reliable;
  borderline ones could change with a deeper search.
