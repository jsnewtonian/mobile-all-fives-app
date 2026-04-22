"""
All Fives (Muggins) Dominoes - Kivy Mobile Version (paste-in replacement main.py)

Requested changes implemented:
1) No cardinal-direction buttons.
   - When a human selects a domino, the board shows clickable circular markers
     at every legal placement location for that selected domino.
   - Tap a marker to play the selected domino there.

2) DRAW button moved to the top bar.

3) Bot “seats” shown around the board:
   - Left seat = Bot 1 (if present)
   - Right seat = Bot 2 (if present)
   - Top seat = Bot 3 (if present)
   Each seat shows:
   - Current score
   - Their current hand rendered as pip dominoes (rotated 180° so it’s upside down)

4) Board renderer remains pip-based and auto-scales domino size when crowded.
   - Layout bends once when near edges.

Paste this entire file into Mobile/main.py.
"""

from __future__ import annotations

import random
from typing import List, Tuple, Optional, Dict

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition
from kivy.uix.widget import Widget

from kivy.graphics import (
    Color, Rectangle, RoundedRectangle, Line, Ellipse,
    PushMatrix, PopMatrix, Rotate, Translate
)

# ---- Engine imports ----
import sys as _sys
import os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from engine.all_fives import (
    Domino, Board, Player, make_double_six_set,
    start_rule, apply_forced_opening, leftover_pips,
    choose_bot_move, score_if_five,
)

# ========================
# Base sizing (scaled dynamically)
# ========================
BASE_TILE_W = dp(72)
BASE_TILE_H = dp(36)
BASE_SPACING = dp(3)
BASE_MARGIN = dp(20)

# Pip colors by face value
PIP_COLORS = {
    0: (0, 0, 0, 0),
    1: (0.95, 0.18, 0.18, 1),
    2: (1.00, 0.55, 0.10, 1),
    3: (0.55, 0.10, 0.88, 1),
    4: (0.15, 0.35, 0.90, 1),
    5: (0.85, 0.10, 0.20, 1),
    6: (0.10, 0.70, 0.50, 1),
}

BG_DARK   = (0.07, 0.12, 0.22, 1)
PANEL_DARK = (0.10, 0.18, 0.32, 1)

DIR_V = {
    "N": (0, 1),
    "S": (0, -1),
    "E": (1, 0),
    "W": (-1, 0),
}


# ========================
# Game Manager
# ========================

class GameManager:
    def __init__(self):
        self.players: List[Player] = []
        self.board: Board = Board()
        self.boneyard: List[Domino] = []
        self.current_pi: int = 0
        self.hand_no: int = 0
        self.target_score: int = 100
        self.next_start_pi: Optional[int] = None
        self.difficulty: str = "Medium"
        self.bot_count: int = 3

        self.selected_tile_index: Optional[int] = None
        self.game_log: List[str] = []
        self.last_message: str = ""

    def new_game(self, difficulty: str = "Medium", bot_count: int = 3):
        self.difficulty = difficulty
        self.bot_count = max(1, min(3, int(bot_count)))

        self.players = [Player(name="You", is_bot=False)]
        for i in range(self.bot_count):
            self.players.append(Player(name=f"Bot {i+1}", is_bot=True))

        for p in self.players:
            p.score = 0

        self.hand_no = 0
        self.next_start_pi = None
        self.selected_tile_index = None
        self.game_log = []
        self.last_message = ""
        self.new_hand()

    def new_hand(self):
        deck = make_double_six_set()
        random.shuffle(deck)

        # Deal 5 tiles to each player
        for p in self.players:
            p.hand = deck[:5]
            del deck[:5]

        self.boneyard = deck[:]
        self.board = Board()
        self.selected_tile_index = None
        self.last_message = ""

        start_pi, forced = start_rule(self.players, self.hand_no, self.next_start_pi)

        if forced is not None:
            gain, next_pi = apply_forced_opening(self.players, self.board, start_pi, forced)
            opener = self.players[start_pi]
            self.log(f"{opener.name} opens with {forced} (+{gain})")
            self.current_pi = next_pi
        else:
            self.current_pi = start_pi

    def current_player(self) -> Player:
        return self.players[self.current_pi]

    def human_player(self) -> Player:
        return self.players[0]

    def is_human_turn(self) -> bool:
        return self.current_pi == 0

    def log(self, msg: str):
        self.last_message = msg
        self.game_log.insert(0, msg)
        self.game_log = self.game_log[:30]

    def get_legal_moves(self, tile: Domino) -> List[Tuple[str, Domino]]:
        return self.board.legal_moves(tile)

    def can_player_play_any(self, player: Player) -> bool:
        if self.board.is_empty():
            return bool(player.hand)
        return any(self.board.legal_moves(t) for t in player.hand)

    def can_human_play(self) -> bool:
        return self.can_player_play_any(self.human_player())

    def must_draw(self) -> bool:
        if not self.is_human_turn():
            return False
        if self.board.is_empty():
            return False
        if not self.boneyard:
            return False
        return not self.can_human_play()

    def next_turn(self):
        self.current_pi = (self.current_pi + 1) % len(self.players)
        self.selected_tile_index = None

    def draw_tile_for_human(self) -> Optional[Domino]:
        if not self.boneyard:
            return None
        t = self.boneyard.pop()
        self.human_player().hand.append(t)
        self.log("You drew a tile")
        return t

    def play_tile(self, tile: Domino, code: str, oriented: Domino) -> Tuple[bool, str]:
        player = self.current_player()
        try:
            player.remove_tile(tile)
            self.board.place(code, oriented)

            gain = score_if_five(self.board.open_ends_sum())
            if gain:
                player.score += gain

            self.log(f"{player.name}: {tile} @ {code} (+{gain})")

            if not player.hand:
                return self._handle_hand_end(player)

            if player.score >= self.target_score:
                return True, f"{player.name} wins with {player.score} points!"

            self.next_turn()
            return False, ""
        except Exception as e:
            if tile not in player.hand:
                player.hand.append(tile)
            return False, f"Invalid move: {e}"

    def bot_turn(self) -> Tuple[bool, str]:
        player = self.current_player()
        move = choose_bot_move(self.board, player)

        if move is None:
            if self.boneyard:
                self.log(f"{player.name} drawing...")
                return self._bot_draw_until_play()
            else:
                if self._all_players_blocked():
                    return self._resolve_blocked_hand()
                self.log(f"{player.name} passes")
                self.next_turn()
                return False, ""

        tile, code, oriented = move
        player.remove_tile(tile)
        self.board.place(code, oriented)

        gain = score_if_five(self.board.open_ends_sum())
        if gain:
            player.score += gain

        self.log(f"{player.name}: {tile} @ {code} (+{gain})")

        if not player.hand:
            return self._handle_hand_end(player)

        if player.score >= self.target_score:
            return True, f"{player.name} wins with {player.score} points!"

        self.next_turn()
        return False, ""

    def _bot_draw_until_play(self) -> Tuple[bool, str]:
        player = self.current_player()

        while True:
            move = choose_bot_move(self.board, player)
            if move is not None:
                tile, code, oriented = move
                player.remove_tile(tile)
                self.board.place(code, oriented)

                gain = score_if_five(self.board.open_ends_sum())
                if gain:
                    player.score += gain

                self.log(f"{player.name}: drew and played {tile} @ {code} (+{gain})")

                if not player.hand:
                    return self._handle_hand_end(player)

                if player.score >= self.target_score:
                    return True, f"{player.name} wins with {player.score} points!"

                self.next_turn()
                return False, ""

            if not self.boneyard:
                if self._all_players_blocked():
                    return self._resolve_blocked_hand()
                self.log(f"{player.name} passes")
                self.next_turn()
                return False, ""

            drawn = player.draw(self.boneyard)
            if drawn is None:
                if self._all_players_blocked():
                    return self._resolve_blocked_hand()
                self.log(f"{player.name} passes")
                self.next_turn()
                return False, ""

    def _all_players_blocked(self) -> bool:
        if self.boneyard:
            return False
        for p in self.players:
            for t in p.hand:
                if self.board.legal_moves(t):
                    return False
        return True

    def _handle_hand_end(self, winner: Player) -> Tuple[bool, str]:
        bonus = leftover_pips(self.players, winner)
        if bonus:
            winner.score += bonus

        self.log(f"{winner.name} OUT! +{bonus} bonus")

        if winner.score >= self.target_score:
            return True, f"{winner.name} wins the game with {winner.score} points!"

        self.next_start_pi = self.players.index(winner)
        self.hand_no += 1
        self.new_hand()
        return False, f"{winner.name} won the hand! Starting new hand..."

    def _resolve_blocked_hand(self) -> Tuple[bool, str]:
        pip_counts = [(sum(t.pips() for t in p.hand), i, p) for i, p in enumerate(self.players)]
        pip_counts.sort(key=lambda x: (x[0], x[1]))
        winner_pips, winner_i, winner = pip_counts[0]

        bonus = sum(
            sum(t.pips() for t in p.hand)
            for i, p in enumerate(self.players)
            if i != winner_i
        )
        if bonus:
            winner.score += bonus

        self.log(f"BLOCKED! {winner.name} wins (lowest pips: {winner_pips}) +{bonus}")

        if winner.score >= self.target_score:
            return True, f"{winner.name} wins the game with {winner.score} points!"

        self.next_start_pi = winner_i
        self.hand_no += 1
        self.new_hand()
        return False, f"Hand blocked! {winner.name} wins. New hand starting..."


# ========================
# DominoView (pips + optional rotation)
# ========================

class DominoView(Widget):
    selected = BooleanProperty(False)
    index = NumericProperty(-1)  # used for hand selection (human only)

    def __init__(
        self,
        domino: Domino,
        orientation: str,
        tile_w: float,
        tile_h: float,
        angle: float = 0.0,
        tappable: bool = False,
        face_down: bool = False,
        **kwargs
    ):
        super().__init__(**kwargs)
        self.domino = domino
        self.orientation = orientation  # "h" or "v"
        self.tile_w = float(tile_w)
        self.tile_h = float(tile_h)
        self.angle = float(angle)
        self.tappable = bool(tappable)
        self.face_down = bool(face_down)

        self.size_hint = (None, None)
        self.size = (self.tile_w, self.tile_h) if orientation == "h" else (self.tile_h, self.tile_w)

        self.bind(pos=self._redraw, size=self._redraw, selected=self._redraw)
        self._redraw()

    def on_touch_down(self, touch):
        if self.tappable and self.collide_point(*touch.pos):
            if hasattr(self.parent, "on_domino_tap"):
                self.parent.on_domino_tap(int(self.index))
                return True
        return super().on_touch_down(touch)

    @staticmethod
    def _pip_positions():
        return {
            0: [],
            1: [(0.5, 0.5)],
            2: [(0.25, 0.25), (0.75, 0.75)],
            3: [(0.25, 0.25), (0.5, 0.5), (0.75, 0.75)],
            4: [(0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)],
            5: [(0.25, 0.25), (0.75, 0.25), (0.5, 0.5), (0.25, 0.75), (0.75, 0.75)],
            6: [(0.25, 0.22), (0.25, 0.5), (0.25, 0.78), (0.75, 0.22), (0.75, 0.5), (0.75, 0.78)],
        }

    def _redraw(self, *args):
        self.canvas.clear()

        with self.canvas:
            if abs(self.angle) > 0.01:
                PushMatrix()
                Translate(self.center_x, self.center_y)
                Rotate(angle=self.angle, axis=(0, 0, 1))
                Translate(-self.center_x, -self.center_y)

            # Drop shadow (gray, offset slightly down-right)
            Color(0.50, 0.50, 0.55, 0.30)
            RoundedRectangle(
                pos=(self.x + dp(2), self.y - dp(2)),
                size=self.size,
                radius=[dp(6)]
            )

            # Tile background
            if self.face_down:
                Color(0.72, 0.76, 0.84, 1)
            elif self.selected:
                Color(0.78, 0.93, 0.78, 1)
            else:
                Color(1, 1, 1, 1)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(6)])

            # Thin gray border
            Color(0.70, 0.70, 0.75, 1)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(6)), width=1.0)

            # Divider (only when face-up)
            if not self.face_down:
                Color(0.70, 0.70, 0.75, 1)
                if self.orientation == "h":
                    Line(points=[self.center_x, self.y + dp(4), self.center_x, self.top - dp(4)], width=1.0)
                else:
                    Line(points=[self.x + dp(4), self.center_y, self.right - dp(4), self.center_y], width=1.0)

        self._draw_pips()

        if abs(self.angle) > 0.01:
            with self.canvas:
                PopMatrix()

    def _draw_pips(self):
        if self.face_down:
            return

        pip_positions = self._pip_positions()

        r = max(dp(2.0), min(self.width, self.height) * 0.085)
        d = r * 2

        with self.canvas:
            if self.orientation == "h":
                half_w = self.width / 2.0

                # left half -> a
                Color(*PIP_COLORS.get(self.domino.a, (0, 0, 0, 1)))
                for px, py in pip_positions[self.domino.a]:
                    x = self.x + px * half_w
                    y = self.y + py * self.height
                    Ellipse(pos=(x - r, y - r), size=(d, d))

                # right half -> b
                Color(*PIP_COLORS.get(self.domino.b, (0, 0, 0, 1)))
                for px, py in pip_positions[self.domino.b]:
                    x = self.x + half_w + px * half_w
                    y = self.y + py * self.height
                    Ellipse(pos=(x - r, y - r), size=(d, d))

            else:
                half_h = self.height / 2.0

                # top half -> a
                Color(*PIP_COLORS.get(self.domino.a, (0, 0, 0, 1)))
                for px, py in pip_positions[self.domino.a]:
                    x = self.x + px * self.width
                    y = self.y + half_h + py * half_h
                    Ellipse(pos=(x - r, y - r), size=(d, d))

                # bottom half -> b
                Color(*PIP_COLORS.get(self.domino.b, (0, 0, 0, 1)))
                for px, py in pip_positions[self.domino.b]:
                    x = self.x + px * self.width
                    y = self.y + py * half_h
                    Ellipse(pos=(x - r, y - r), size=(d, d))


# ========================
# Placement Marker (clickable circle)
# ========================

class PlacementMarker(Button):
    def __init__(self, move_code: str, **kwargs):
        super().__init__(**kwargs)
        self.move_code = move_code
        self.text = ""
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.size_hint = (None, None)
        self.size = (dp(20), dp(20))
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def _redraw(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            # outer ring
            Color(1.0, 0.9, 0.2, 1)   # yellow
            Ellipse(pos=self.pos, size=self.size)
            # inner fill
            pad = dp(4)
            Color(0.1, 0.6, 1.0, 0.95)  # blue-ish
            Ellipse(pos=(self.x + pad / 2, self.y + pad / 2),
                    size=(self.width - pad, self.height - pad))


# ========================
# Seat widget for bots
# ========================

class SeatWidget(BoxLayout):
    def __init__(self, title: str, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.size_hint = (None, None)
        self.padding = dp(4)
        self.spacing = dp(2)

        with self.canvas.before:
            Color(*PANEL_DARK)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._upd_bg, size=self._upd_bg)

        self.robot_label = Label(text="⚙", font_size=dp(18), size_hint=(1, None),
                                  height=dp(20), color=(0.55, 0.75, 1, 1))
        self.score_label = Label(text="0", font_size=dp(14), bold=True, size_hint=(1, None),
                                  height=dp(22), color=(1, 1, 1, 1), halign="center")
        self.title_label = Label(text=title, font_size=dp(9), size_hint=(1, None),
                                  height=dp(12), color=(0.6, 0.75, 1, 1))
        self.hand_box = BoxLayout(orientation="vertical", spacing=dp(2))

        self.add_widget(self.robot_label)
        self.add_widget(self.score_label)
        self.add_widget(self.title_label)
        self.add_widget(self.hand_box)

    def _upd_bg(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size


# ========================
# Board Renderer (pips + auto-scale + stores endpoints for markers)
# ========================

class BoardRenderer:
    def __init__(self, board_area: FloatLayout):
        self.board_area = board_area
        self._last_scale = 1.0

        # move_code -> (x, y) marker position (center)
        self.move_anchors: Dict[str, Tuple[float, float]] = {}

        # Space taken by seat widgets — renderer avoids these regions
        self.left_inset   = 0.0
        self.right_inset  = 0.0
        self.top_inset    = 0.0
        self.bottom_inset = 0.0

    @staticmethod
    def _is_double(d: Domino) -> bool:
        return d.a == d.b

    def _orientation_for_arm(self, arm_dir: str, domino: Domino) -> str:
        # Non-doubles align with arm direction; doubles are perpendicular.
        if arm_dir in ("N", "S"):
            return "h" if self._is_double(domino) else "v"
        return "v" if self._is_double(domino) else "h"

    @staticmethod
    def _fits(x: float, y: float, w: float, h: float,
              area_x: float, area_y: float, area_w: float, area_h: float, margin: float) -> bool:
        return (
            x >= area_x + margin and y >= area_y + margin and
            x + w <= area_x + area_w - margin and
            y + h <= area_y + area_h - margin
        )

    @staticmethod
    def _step(x: float, y: float, direction: str, tile_w: float, spacing: float) -> Tuple[float, float]:
        dx, dy = DIR_V[direction]
        if direction in ("E", "W"):
            return x + dx * (tile_w + spacing), y
        else:
            return x, y + dy * (tile_w + spacing)

    @staticmethod
    def _perp_dirs(d: str) -> Tuple[str, str]:
        return ("E", "W") if d in ("N", "S") else ("N", "S")

    @staticmethod
    def _display_domino(t: Domino, direction: str) -> Domino:
        # E/S: .a is the connecting end and renders first — correct for DominoView
        # N/W: .a is still the connecting end but DominoView draws it on the wrong side, so flip
        return Domino(t.b, t.a) if direction in ("N", "W") else t

    @staticmethod
    def _choose_bend_dir(cur_dir: str, x: float, y: float,
                         area_x: float, area_y: float, area_w: float, area_h: float) -> str:
        a, b = BoardRenderer._perp_dirs(cur_dir)

        def room_in(dir_):
            if dir_ == "E":
                return area_x + area_w - x
            if dir_ == "W":
                return x - area_x
            if dir_ == "N":
                return area_y + area_h - y
            return y - area_y

        return a if room_in(a) >= room_in(b) else b

    def _compute_scale(self, board: Board, area_w: float, area_h: float) -> float:
        arms = getattr(board, "arm_tiles", {"N": [], "E": [], "S": [], "W": []})
        nN, nE, nS, nW = (len(arms.get(k, [])) for k in ("N", "E", "S", "W"))
        max_h = max(nE, nW)
        max_v = max(nN, nS)

        tile_w = float(BASE_TILE_W)
        spacing = float(BASE_SPACING)
        margin = float(BASE_MARGIN)

        req_w = (tile_w * 2) + (max_h * (tile_w + spacing) * 1.35) + margin * 2
        req_h = (tile_w * 2) + (max_v * (tile_w + spacing) * 1.35) + margin * 2

        avail_w = max(1.0, float(area_w))
        avail_h = max(1.0, float(area_h))

        s = min(1.0, avail_w / req_w, avail_h / req_h)
        return max(0.28, min(1.0, s))

    def render(self, board: Board):
        # NOTE: Do not clear board_area here—GameScreen overlays markers + seats.
        # Instead, GameScreen provides a child container to this renderer.
        # This renderer will be used on a dedicated board_layer FloatLayout.

        self.move_anchors.clear()

        area_w = float(self.board_area.width)
        area_h = float(self.board_area.height)
        if area_w <= 5 or area_h <= 5:
            return

        # Window-absolute origin of the board area
        area_x = float(self.board_area.x)
        area_y = float(self.board_area.y)

        # Shrink drawable area by seat insets so tiles don't render behind panels
        area_x += self.left_inset
        area_w -= self.left_inset + self.right_inset
        area_y += self.bottom_inset
        area_h -= self.top_inset + self.bottom_inset
        if area_w < 20 or area_h < 20:
            return

        scale = self._compute_scale(board, area_w, area_h)
        self._last_scale = scale

        tile_w = float(BASE_TILE_W) * scale
        tile_h = float(BASE_TILE_H) * scale
        spacing = float(BASE_SPACING) * scale
        margin = float(BASE_MARGIN) * scale

        # cx/cy are window-absolute center coords for the first tile
        cx = area_x + (area_w - tile_w) / 2.0
        cy = area_y + (area_h - tile_h) * 0.50

        # Empty board anchor for FIRST
        if board.is_empty():
            self.move_anchors["FIRST"] = (area_x + area_w / 2.0, area_y + area_h / 2.0)
            return

        # Line-only early game
        if not getattr(board, "branching", False):
            tiles = list(getattr(board, "line_tiles", []))
            if not tiles:
                return

            def _tile_draw_w(t):
                return tile_h if (t.a == t.b) else tile_w

            total_chain_w = sum(_tile_draw_w(t) for t in tiles) + spacing * (len(tiles) - 1)

            # --- Case A: all tiles fit in one centered row ---
            si    = getattr(board, "spinner_index", None)
            sv    = getattr(board, "spinner_value", None)
            ns_ok = (si is not None and sv is not None
                     and board._spinner_has_both_line_sides())

            if total_chain_w <= area_w - margin * 2:
                start_x = area_x + (area_w - total_chain_w) / 2.0
                base_y  = area_y + (area_h - tile_h) * 0.55
                x = start_x
                for i, t in enumerate(tiles):
                    is_dbl = (t.a == t.b)
                    orient = "v" if is_dbl else "h"
                    dv = DominoView(t, orientation=orient, tile_w=tile_w, tile_h=tile_h)
                    tw, th = dv.size
                    ty = base_y + (tile_h - th) / 2.0
                    dv.pos = (x, ty)
                    self.board_area.add_widget(dv)
                    # Mark N/S anchors at the spinner tile so branch moves get markers
                    if ns_ok and i == si:
                        self.move_anchors["N"] = (x + tw / 2.0, ty + th + spacing * 0.7)
                        self.move_anchors["S"] = (x + tw / 2.0, ty - spacing * 0.7)
                    x += tw + spacing
                end_x = x - spacing
                self.move_anchors["L"] = (start_x - spacing * 0.7, base_y + tile_h * 0.5)
                self.move_anchors["R"] = (end_x + spacing * 0.7,   base_y + tile_h * 0.5)
                return

            # --- Case B: chain is long — snake from upper-left, bend only when tile doesn't fit ---
            cur_dir = "E"
            cp      = area_x + margin
            cross   = area_y + area_h - margin - tile_h * 0.5
            last_bend_dir = None
            first_rect    = None
            last_rect     = None

            for i, t in enumerate(tiles):
                orient = self._orientation_for_arm(cur_dir, t)
                dv = DominoView(self._display_domino(t, cur_dir), orientation=orient, tile_w=tile_w, tile_h=tile_h)
                w, h = dv.size

                if cur_dir == "E":
                    x, y = cp, cross - h / 2
                elif cur_dir == "W":
                    x, y = cp - w, cross - h / 2
                elif cur_dir == "N":
                    x, y = cross - w / 2, cp
                else:
                    x, y = cross - w / 2, cp - h

                # Only bend when the tile genuinely doesn't fit — no lookahead
                if not self._fits(x, y, w, h, area_x, area_y, area_w, area_h, margin):
                    new_dir = self._choose_bend_dir(cur_dir, x, y, area_x, area_y, area_w, area_h)
                    if new_dir != last_bend_dir:
                        old_dir = cur_dir
                        cur_dir = new_dir
                        last_bend_dir = new_dir

                        orient = self._orientation_for_arm(cur_dir, t)
                        dv = DominoView(self._display_domino(t, cur_dir), orientation=orient, tile_w=tile_w, tile_h=tile_h)
                        w, h = dv.size

                        old_orient = self._orientation_for_arm(old_dir, t)
                        old_dv = DominoView(t, orientation=old_orient, tile_w=tile_w, tile_h=tile_h)
                        ow, oh = old_dv.size

                        if old_dir == "E":
                            ox, oy = cp, cross - oh / 2
                        elif old_dir == "W":
                            ox, oy = cp - ow, cross - oh / 2
                        elif old_dir == "N":
                            ox, oy = cross - ow / 2, cp
                        else:
                            ox, oy = cross - ow / 2, cp - oh

                        if cur_dir in ("N", "S"):
                            cp = oy + oh + spacing if cur_dir == "N" else oy - spacing
                            if old_dir == "E":
                                cross = ox - spacing + w / 2
                            else:  # W
                                cross = ox + ow + spacing + w / 2
                        else:  # E or W
                            cp = ox + ow + spacing if cur_dir == "E" else ox - spacing
                            if old_dir == "N":
                                cross = oy - spacing + h / 2
                            else:  # S
                                cross = oy + oh + spacing + h / 2

                        if cur_dir == "E":
                            x, y = cp, cross - h / 2
                        elif cur_dir == "W":
                            x, y = cp - w, cross - h / 2
                        elif cur_dir == "N":
                            x, y = cross - w / 2, cp
                        else:
                            x, y = cross - w / 2, cp - h

                x = min(max(area_x + margin, x), area_x + area_w - w - margin)
                y = min(max(area_y + margin, y), area_y + area_h - h - margin)

                dv.pos = (x, y)
                self.board_area.add_widget(dv)
                # Mark N/S anchors at the spinner tile so branch moves get markers
                if ns_ok and i == si:
                    self.move_anchors["N"] = (x + w / 2.0, y + h + spacing * 0.7)
                    self.move_anchors["S"] = (x + w / 2.0, y - spacing * 0.7)

                if first_rect is None:
                    first_rect = (x, y, w, h, cur_dir)
                last_rect = (x, y, w, h, cur_dir)

                if cur_dir == "E":
                    cp = x + w + spacing
                    cross = y + h / 2
                elif cur_dir == "W":
                    cp = x - spacing
                    cross = y + h / 2
                elif cur_dir == "N":
                    cp = y + h + spacing
                    cross = x + w / 2
                else:
                    cp = y - spacing
                    cross = x + w / 2

            if first_rect is not None:
                fx, fy, fw, fh, fdir = first_rect
                if fdir == "E":
                    self.move_anchors["L"] = (fx - spacing * 0.7, fy + fh / 2)
                elif fdir == "W":
                    self.move_anchors["L"] = (fx + fw + spacing * 0.7, fy + fh / 2)
                elif fdir == "N":
                    self.move_anchors["L"] = (fx + fw / 2, fy - spacing * 0.7)
                else:
                    self.move_anchors["L"] = (fx + fw / 2, fy + fh + spacing * 0.7)

            if last_rect is not None:
                lx, ly, lw, lh, ldir = last_rect
                if ldir == "E":
                    self.move_anchors["R"] = (lx + lw + spacing * 0.7, ly + lh / 2)
                elif ldir == "W":
                    self.move_anchors["R"] = (lx - spacing * 0.7, ly + lh / 2)
                elif ldir == "N":
                    self.move_anchors["R"] = (lx + lw / 2, ly + lh + spacing * 0.7)
                else:
                    self.move_anchors["R"] = (lx + lw / 2, ly - spacing * 0.7)
            return

        # Branching/spinner
        sv = getattr(board, "spinner_value", None)
        if sv is None:
            return

        spinner_domino = Domino(sv, sv)
        spinner_view = DominoView(spinner_domino, orientation="v", tile_w=tile_w, tile_h=tile_h)
        spinner_view.pos = (cx + (tile_w - tile_h) / 2.0, cy - (tile_w - tile_h) / 2.0)
        self.board_area.add_widget(spinner_view)

        # Anchors for N/E/S/W are just outside spinner unless that arm has tiles
        arms: Dict[str, List[Domino]] = getattr(board, "arm_tiles", {"N": [], "E": [], "S": [], "W": []})

        # Default anchors at spinner exits (if arm empty they remain there)
        self.move_anchors["N"] = (spinner_view.center_x, spinner_view.top + spacing * 0.7)
        self.move_anchors["S"] = (spinner_view.center_x, spinner_view.y - spacing * 0.7)
        self.move_anchors["E"] = (spinner_view.right + spacing * 0.7, spinner_view.center_y)
        self.move_anchors["W"] = (spinner_view.x - spacing * 0.7, spinner_view.center_y)

        # Draw arms using a connection-point approach so tiles always butt up
        # exactly `spacing` apart regardless of whether they are doubles or not.
        #
        # cp   = the coordinate of the CONNECTING FACE of the next tile:
        #          N → bottom edge of next tile (y)
        #          S → top    edge of next tile (y)
        #          E → left   edge of next tile (x)
        #          W → right  edge of next tile (x)
        # cross= the perpendicular-axis centre used to position tiles.
        for arm_dir in ("N", "E", "S", "W"):
            tiles = list(arms.get(arm_dir, []))
            if not tiles:
                continue

            cur_dir = arm_dir
            last_bend_dir = None
            last_rect = None

            # Initialise cp / cross from the spinner edges
            if arm_dir == "N":
                cp    = spinner_view.top + spacing
                cross = spinner_view.center_x
            elif arm_dir == "S":
                cp    = spinner_view.y - spacing
                cross = spinner_view.center_x
            elif arm_dir == "E":
                cp    = spinner_view.right + spacing
                cross = spinner_view.center_y
            else:  # W
                cp    = spinner_view.x - spacing
                cross = spinner_view.center_y

            for t in tiles:
                orient = self._orientation_for_arm(cur_dir, t)
                dv = DominoView(self._display_domino(t, cur_dir), orientation=orient, tile_w=tile_w, tile_h=tile_h)
                w, h = dv.size

                # Derive (x, y) = bottom-left corner from cp/cross
                if cur_dir == "N":
                    x, y = cross - w / 2.0, cp
                elif cur_dir == "S":
                    x, y = cross - w / 2.0, cp - h
                elif cur_dir == "E":
                    x, y = cp, cross - h / 2.0
                else:  # W
                    x, y = cp - w, cross - h / 2.0

                # Bend when approaching an edge (proactive, 3 tile-widths margin)
                near_edge = (
                    (cur_dir == "E" and area_x + area_w - x - w < tile_w * 3) or
                    (cur_dir == "W" and x - area_x              < tile_w * 3) or
                    (cur_dir == "N" and area_y + area_h - y - h < tile_w * 3) or
                    (cur_dir == "S" and y - area_y              < tile_w * 3)
                )
                if near_edge or not self._fits(x, y, w, h, area_x, area_y, area_w, area_h, margin):
                    new_dir = self._choose_bend_dir(cur_dir, x, y, area_x, area_y, area_w, area_h)
                    if new_dir != last_bend_dir:
                        old_dir = cur_dir
                        cur_dir = new_dir
                        last_bend_dir = new_dir

                        # Re-orient tile for new direction
                        orient = self._orientation_for_arm(cur_dir, t)
                        dv = DominoView(self._display_domino(t, cur_dir), orientation=orient, tile_w=tile_w, tile_h=tile_h)
                        w, h = dv.size

                        # Transition cp/cross: derive from where we were in old direction
                        # (using old-orientation size to find the tile corner)
                        old_orient = self._orientation_for_arm(old_dir, t)
                        old_dv = DominoView(t, orientation=old_orient,
                                            tile_w=tile_w, tile_h=tile_h)
                        ow, oh = old_dv.size

                        if old_dir == "N":
                            ox, oy = cross - ow / 2.0, cp
                        elif old_dir == "S":
                            ox, oy = cross - ow / 2.0, cp - oh
                        elif old_dir == "E":
                            ox, oy = cp, cross - oh / 2.0
                        else:
                            ox, oy = cp - ow, cross - oh / 2.0

                        if cur_dir in ("N", "S"):
                            cp = oy + oh + spacing if cur_dir == "N" else oy - spacing
                            if old_dir == "E":
                                cross = ox - spacing + w / 2.0
                            else:  # W
                                cross = ox + ow + spacing + w / 2.0
                        else:  # E or W
                            cp = ox + ow + spacing if cur_dir == "E" else ox - spacing
                            if old_dir == "N":
                                cross = oy - spacing + h / 2.0
                            else:  # S
                                cross = oy + oh + spacing + h / 2.0

                        # Recompute (x, y) in new direction
                        if cur_dir == "N":
                            x, y = cross - w / 2.0, cp
                        elif cur_dir == "S":
                            x, y = cross - w / 2.0, cp - h
                        elif cur_dir == "E":
                            x, y = cp, cross - h / 2.0
                        else:
                            x, y = cp - w, cross - h / 2.0

                # Hard clamp as absolute last resort
                x = min(max(area_x + margin, x), area_x + area_w - w - margin)
                y = min(max(area_y + margin, y), area_y + area_h - h - margin)

                dv.pos = (x, y)
                self.board_area.add_widget(dv)
                last_rect = (x, y, w, h, cur_dir)

                # Advance connection point by this tile's extent in the travel direction
                if cur_dir == "N":
                    cp = y + h + spacing
                elif cur_dir == "S":
                    cp = y - spacing
                elif cur_dir == "E":
                    cp = x + w + spacing
                else:  # W
                    cp = x - spacing

            # Update anchor to the open end of this arm
            if last_rect is not None:
                lx, ly, lw, lh, ddir = last_rect
                if ddir == "N":
                    self.move_anchors[arm_dir] = (lx + lw / 2.0, ly + lh + spacing * 0.7)
                elif ddir == "S":
                    self.move_anchors[arm_dir] = (lx + lw / 2.0, ly - spacing * 0.7)
                elif ddir == "E":
                    self.move_anchors[arm_dir] = (lx + lw + spacing * 0.7, ly + lh / 2.0)
                else:  # W
                    self.move_anchors[arm_dir] = (lx - spacing * 0.7, ly + lh / 2.0)


# ========================
# Hand Panel Widget
# ========================

class HandPanel(BoxLayout):
    """Styled panel for the player's hand: #1a2d50 background + gold glow border."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            # Dark blue background: #1a2d50
            Color(0.102, 0.176, 0.314, 1)
            self._bg = Rectangle(pos=self.pos, size=self.size)
            # Outer glow layer (wide, low opacity)
            Color(0.95, 0.78, 0.10, 0.28)
            self._glow3 = Line(
                rectangle=(self.x - dp(4), self.y - dp(4),
                            self.width + dp(8), self.height + dp(8)),
                width=dp(4)
            )
            # Mid glow layer
            Color(0.95, 0.78, 0.10, 0.55)
            self._glow2 = Line(
                rectangle=(self.x - dp(1.5), self.y - dp(1.5),
                            self.width + dp(3), self.height + dp(3)),
                width=dp(2)
            )
            # Solid gold border
            Color(0.95, 0.78, 0.10, 1.0)
            self._border = Line(
                rectangle=(self.x, self.y, self.width, self.height),
                width=dp(1.5)
            )
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._glow3.rectangle = (self.x - dp(4), self.y - dp(4),
                                  self.width + dp(8), self.height + dp(8))
        self._glow2.rectangle = (self.x - dp(1.5), self.y - dp(1.5),
                                  self.width + dp(3), self.height + dp(3))
        self._border.rectangle = (self.x, self.y, self.width, self.height)


# ========================
# Screens
# ========================

class MenuScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        with self.canvas.before:
            Color(*BG_DARK)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=lambda *_: setattr(self._bg, 'pos', self.pos),
                  size=lambda *_: setattr(self._bg, 'size', self.size))

        root = BoxLayout(orientation="vertical", padding=dp(18), spacing=dp(12))

        root.add_widget(Label(
            text="ALL FIVES\nDominoes",
            font_size=dp(32),
            size_hint_y=0.25,
            bold=True,
        ))

        root.add_widget(Label(text="Difficulty:", size_hint_y=0.08, font_size=dp(18)))

        diff_row = BoxLayout(size_hint_y=0.12, spacing=dp(10))
        for diff in ("Easy", "Medium", "Hard"):
            btn = Button(text=diff, font_size=dp(18))
            btn.bind(on_press=lambda _b, d=diff: self._set_difficulty(d))
            diff_row.add_widget(btn)
        root.add_widget(diff_row)

        root.add_widget(Label(text="Bots:", size_hint_y=0.08, font_size=dp(18)))

        bots_row = BoxLayout(size_hint_y=0.12, spacing=dp(10))
        for n in (1, 2, 3):
            btn = Button(text=f"{n} Bot" if n == 1 else f"{n} Bots", font_size=dp(18))
            btn.bind(on_press=lambda _b, nn=n: self._start_game(nn))
            bots_row.add_widget(btn)
        root.add_widget(bots_row)

        root.add_widget(Label(
            text="Tap a domino in hand, then tap a yellow marker on the board to play it.",
            size_hint_y=0.15,
            font_size=dp(14),
        ))

        quit_btn = Button(text="Quit", size_hint_y=0.12, font_size=dp(18))
        quit_btn.bind(on_press=lambda *_: App.get_running_app().stop())
        root.add_widget(quit_btn)

        self._difficulty = "Medium"
        self.add_widget(root)

    def _set_difficulty(self, difficulty: str):
        self._difficulty = difficulty

    def _start_game(self, bot_count: int):
        app = App.get_running_app()
        app.game_manager.new_game(self._difficulty, bot_count=bot_count)
        app.root.current = "game"


class GameScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._bot_event = None
        self._human_autodraw_event = None
        self._deal_event = None
        self._deal_count = 0
        self._hand_no_seen = -1

        with self.canvas.before:
            Color(*BG_DARK)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=lambda *_: setattr(self._bg, 'pos', self.pos),
                  size=lambda *_: setattr(self._bg, 'size', self.size))

        main = BoxLayout(orientation="vertical")

        # ---- TOP BAR ----
        top_bar = BoxLayout(size_hint_y=0.08, spacing=dp(6), padding=dp(5))

        self.btn_menu = Button(text="HOME", font_size=dp(12), size_hint_x=0.16,
                               background_color=(0.88, 0.42, 0.10, 1))
        self.btn_menu.bind(on_press=self.goto_menu)
        top_bar.add_widget(self.btn_menu)

        self.info_label = Label(text="", font_size=dp(11), color=(0.80, 0.90, 1, 1))
        top_bar.add_widget(self.info_label)

        self.btn_draw = Button(text="DRAW", font_size=dp(13), size_hint_x=0.20,
                               background_color=(0.15, 0.45, 0.85, 1))
        self.btn_draw.bind(on_press=self.on_draw)
        top_bar.add_widget(self.btn_draw)

        main.add_widget(top_bar)

        # ---- BOARD ZONE ----
        # A FloatLayout that contains:
        # - a board_layer for tiles
        # - a marker_layer for legal move markers
        # - seat widgets around the board
        self.board_zone = FloatLayout(size_hint_y=0.68)
        main.add_widget(self.board_zone)

        self.board_layer = FloatLayout(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.marker_layer = FloatLayout(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})

        self.board_zone.add_widget(self.board_layer)
        self.board_zone.add_widget(self.marker_layer)

        self.board_renderer = BoardRenderer(self.board_layer)

        # Seats (created once, populated in refresh)
        self.seat_left = SeatWidget("Bot 1")
        self.seat_left.size = (dp(72), dp(180))
        self.seat_left.pos_hint = {"x": 0.01, "center_y": 0.50}

        self.seat_right = SeatWidget("Bot 2")
        self.seat_right.size = (dp(72), dp(180))
        self.seat_right.pos_hint = {"right": 0.99, "center_y": 0.50}

        self.seat_top = SeatWidget("Bot 3")
        self.seat_top.size = (dp(240), dp(75))
        self.seat_top.pos_hint = {"center_x": 0.50, "top": 0.99}
        self.seat_top.orientation = "horizontal"
        self.seat_top.clear_widgets()
        # rebuild top seat as horizontal arrangement: [name] [tiles] [score]
        self.seat_top.title_label = Label(text="Bot 3", font_size=dp(10), size_hint=(None, 1),
                                          width=dp(36), color=(0.65, 0.80, 1, 1))
        self.seat_top.hand_box = BoxLayout(orientation="horizontal", spacing=dp(3))
        score_col = BoxLayout(orientation="vertical", size_hint=(None, 1), width=dp(52))
        self.seat_top.score_label = Label(text="0", font_size=dp(16), bold=True,
                                          size_hint=(1, None), height=dp(22),
                                          color=(1, 1, 1, 1), halign="right")
        pts_lbl = Label(text="PTS", font_size=dp(9), size_hint=(1, None), height=dp(12),
                        color=(0.65, 0.80, 1, 1), halign="right")
        score_col.add_widget(self.seat_top.score_label)
        score_col.add_widget(pts_lbl)
        self.seat_top.add_widget(self.seat_top.title_label)
        self.seat_top.add_widget(self.seat_top.hand_box)
        self.seat_top.add_widget(score_col)

        self.board_zone.add_widget(self.seat_left)
        self.board_zone.add_widget(self.seat_right)
        self.board_zone.add_widget(self.seat_top)

        # Shrink drawable area so tiles don't render behind seat panels
        self.board_renderer.left_inset  = dp(58)
        self.board_renderer.right_inset = dp(58)
        self.board_renderer.top_inset   = dp(62)

        # ---- HAND AREA ----
        self.status_label = Label(text="", size_hint_y=0.03, font_size=dp(11),
                                   color=(0.75, 0.85, 1, 1))
        main.add_widget(self.status_label)

        hand_panel = HandPanel(orientation="horizontal", size_hint_y=0.21,
                               padding=dp(6), spacing=dp(4))
        self.hand_layout = BoxLayout(orientation="horizontal", spacing=dp(6))
        self.hand_score_label = Label(
            text="0\nPOINTS", font_size=dp(24), size_hint_x=0.28,
            halign="center", valign="middle", color=(1, 1, 1, 1), bold=True
        )
        hand_panel.add_widget(self.hand_layout)
        hand_panel.add_widget(self.hand_score_label)
        main.add_widget(hand_panel)

        self.add_widget(main)

        Clock.schedule_interval(self.refresh_ui, 0.20)

    def on_enter(self):
        self._hand_no_seen = -1  # force deal animation on enter
        self.refresh_ui()
        Clock.schedule_once(lambda *_: self._schedule_turn_flow(), 0.1)

    def on_leave(self):
        self._cancel_bot()
        self._cancel_autodraw()

    def _cancel_bot(self):
        if self._bot_event is not None:
            self._bot_event.cancel()
            self._bot_event = None

    def _cancel_autodraw(self):
        if self._human_autodraw_event is not None:
            self._human_autodraw_event.cancel()
            self._human_autodraw_event = None

    def _cancel_deal(self):
        if self._deal_event is not None:
            self._deal_event.cancel()
            self._deal_event = None

    def _start_deal(self):
        self._cancel_deal()
        self._deal_count = 0
        self._refresh_human_hand()
        self._deal_event = Clock.schedule_interval(self._deal_step, 0.18)

    def _deal_step(self, _dt):
        app = App.get_running_app()
        total = len(app.game_manager.human_player().hand)
        self._deal_count += 1
        self._refresh_human_hand()
        if self._deal_count >= total:
            self._cancel_deal()
            return False
        return True

    def _schedule_turn_flow(self):
        app = App.get_running_app()
        gm = app.game_manager

        self._cancel_bot()
        self._cancel_autodraw()

        if gm.is_human_turn():
            if gm.must_draw():
                self.status_label.text = "No legal moves - drawing..."
                self._human_autodraw_event = Clock.schedule_interval(self._human_autodraw_step, 0.25)
        else:
            self._bot_event = Clock.schedule_interval(self._bot_step, 0.35)

        self.refresh_ui()

    def _human_autodraw_step(self, _dt):
        app = App.get_running_app()
        gm = app.game_manager

        if not gm.is_human_turn():
            self._cancel_autodraw()
            return False

        if not gm.must_draw():
            self._cancel_autodraw()
            self.refresh_ui()
            return False

        t = gm.draw_tile_for_human()
        if t is None:
            if not gm.can_human_play():
                gm.log("You pass")
                gm.next_turn()
                self._cancel_autodraw()
                self._schedule_turn_flow()
                return False
            self._cancel_autodraw()
            return False

        if gm.can_human_play():
            self._cancel_autodraw()
            self.refresh_ui()
            return False

        self.refresh_ui()
        return True

    def _bot_step(self, _dt):
        app = App.get_running_app()
        gm = app.game_manager

        if gm.is_human_turn():
            self._cancel_bot()
            self._schedule_turn_flow()
            return False

        game_over, msg = gm.bot_turn()
        self.refresh_ui()

        if game_over:
            self._cancel_bot()
            self.show_game_over_popup(msg or "Game over.")
            return False

        if msg:
            self._cancel_bot()
            self.show_popup("Hand Over", msg)
            Clock.schedule_once(lambda *_: self._schedule_turn_flow(), 0.1)
            return False

        if gm.is_human_turn():
            self._cancel_bot()
            self._schedule_turn_flow()
            return False

        return True

    # ------------------------
    # Markers: show legal move spots for the selected tile
    # ------------------------
    def _clear_markers(self):
        self.marker_layer.clear_widgets()

    def _show_legal_markers(self):
        app = App.get_running_app()
        gm = app.game_manager

        self._clear_markers()

        if not gm.is_human_turn():
            return
        if gm.must_draw():
            return
        if gm.selected_tile_index is None:
            return

        hand = gm.human_player().hand
        if not (0 <= gm.selected_tile_index < len(hand)):
            gm.selected_tile_index = None
            return

        tile = hand[gm.selected_tile_index]
        legal_moves = gm.get_legal_moves(tile)
        if not legal_moves:
            return

        # Use BoardRenderer anchors (computed during render)
        anchors = dict(self.board_renderer.move_anchors)

        # If board empty, anchor FIRST at window-absolute center of marker_layer
        if gm.board.is_empty():
            anchors["FIRST"] = (
                self.marker_layer.x + self.marker_layer.width * 0.5,
                self.marker_layer.y + self.marker_layer.height * 0.5
            )

        # For each legal move, add a marker at that move_code anchor
        # (If engine returns codes not in anchors, skip them.)
        for code, oriented in legal_moves:
            if code not in anchors:
                continue

            mx, my = anchors[code]
            m = PlacementMarker(code)
            m.pos = (mx - m.width / 2.0, my - m.height / 2.0)

            # Capture code + oriented for this marker
            def _on_press(_btn, c=code, o=oriented, raw_tile=tile):
                self._play_selected(raw_tile, c, o)

            m.bind(on_press=_on_press)
            self.marker_layer.add_widget(m)

    def _play_selected(self, tile: Domino, code: str, oriented: Domino):
        app = App.get_running_app()
        gm = app.game_manager

        if not gm.is_human_turn() or gm.must_draw():
            return

        game_over, msg = gm.play_tile(tile, code, oriented)
        self.refresh_ui()

        if game_over:
            self.show_game_over_popup(msg or "Game over.")
            return

        if msg:
            self.show_popup("Hand Over", msg)
            Clock.schedule_once(lambda *_: self._schedule_turn_flow(), 0.1)
            return

        self._schedule_turn_flow()

    # ------------------------
    # UI refresh
    # ------------------------
    def refresh_ui(self, *_):
        app = App.get_running_app()
        gm = app.game_manager
        if not gm.players:
            return

        # Trigger deal animation when a new hand starts
        if gm.hand_no != self._hand_no_seen:
            self._hand_no_seen = gm.hand_no
            Clock.schedule_once(lambda *_: self._start_deal(), 0.1)

        # Info bar text
        player = gm.current_player()
        ends = gm.board.open_ends_list()
        ends_sum = sum(ends) if ends else 0

        parts = [f"You:{gm.players[0].score}"]
        for i in range(1, len(gm.players)):
            parts.append(f"B{i}:{gm.players[i].score}")

        self.info_label.text = (
            f"Turn: {player.name} | {' '.join(parts)}\n"
            f"Ends: {ends} = {ends_sum} | Boneyard: {len(gm.boneyard)}"
        )
        self.hand_score_label.text = f"{gm.players[0].score}\nPOINTS"

        # Status
        if gm.is_human_turn():
            if gm.must_draw():
                self.status_label.text = "No legal moves - drawing..." if gm.boneyard else "No moves and boneyard empty."
            else:
                self.status_label.text = "Select a domino, then tap a marker on the board."
        else:
            self.status_label.text = f"{player.name}'s turn..."

        # Draw button enable/disable
        self.btn_draw.disabled = (not gm.is_human_turn())

        # Board render
        self.board_layer.clear_widgets()
        self.board_renderer.render(gm.board)

        # Seats render (bots)
        self._refresh_seats()

        # Hand render (human)
        self._refresh_human_hand()

        # Markers
        self._show_legal_markers()

    def _refresh_human_hand(self):
        app = App.get_running_app()
        gm = app.game_manager

        self.hand_layout.clear_widgets()
        if not gm.is_human_turn():
            return

        def on_domino_tap(idx: int):
            self.select_tile(idx)

        self.hand_layout.on_domino_tap = on_domino_tap

        scale = max(0.80, getattr(self.board_renderer, "_last_scale", 1.0))
        tile_w = float(BASE_TILE_W) * scale
        tile_h = float(BASE_TILE_H) * scale

        hand = gm.human_player().hand
        dealing = self._deal_event is not None
        visible = self._deal_count if dealing else len(hand)

        for i, t in enumerate(hand):
            if i >= visible:
                break
            dv = DominoView(
                t, orientation="v",
                tile_w=tile_w, tile_h=tile_h,
                angle=0.0,
                tappable=True
            )
            dv.index = i
            dv.selected = (gm.selected_tile_index == i)
            self.hand_layout.add_widget(dv)

    def _refresh_seats(self):
        app = App.get_running_app()
        gm = app.game_manager

        self.seat_left.opacity = 0
        self.seat_right.opacity = 0
        self.seat_top.opacity = 0

        def fill_seat(seat: SeatWidget, bot_player: Player, orientation: str):
            seat.opacity = 1
            seat.robot_label.text = "⚙"
            seat.score_label.text = str(bot_player.score)
            seat.title_label.text = bot_player.name

            seat.hand_box.clear_widgets()
            seat.hand_box.spacing = dp(2)

            if orientation == "vertical":
                seat.hand_box.orientation = "vertical"
                for t in bot_player.hand:
                    dv = DominoView(t, orientation="h",
                                    tile_w=dp(46), tile_h=dp(10),
                                    tappable=False, face_down=True)
                    seat.hand_box.add_widget(dv)
            else:
                seat.hand_box.orientation = "horizontal"
                for t in bot_player.hand:
                    dv = DominoView(t, orientation="v",
                                    tile_w=dp(12), tile_h=dp(22),
                                    tappable=False, face_down=True)
                    seat.hand_box.add_widget(dv)

        bots = gm.players[1:]
        if len(bots) >= 1:
            fill_seat(self.seat_left, bots[0], orientation="vertical")
        if len(bots) >= 2:
            fill_seat(self.seat_right, bots[1], orientation="vertical")
        if len(bots) >= 3:
            fill_seat(self.seat_top, bots[2], orientation="horizontal")

    # ------------------------
    # Interactions
    # ------------------------
    def select_tile(self, idx: int):
        app = App.get_running_app()
        gm = app.game_manager
        if not gm.is_human_turn() or gm.must_draw():
            return
        gm.selected_tile_index = idx
        self.refresh_ui()

    def on_draw(self, *_):
        app = App.get_running_app()
        gm = app.game_manager

        if not gm.is_human_turn():
            return

        # Only allow draw if no legal moves exist OR board is empty and user wants
        # (If you want “always allow draw”, remove the check.)
        if gm.can_human_play() and not gm.must_draw():
            self.show_popup("Cannot Draw", "Legal moves are available. Play a tile instead.")
            return

        t = gm.draw_tile_for_human()
        if t is None:
            self.show_popup("Cannot Draw", "Boneyard is empty.")
            if not gm.can_human_play():
                gm.log("You pass")
                gm.next_turn()
                self._schedule_turn_flow()
            self.refresh_ui()
            return

        self._schedule_turn_flow()
        self.refresh_ui()

    def show_popup(self, title: str, message: str):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        content.add_widget(Label(text=message, font_size=dp(16), color=(1, 1, 1, 1)))
        ok_btn = Button(text="OK", size_hint_y=0.35, font_size=dp(16))
        content.add_widget(ok_btn)

        pop = Popup(title=title, content=content, size_hint=(0.85, 0.45),
                    background_color=(0.09, 0.15, 0.27, 1), separator_height=0)
        ok_btn.bind(on_press=pop.dismiss)
        pop.open()

    def show_game_over_popup(self, message: str):
        app = App.get_running_app()
        gm = app.game_manager

        human_won = message.startswith("You")
        header = "You Won!" if human_won else "Game Over"

        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))

        content.add_widget(Label(
            text=header, font_size=dp(26), bold=True,
            color=(1, 1, 1, 1), size_hint_y=None, height=dp(50)
        ))

        def _bind_row_bg(w, *_):
            w._bg.pos = w.pos
            w._bg.size = w.size

        for p in gm.players:
            row = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(52), padding=(dp(10), dp(4)))
            with row.canvas.before:
                Color(*PANEL_DARK)
                row._bg = Rectangle(pos=row.pos, size=row.size)
            row.bind(pos=_bind_row_bg, size=_bind_row_bg)

            if p.is_bot:
                left = Label(text="[BOT]", font_size=dp(11), size_hint_x=0.22,
                             color=(0.6, 0.8, 1, 1))
            else:
                left = Label(text="You", font_size=dp(15), bold=True,
                             size_hint_x=0.22, color=(1, 1, 1, 1))

            score_lbl = Label(text=str(p.score), font_size=dp(18), bold=True,
                              color=(1, 1, 1, 1), size_hint_x=0.25, halign="right")
            row.add_widget(left)
            row.add_widget(Widget())
            row.add_widget(score_lbl)
            content.add_widget(row)

        home_btn = Button(text="HOME", font_size=dp(16), size_hint_y=None,
                          height=dp(52), background_color=(0.82, 0.22, 0.12, 1))
        play_btn = Button(text="Play Again", font_size=dp(18), size_hint_y=None,
                          height=dp(52), background_color=(0.12, 0.62, 0.22, 1))
        content.add_widget(home_btn)
        content.add_widget(play_btn)

        pop = Popup(title="", separator_height=0, content=content,
                    size_hint=(0.82, 0.80),
                    background_color=(0.09, 0.15, 0.27, 1))

        home_btn.bind(on_press=lambda *_: [pop.dismiss(), self.goto_menu()])
        play_btn.bind(on_press=lambda *_: [pop.dismiss(), self._play_again()])
        pop.open()

    def _play_again(self):
        app = App.get_running_app()
        gm = app.game_manager
        gm.new_game(gm.difficulty, gm.bot_count)
        self.refresh_ui()
        Clock.schedule_once(lambda *_: self._schedule_turn_flow(), 0.1)

    def goto_menu(self, *_):
        self._cancel_bot()
        self._cancel_autodraw()
        App.get_running_app().root.current = "menu"


# ========================
# Main App
# ========================

class AllFivesApp(App):
    def build(self):
        from kivy.core.window import Window
        Window.size = (400, 720)  # portrait phone aspect ratio for desktop testing
        self.game_manager = GameManager()
        sm = ScreenManager(transition=SlideTransition())
        sm.add_widget(MenuScreen(name="menu"))
        sm.add_widget(GameScreen(name="game"))
        return sm


if __name__ == "__main__":
    AllFivesApp().run()
