# all_fives.py
"""
All Fives (Muggins) Dominoes - Engine

Implements rules requested so far, plus NEW changes:

NEW CHANGE A (draw requirement message support)
- If a player has no legal move AND boneyard is not empty, the engine can provide a
  user-facing instruction message:
    "No playable tiles — you must draw until you can play (or the boneyard is empty)."
  (GUI/console should display this; engine does not print.)

NEW CHANGE B (opening play consumes the turn)
- If the opening tile is played automatically (forced highest double), that DOES count as the opener's turn.
  The next player should be the player AFTER the opener.
- The engine now provides `apply_forced_opening(...)` to do this correctly and return the next player index.

This file is designed to be imported by your GUI/console.

Exports:
- Domino, Board, Player
- make_double_six_set, score_if_five
- start_rule, apply_forced_opening
- choose_bot_move
- leftover_pips
- turn_instruction_if_must_draw
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict
import random


# -----------------------------
# Domino / Deck
# -----------------------------

@dataclass(frozen=True)
class Domino:
    a: int
    b: int

    def is_double(self) -> bool:
        return self.a == self.b

    def flipped(self) -> "Domino":
        return Domino(self.b, self.a)

    def pips(self) -> int:
        return self.a + self.b

    def __str__(self) -> str:
        return f"[{self.a}|{self.b}]"


def make_double_six_set() -> List[Domino]:
    tiles: List[Domino] = []
    for i in range(7):
        for j in range(i, 7):
            tiles.append(Domino(i, j))
    return tiles


def score_if_five(total: int) -> int:
    return total if total % 5 == 0 else 0


# -----------------------------
# Player
# -----------------------------

class Player:
    def __init__(self, name: str, is_bot: bool = False) -> None:
        self.name = name
        self.is_bot = is_bot
        self.hand: List[Domino] = []
        self.score: int = 0

    def draw(self, boneyard: List[Domino]) -> Optional[Domino]:
        if not boneyard:
            return None
        t = boneyard.pop()
        self.hand.append(t)
        return t

    def remove_tile(self, t: Domino) -> None:
        self.hand.remove(t)

    def __repr__(self) -> str:
        return f"Player(name={self.name!r}, bot={self.is_bot}, score={self.score}, tiles={len(self.hand)})"


# -----------------------------
# Board
# -----------------------------

class Board:
    """
    Line stage:
      - line_tiles is a chain left->right
      - line_left / line_right are current open values
      - spinner_value/index set when first double is played

    Branching stage:
      - spinner_value fixed
      - arms N/E/S/W from spinner
      - ends[arm] is the current open value at that arm (None if not started)
      - N/S cannot be started until both E and W are started.

    Spinner counting rule (your variant):
      - In branching stage, spinner contributes ONLY for missing E/W.
        * If E not started -> add spinner_value
        * If W not started -> add spinner_value
        * N/S being absent never adds spinner points
    """

    def __init__(self) -> None:
        # line
        self.line_tiles: List[Domino] = []
        self.line_left: Optional[int] = None
        self.line_right: Optional[int] = None

        # spinner tracking in line
        self.spinner_value: Optional[int] = None
        self.spinner_index: Optional[int] = None

        # branching
        self.branching: bool = False
        self.arm_tiles: Dict[str, List[Domino]] = {"N": [], "E": [], "S": [], "W": []}
        self.ends: Dict[str, Optional[int]] = {"N": None, "E": None, "S": None, "W": None}

    def is_empty(self) -> bool:
        return (not self.line_tiles) and (not self.branching)

    def ew_unlocked(self) -> bool:
        """N/S locked until BOTH E and W are started."""
        return self.ends["E"] is not None and self.ends["W"] is not None

    def _spinner_has_both_line_sides(self) -> bool:
        """In line stage, E/W are 'covered' if tiles exist on both sides of spinner in the line."""
        if self.spinner_index is None:
            return False
        return 0 < self.spinner_index < (len(self.line_tiles) - 1)

    # ----- legal moves -----

    def legal_moves(self, d: Domino) -> List[Tuple[str, Domino]]:
        """
        Returns list of (code, oriented_domino).
        codes:
          FIRST
          L / R (line)
          N/E/S/W (branching; and in line stage, only N/S allowed to start branching,
                  and only after spinner has tiles on BOTH sides in the line.)
        Oriented domino is oriented so that:
          - For L: oriented.a becomes new left end (outward)
          - For R: oriented.b becomes new right end (outward)
          - For arm: oriented.a matches attachment; oriented.b becomes new open end.
        """
        if (not self.branching) and (not self.line_tiles):
            if d.is_double():
                return [("FIRST", d)]
            return [("FIRST", d), ("FIRST", d.flipped())]

        moves: List[Tuple[str, Domino]] = []

        if not self.branching:
            assert self.line_left is not None and self.line_right is not None

            # Match left end
            if d.a == self.line_left:
                moves.append(("L", d.flipped()))
            if d.b == self.line_left:
                moves.append(("L", d))

            # Match right end
            if d.a == self.line_right:
                moves.append(("R", d))
            if d.b == self.line_right:
                moves.append(("R", d.flipped()))

            # Start branching (N/S only), only when spinner exists AND has both sides covered in the line
            if self.spinner_value is not None and self._spinner_has_both_line_sides():
                sv = self.spinner_value
                for arm in ("N", "S"):
                    if d.a == sv:
                        moves.append((arm, d))
                    if d.b == sv and d.a != sv:
                        moves.append((arm, d.flipped()))

            return self._dedupe(moves)

        # branching stage
        assert self.spinner_value is not None
        sv = self.spinner_value

        # extend started arms
        for arm, endv in self.ends.items():
            if endv is None:
                continue
            if d.a == endv:
                moves.append((arm, d))
            if d.b == endv:
                moves.append((arm, d.flipped()))

        # start new arms from spinner (respect N/S lock)
        for arm, endv in self.ends.items():
            if endv is not None:
                continue
            if arm in ("N", "S") and not self.ew_unlocked():
                continue
            if d.a == sv:
                moves.append((arm, d))
            if d.b == sv and d.a != sv:
                moves.append((arm, d.flipped()))

        return self._dedupe(moves)

    # ----- apply moves -----

    def place(self, code: str, d: Domino) -> None:
        if code == "FIRST":
            self._start(d)
            return

        if not self.branching:
            assert self.line_left is not None and self.line_right is not None

            # If spinner not set and a double is played now, it becomes spinner
            if self.spinner_value is None and d.is_double():
                self.spinner_value = d.a

            if code == "L":
                self.line_tiles.insert(0, d)
                self.line_left = d.a
                if self.spinner_index is not None:
                    self.spinner_index += 1
                if self.spinner_index is None and self.spinner_value is not None and d.is_double():
                    self.spinner_index = 0
                return

            if code == "R":
                self.line_tiles.append(d)
                self.line_right = d.b
                if self.spinner_index is None and self.spinner_value is not None and d.is_double():
                    self.spinner_index = len(self.line_tiles) - 1
                return

            # Starting an arm triggers branching conversion
            if self.spinner_value is None or self.spinner_index is None:
                raise ValueError("Cannot start branching without a known spinner on the line.")
            self._convert_line_to_arms()
            self.branching = True
            self._place_on_arm(code, d)
            return

        # branching stage
        self._place_on_arm(code, d)

    def _start(self, d: Domino) -> None:
        self.line_tiles = [d]
        self.line_left = d.a
        self.line_right = d.b
        if d.is_double():
            self.spinner_value = d.a
            self.spinner_index = 0
        else:
            self.spinner_value = None
            self.spinner_index = None

    def _convert_line_to_arms(self) -> None:
        assert self.spinner_index is not None and self.spinner_value is not None
        si = self.spinner_index
        if not self.line_tiles[si].is_double():
            raise ValueError("Spinner index does not point to a double.")

        self.arm_tiles = {"N": [], "E": [], "S": [], "W": []}
        self.ends = {"N": None, "E": None, "S": None, "W": None}

        # Right of spinner => E arm (in order)
        right_chain = self.line_tiles[si + 1 :]
        # Left of spinner => W arm (closest-to-spinner first)
        left_chain = list(reversed(self.line_tiles[:si]))

        self.arm_tiles["E"] = right_chain
        self.arm_tiles["W"] = left_chain

        if right_chain:
            assert self.line_right is not None
            self.ends["E"] = self.line_right
        if left_chain:
            assert self.line_left is not None
            self.ends["W"] = self.line_left

    def _place_on_arm(self, arm: str, d: Domino) -> None:
        assert self.spinner_value is not None

        if arm in ("N", "S") and not self.ew_unlocked():
            raise ValueError("N/S locked until both E and W are started.")

        if self.ends[arm] is None:
            # starting arm from spinner
            if d.a != self.spinner_value:
                raise ValueError("Tile does not attach to spinner.")
            self.arm_tiles[arm].append(d)
            self.ends[arm] = d.b
        else:
            # extending arm from end
            if d.a != self.ends[arm]:
                raise ValueError("Tile does not match arm end.")
            self.arm_tiles[arm].append(d)
            self.ends[arm] = d.b

    # ----- scoring -----

    def open_ends_list(self) -> List[int]:
        """
        Returns open-end contributions (already including double-end doubling).
        """
        if (not self.branching) and (not self.line_tiles):
            return []

        # line stage
        if not self.branching:
            if len(self.line_tiles) == 1:
                t = self.line_tiles[0]
                if t.is_double():
                    return [t.a, t.a]  # e.g. 5|5 => 10
                return [t.a, t.b]

            assert self.line_left is not None and self.line_right is not None
            ends: List[int] = []

            lv = self.line_left
            if self.line_tiles[0].is_double():
                ends.extend([lv, lv])
            else:
                ends.append(lv)

            rv = self.line_right
            if self.line_tiles[-1].is_double():
                ends.extend([rv, rv])
            else:
                ends.append(rv)

            return ends

        # branching stage
        assert self.spinner_value is not None
        ends: List[int] = []

        # arm ends
        for arm in ("N", "E", "S", "W"):
            endv = self.ends[arm]
            if endv is None:
                continue
            tiles = self.arm_tiles[arm]
            if tiles and tiles[-1].is_double():
                ends.extend([endv, endv])
            else:
                ends.append(endv)

        # spinner contributes only for missing E/W
        if self.ends["E"] is None:
            ends.append(self.spinner_value)
        if self.ends["W"] is None:
            ends.append(self.spinner_value)

        return ends

    def open_ends_sum(self) -> int:
        return sum(self.open_ends_list())

    # ----- misc -----

    def _dedupe(self, moves: List[Tuple[str, Domino]]) -> List[Tuple[str, Domino]]:
        seen = set()
        out: List[Tuple[str, Domino]] = []
        for code, od in moves:
            key = (code, od.a, od.b)
            if key not in seen:
                seen.add(key)
                out.append((code, od))
        return out


# -----------------------------
# Start rule + turn handling
# -----------------------------

def start_rule(players: list[Player], hand_no: int, starting_pi: int | None) -> tuple[int, Domino | None]:
    """
    Returns (start_pi, forced_open_tile_or_None)

    Rules:
    - Hand 0 (first hand of match):
        - If any player has a double: highest double is forced opening (and becomes spinner).
        - If no doubles: starting player may open with ANY tile (forced None).
    - Hand 1+:
        - Starting player is the previous hand winner.
        - Opening is NEVER forced; starting player may open with ANY tile (forced None).
        - Spinner is first double played later (or opening tile if it's a double).
    """
    if starting_pi is not None:
        start_pi = starting_pi
    else:
        start_pi = 0  # fallback; you likely already compute something else

    if hand_no > 0:
        return start_pi, None  # no forced highest-double after first hand

    # hand 0: try to force highest double if any exist
    best = None  # (double_value, pi, tile)
    for pi, p in enumerate(players):
        for t in p.hand:
            if t.is_double():
                cand = (t.a, pi, t)
                if best is None or cand[0] > best[0]:
                    best = cand

    if best is not None:
        _, pi, tile = best
        return pi, tile

    # no doubles on first hand => no forced opening
    return start_pi, None



def apply_forced_opening(players: List[Player], board: Board, opener_index: int, forced_double: Domino) -> Tuple[int, int]:
    """
    Applies the forced opening play to the board and returns:
      (gain_points, next_player_index)

    This enforces your rule:
      - the opening play counts as the opener's turn
      - next player is (opener_index + 1) % num_players
    """
    opener = players[opener_index]
    opener.remove_tile(forced_double)
    board.place("FIRST", forced_double)

    gain = score_if_five(board.open_ends_sum())
    if gain:
        opener.score += gain

    next_pi = (opener_index + 1) % len(players)
    return gain, next_pi


# -----------------------------
# Draw-required instruction (NEW)
# -----------------------------

def turn_instruction_if_must_draw(board: Board, player: Player, boneyard: List[Domino]) -> Optional[str]:
    """
    If the player has no legal move AND boneyard is not empty, return the instruction string
    that your GUI/console should display. Otherwise return None.
    """
    if not boneyard:
        return None
    for t in player.hand:
        if board.legal_moves(t):
            return None
    return "No playable tiles — you must draw until you can play (or the boneyard is empty)."


# -----------------------------
# End-of-hand bonus
# -----------------------------

def leftover_pips(players: List[Player], winner: Player) -> int:
    total = 0
    for p in players:
        if p is winner:
            continue
        total += sum(t.pips() for t in p.hand)
    return total


# -----------------------------
# Bot move chooser
# -----------------------------

def choose_bot_move(board: Board, player: Player) -> Optional[Tuple[Domino, str, Domino]]:
    """
    Bot chooses the move that maximizes immediate score. Tie-break by higher pip sum.
    Returns (original_tile, code, oriented_tile) or None if no legal move.
    """
    best = None  # (gain, pip_sum, tile, code, oriented)
    for tile in player.hand:
        for code, oriented in board.legal_moves(tile):
            tmp = _clone_board(board)
            tmp.place(code, oriented)
            gain = score_if_five(tmp.open_ends_sum())
            rank = (gain, oriented.pips())
            if best is None or rank > (best[0], best[1]):
                best = (gain, oriented.pips(), tile, code, oriented)
    if best is None:
        return None
    _, _, tile, code, oriented = best
    return (tile, code, oriented)


def _clone_board(board: Board) -> Board:
    b = Board()
    b.line_tiles = list(board.line_tiles)
    b.line_left = board.line_left
    b.line_right = board.line_right
    b.spinner_value = board.spinner_value
    b.spinner_index = board.spinner_index
    b.branching = board.branching
    b.arm_tiles = {k: list(v) for k, v in board.arm_tiles.items()}
    b.ends = dict(board.ends)
    return b
