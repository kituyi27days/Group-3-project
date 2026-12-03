"""Play Battleship in a Tkinter desktop window."""
import argparse
import math
import socket
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from pathlib import Path

from board import BOARD_SIZE, EMPTY, HIT, MISS, SHIP, create_board, save_board_state
from client import HOST, PORT, receive_json, send_json
from Computer import ComputerOpponent
from game import GameController, computer, load_game_state, player, save_game_state
from game_statistics import calculate_accuracy, merge_sort
from PlayerAttack import PlayerAttack
from placement import PlacementBoard, place_fleet_backtracking
from ship import HORIZONTAL, VERTICAL, create_fleet, load_ships, save_ships


ROOT = Path(__file__).resolve().parent
SAVE = ROOT / "desktop-save.json"
LEGACY_SAVE = ROOT / "browser-save.json"
TERMINAL_SAVE = ROOT / "savegame.json"
COLORS = {HIT: "hit", MISS: "miss"}
DEFAULT_NAMES = ("Player 1", "Player 2")
ONLINE_MODES = ("Online", "Online Computer")


def player_names(first, second):
    names = tuple(" ".join(name.split()) for name in (first, second))
    if any(not 1 <= len(name) <= 18 for name in names):
        raise ValueError("Enter a name of 1–18 characters for each player.")
    if names[0].casefold() == names[1].casefold():
        raise ValueError("Choose two different names.")
    return names


def square_name(row, col):
    return f"{chr(65 + col)}{row + 1}"


def new_match_save():
    for path in (SAVE, LEGACY_SAVE, TERMINAL_SAVE):
        try:
            data = load_game_state(path)
        except (OSError, UnicodeError):
            continue
        if not isinstance(data, dict):
            continue
        state = data.get("game_state") or {}
        if not isinstance(state, dict) or state.get("game_mode") != "Computer":
            continue
        if state.get("game_over") or state.get("turn") not in (player, computer):
            continue
        try:
            boards = [data["board"][side]["grid"] for side in ("player", "computer")]
            fleets = load_ships(path)
            expected_fleet = [(ship.ship_name, ship.size) for ship in create_fleet()]
            for grid, fleet in zip(boards, fleets):
                if len(grid) != BOARD_SIZE or any(
                    len(row) != BOARD_SIZE or any(cell not in (EMPTY, SHIP, HIT, MISS) for cell in row)
                    for row in grid
                ):
                    raise ValueError("Invalid saved grid.")
                if [(ship.ship_name, ship.size) for ship in fleet] != expected_fleet or any(
                    len(ship.coordinates) != ship.size
                    or any(not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE) for row, col in ship.coordinates)
                    for ship in fleet
                ):
                    raise ValueError("Invalid saved fleet.")
            return state, boards, fleets
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            continue
    return None


class Match:
    def __init__(self, mode="Computer", server_host=HOST, names=DEFAULT_NAMES):
        self.mode = mode
        self.server_host = server_host
        self.names = player_names(*names)
        self.lock = threading.RLock()
        self.controller = GameController()
        self.boards = [create_board(), create_board()]
        self.fleets = [create_fleet(), create_fleet()]
        self.placements = [PlacementBoard(BOARD_SIZE), PlacementBoard(BOARD_SIZE)]
        self.attackers = [PlayerAttack(), PlayerAttack()]
        self.cpu = ComputerOpponent()
        self.phase = "setup"
        self.side = 0
        self.orientation = HORIZONTAL
        self.hint = None
        self.log = []
        self.shot_count = 0
        self.message = ""
        self.winner = None
        self.online_name = None
        self.online_turn = False
        self.pending = False
        self.connection = None
        self.closed = False

    @property
    def position(self):
        return sum(bool(ship.coordinates) for ship in self.fleets[self.side])

    def close(self):
        with self.lock:
            self.closed = True
            if self.connection is not None:
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.connection.close()
                self.connection = None

    def name(self, side):
        if self.mode == "Local":
            return self.names[side]
        return ("You", "Opponent" if self.mode == "Online" else "Computer")[side]

    def snapshot(self):
        # During a handoff, both fleets stay hidden.
        handoff = self.phase == "handoff"
        own = create_board() if handoff else [row[:] for row in self.boards[self.side]]
        enemy = create_board() if handoff else [
            [EMPTY if cell == SHIP else cell for cell in row]
            for row in self.boards[1 - self.side]
        ]
        fleet = [] if handoff else [
            {
                "name": ship.ship_name,
                "size": ship.size,
                "placed": bool(ship.coordinates),
                "sunk": bool(ship.coordinates) and all(own[row][col] == HIT for row, col in ship.coordinates),
                "cells": tuple(ship.coordinates),
            }
            for ship in self.fleets[self.side]
        ]
        ready = self.phase == "setup" and self.position == len(self.fleets[self.side])
        return {
            "mode": self.mode, "phase": self.phase, "own": own, "enemy": enemy,
            "fleet": fleet, "position": self.position, "ready": ready,
            "orientation": self.orientation, "side": self.side, "winner": self.winner,
            "message": self.message, "log": self.log[:10],
            "can_fire": self.phase == "battle" and (
                self.mode not in ONLINE_MODES or self.online_turn and not self.pending
            ),
            "hint": self.hint,
            "pending": self.pending,
            "can_resume": self.phase == "setup" and self.mode == "Computer" and new_match_save() is not None,
            "online_name": self.online_name,
            "names": tuple(self.name(side) for side in range(2)),
            "stats": [] if handoff else [
                (sum(row.count(HIT) for row in grid), sum(row.count(MISS) for row in grid))
                for grid in reversed(self.boards)
            ],
        }

    def act(self, action, data):
        self.message = ""
        if action == "resume" and self.mode == "Computer" and self.phase == "setup":
            self.resume()
        elif action == "save" and self.mode == "Computer" and self.phase in ("battle", "counter"):
            self.save()
        elif action == "handoff" and self.phase == "handoff":
            fleets_ready = all(ship.coordinates for fleet in self.fleets for ship in fleet)
            self.phase = "battle" if fleets_ready else "setup"
        elif action == "pass" and self.phase == "report":
            self.side = 1 - self.side
            self.phase = "handoff"
        elif action == "counter" and self.phase == "counter":
            self.computer_turn()
        elif self.phase == "setup":
            self.setup_action(action, data)
        elif action == "fire" and self.phase == "battle":
            self.fire(*self.coordinates(data))
        elif action == "hint" and self.phase == "battle":
            if self.mode not in ONLINE_MODES or self.online_turn and not self.pending:
                self.hint = self.attackers[self.side].get_attack_hint(self.boards[1 - self.side])
                if self.hint:
                    self.message = f"Suggested target · {square_name(*self.hint)}"

    @staticmethod
    def coordinates(data):
        row, col = data.get("row"), data.get("col")
        if type(row) is not int or type(col) is not int or not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            raise ValueError("Choose a square on the board.")
        return row, col

    def setup_action(self, action, data):
        grid, fleet = self.boards[self.side], self.fleets[self.side]
        placement = self.placements[self.side]
        if action == "rotate":
            self.orientation = VERTICAL if self.orientation == HORIZONTAL else HORIZONTAL
        elif action == "undo":
            placement.undo(grid, fleet)
        elif action == "random":
            self.randomize_fleet(self.side)
        elif action == "place" and self.position < len(fleet):
            row, col = self.coordinates(data)
            ship = fleet[self.position]
            placed, reason = placement.place(ship, grid, row, col, self.orientation)
            if not placed:
                raise ValueError(reason)
        elif action == "start" and self.position == len(fleet):
            if self.mode in ONLINE_MODES:
                self.phase = "waiting"
                threading.Thread(target=self.online_connection, daemon=True).start()
            elif self.mode == "Local":
                self.side = 1 - self.side
                self.orientation = HORIZONTAL
                self.phase = "handoff"
            else:
                self.randomize_fleet(1)
                self.phase = "battle"

    def randomize_fleet(self, side):
        grid, fleet = create_board(), create_fleet()
        placement = PlacementBoard(BOARD_SIZE)
        if not place_fleet_backtracking(placement, grid, fleet):
            raise ValueError("Could not deploy the fleet. Try again.")
        self.boards[side], self.fleets[side], self.placements[side] = grid, fleet, placement

    def record(self, attacker, row, col, result, target_side):
        target = self.boards[target_side]
        sunk = next((
            ship.ship_name for ship in self.fleets[target_side]
            if result == "hit" and (row, col) in ship.coordinates
            and all(target[y][x] == HIT for y, x in ship.coordinates)
        ), None)
        self.shot_count += 1
        self.log.insert(0, {
            "number": self.shot_count, "attacker": attacker, "row": row, "col": col,
            "result": result, "target": target_side, "sunk": sunk,
        })
        del self.log[10:]

    def finish_or_switch(self):
        winner = self.controller.check_winner(*self.boards)
        if winner is None:
            self.controller.switch_turn()
        else:
            self.controller.game_over = True
            self.controller.winner = winner
            self.winner = self.name(int(winner == computer))
            self.phase = "finished"

    def fire(self, row, col):
        target = self.boards[1 - self.side]
        if target[row][col] in COLORS:
            return
        self.hint = None
        if self.mode in ONLINE_MODES:
            if self.online_turn and not self.pending and self.connection is not None:
                send_json(self.connection, {"action": "attack", "row": row, "col": col})
                self.pending = True
            return
        attacker = self.attackers[self.side]
        result = attacker.attack_at(target, row, col)
        attacker.attack_stack.push(row, col, result.rstrip("!"))
        self.record(self.name(self.side), row, col, COLORS[target[row][col]], 1 - self.side)
        self.finish_or_switch()
        if self.phase != "finished":
            self.phase = "counter" if self.mode == "Computer" else "report"

    def computer_turn(self):
        row, col = self.cpu.computer_attack(self.boards[0])
        self.record("Computer", row, col, COLORS[self.boards[0][row][col]], 0)
        self.phase = "battle"
        self.finish_or_switch()

    def save(self):
        # Write all components before replacing the previous save.
        with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as file:
            temporary = Path(file.name)
        try:
            save_board_state(*self.boards, filename=temporary)
            save_ships(*self.fleets, filename=temporary)
            self.attackers[0].save_state(temporary)
            self.cpu.save_data(temporary)
            save_game_state(self.controller, self.mode, temporary)
            temporary.replace(SAVE)
        finally:
            temporary.unlink(missing_ok=True)
        self.message = "Match saved."

    def resume(self):
        saved = new_match_save()
        if saved is None:
            raise ValueError("There is no saved match to resume.")
        state, self.boards, self.fleets = saved
        self.controller.restore_turn(state["turn"])
        # The boards are the source of truth for attacks, including older saves.
        for attacker, target in ((self.attackers[0], self.boards[1]), (self.cpu, self.boards[0])):
            attacks = [
                (row, col) for row, cells in enumerate(target)
                for col, cell in enumerate(cells) if cell in COLORS
            ]
            for row, col in attacks:
                attacker.record_attack(row, col)
            for row, col in attacks:
                if isinstance(attacker, PlayerAttack):
                    attacker.attack_stack.push(row, col, COLORS[target[row][col]].title())
                elif target[row][col] == HIT:
                    attacker.add_neighbouring_targets(row, col, target)
            attacker.hits = sum(target[row][col] == HIT for row, col in attacks)
            attacker.misses = len(attacks) - attacker.hits
        self.phase = "battle"
        if self.controller.turn == computer:
            self.computer_turn()

    def online_connection(self):
        try:
            with socket.create_connection((self.server_host, PORT), timeout=5) as connection:
                connection.settimeout(None)
                with self.lock:
                    if self.closed:
                        return
                    self.connection = connection
                send_json(connection, {
                    "action": "join",
                    "mode": "computer" if self.mode == "Online Computer" else "player",
                })
                with connection.makefile("r", encoding="utf-8") as reader:
                    self.send_online_fleet(connection, reader)
                    while True:
                        data = receive_json(reader)
                        with self.lock:
                            if self.closed:
                                return
                            self.online_event(data)
                            if self.phase == "finished":
                                return
        except (OSError, ValueError, KeyError, TypeError) as error:
            with self.lock:
                if not self.closed:
                    self.phase = "offline"
                    self.pending = False
                    self.message = (
                        f"Could not connect to {self.server_host}:{PORT}. Check that the server is running."
                        if isinstance(error, ConnectionRefusedError) else str(error)
                    )
        finally:
            with self.lock:
                self.connection = None

    def send_online_fleet(self, connection, reader):
        identity = receive_json(reader)["player"]
        if identity not in DEFAULT_NAMES:
            raise ValueError("The server sent an invalid player identity.")
        with self.lock:
            self.online_name = identity
        for ship in self.fleets[0]:
            row, col = ship.coordinates[0]
            send_json(connection, {
                "action": "place_ship", "ship": ship.ship_name,
                "row": row, "col": col, "orientation": ship.orientation,
            })
            response = receive_json(reader)
            if response.get("status") != "ok":
                raise ValueError(response.get("reason", "The server rejected a ship."))
        send_json(connection, {"action": "placement_done"})
        response = receive_json(reader)
        if response.get("status") != "ready":
            raise ValueError(response.get("reason", "The server rejected the fleet."))

    def online_event(self, data):
        event = data.get("type")
        if event == "turn":
            self.phase = "battle"
            self.online_turn = data["your_turn"]
            self.pending = False
        elif event == "attack_result":
            if data["status"] == "error":
                self.message = data["message"]
                self.pending = False
                return
            row, col = data["row"], data["col"]
            mine = data["attacker"] == self.online_name
            target_side = int(mine)
            hit = data["result"] == "Hit!"
            self.attackers[0].handle_attack_result(data, self.online_name, *self.boards)
            self.record(self.name(int(not mine)), row, col, "hit" if hit else "miss", target_side)
            self.online_turn = False
            self.pending = False
            self.message = ""
        elif event == "game_over":
            self.winner = self.name(int(data["winner"] != self.online_name))
            self.phase = "finished"


NAVY = "#09151f"
NAVY_LIGHT = "#102734"
PAPER = "#0d1c27"
CARD = "#132633"
EDGE = "#294653"
INK = "#e8f4f7"
MUTED = "#a1b9c2"
TEAL = "#75dfcb"
MINT = "#a0f4dc"
RUST = "#ff9c78"
PANEL = "#1a3341"
ACTIVE_PANEL = "#1b4548"
AMBER = "#ffc779"
FONT = "Helvetica"
MONO = "Courier"
MODE_LABELS = {
    "Computer": "Vs computer",
    "Local": "Local two-player",
    "Online": "Online multiplayer",
    "Online Computer": "Online vs computer",
}
TILE_STYLE = {
    EMPTY: ("#153642", "#254954"),
    SHIP: ("#19434a", "#2e605e"),
    HIT: ("#713e33", "#bf6548"),
    MISS: ("#204652", "#345e6e"),
}


def label(parent, text="", *, size=11, color=INK, bg=CARD, bold=False, mono=False, **options):
    return tk.Label(
        parent, text=text, bg=bg, fg=color,
        font=(MONO if mono else FONT, size, "bold" if bold else "normal"),
        **options,
    )


def placement_preview(grid, row, col, length, orientation):
    offsets = (
        (row + step, col) if orientation == VERTICAL else (row, col + step)
        for step in range(length)
    )
    cells = {(y, x) for y, x in offsets if y < BOARD_SIZE and x < BOARD_SIZE}
    valid = len(cells) == length and all(grid[y][x] == EMPTY for y, x in cells)
    return cells, valid


class BoardCanvas(tk.Canvas):
    """Draw a labelled grid and translate pointer or keyboard input to a square."""

    def __init__(self, parent, on_square, *, target=False):
        super().__init__(
            parent, bg=CARD, borderwidth=0, highlightthickness=0,
            width=300, height=300, takefocus=False,
        )
        self.target = target
        self.on_square = on_square
        self.board = create_board()
        self.fleet = ()
        self.action = None
        self.ship_length = 0
        self.orientation = HORIZONTAL
        self.last_shot = None
        self.hint = None
        self.hover = None
        self.selection = (0, 0)
        self.keyboard = False
        self.tile = 1
        self.left = self.top = 0
        self.effect = None
        self.effect_id = None

        self.bind("<Configure>", lambda _event: self.draw())
        self.bind("<Motion>", self.point)
        self.bind("<Leave>", self.leave)
        self.bind("<Button-1>", self.click)
        self.bind("<FocusIn>", lambda _event: self.draw())
        self.bind("<FocusOut>", lambda _event: self.draw())
        self.bind("<Return>", self.activate)
        self.bind("<space>", self.activate)
        for key, dy, dx in (("Up", -1, 0), ("Down", 1, 0), ("Left", 0, -1), ("Right", 0, 1)):
            self.bind(f"<{key}>", lambda _event, y=dy, x=dx: self.move(y, x))

    def show(self, board, action, *, last=None, hint=None, fleet=(), length=0, orientation=HORIZONTAL):
        changed_action = self.action != action
        self.board = board
        self.fleet = fleet
        self.action = action
        self.last_shot = last
        self.hint = hint
        self.ship_length = length
        self.orientation = orientation
        if changed_action:
            self.hover = None
        self.configure(takefocus=bool(action), cursor="crosshair" if action else "arrow")
        self.draw()

    def location(self, x, y):
        col = (x - self.left) // self.tile
        row = (y - self.top) // self.tile
        if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE:
            return row, col
        return None

    def point(self, event):
        hover = self.location(event.x, event.y)
        if hover != self.hover or self.keyboard:
            self.hover = hover
            self.keyboard = False
            self.draw()

    def leave(self, _event):
        if self.hover is not None:
            self.hover = None
            self.draw()

    def click(self, event):
        square = self.location(event.x, event.y)
        if self.action and square is not None:
            self.selection = square
            self.keyboard = False
            self.focus_set()
            self.activate()

    def move(self, dy, dx):
        if self.action:
            row, col = self.selection
            self.selection = (
                max(0, min(BOARD_SIZE - 1, row + dy)),
                max(0, min(BOARD_SIZE - 1, col + dx)),
            )
            self.keyboard = True
            self.draw()
        return "break"

    def activate(self, _event=None):
        row, col = self.selection
        if self.action == "place" or (self.action == "fire" and self.board[row][col] == EMPTY):
            self.on_square(self.action, row=row, col=col)
        return "break"

    def draw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        self.tile = tile = (min(width, height) - 2) // (BOARD_SIZE + 1)
        if tile < 1:
            self.tile = 1
            return
        self.left = left = (width - (BOARD_SIZE + 1) * tile) // 2 + tile
        self.top = top = (height - (BOARD_SIZE + 1) * tile) // 2 + tile
        focused = self.focus_get() == self
        active = self.selection if focused and (self.keyboard or self.hover is None) else self.hover
        preview, valid = set(), False
        if self.action == "place" and active is not None:
            preview, valid = placement_preview(self.board, *active, self.ship_length, self.orientation)

        for index in range(BOARD_SIZE):
            self.create_text(left + (index + .5) * tile, top - tile / 2,
                             text=chr(65 + index), fill=MUTED, font=(MONO, 10, "bold"))
            self.create_text(left - tile / 2, top + (index + .5) * tile,
                             text=str(index + 1), fill=MUTED, font=(MONO, 10, "bold"))

        gap = max(2, tile // 10)
        for row, values in enumerate(self.board):
            for col, value in enumerate(values):
                x, y = left + col * tile, top + row * tile
                fill, edge = TILE_STYLE[value]
                if self.target and value == EMPTY and not self.action:
                    fill, edge = "#203642", "#304852"
                if (row, col) in preview:
                    fill, edge = ("#235b54", "#65b7a5") if valid else ("#693e37", "#c67b62")
                if self.action == "fire" and (row, col) == active and value == EMPTY:
                    fill, edge = "#6f4838", "#db9472"

                outline = 1
                if self.last_shot == (row, col):
                    edge, outline = "#bd872f", 2
                if self.hint == (row, col):
                    fill, edge, outline = "#594b30", AMBER, 2
                if self.action and focused and self.keyboard and self.selection == (row, col):
                    edge, outline = MINT, 2
                self.create_rectangle(x, y, x + tile - gap, y + tile - gap,
                                      fill=fill, outline=edge, width=outline)

                if value == EMPTY:
                    cx, cy = self.center(row, col)
                    if self.action == "fire" and (row, col) == active:
                        radius = tile * .25
                        self.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, outline=AMBER)
                        self.create_line(cx - radius - 3, cy, cx + radius + 3, cy, fill=AMBER)
                        self.create_line(cx, cy - radius - 3, cx, cy + radius + 3, fill=AMBER)
                    else:
                        self.create_oval(cx - 1, cy - 1, cx + 1, cy + 1, fill="#526f79", outline="")

        for ship in self.fleet:
            if ship["cells"]:
                self.draw_ship(ship["cells"], ship["name"], sunk=ship["sunk"])
        if preview and valid:
            self.draw_ship(sorted(preview), "Preview", ghost=True)
        for row, values in enumerate(self.board):
            for col, value in enumerate(values):
                if value not in COLORS:
                    continue
                x, y = self.center(row, col)
                radius = max(4, tile * .25) if value == HIT else max(3, tile * .11)
                fill, edge = ("#a54028", "#ffb272") if value == HIT else ("#87bfce", "#bce0e8")
                self.create_oval(x - radius, y - radius, x + radius, y + radius, fill=fill, outline=edge)
                if value == HIT:
                    self.create_text(x, y, text="×", fill="#fff5e6", font=(FONT, max(9, tile // 2), "bold"))
        self.draw_effect()

    def center(self, row, col):
        offset = (self.tile - max(2, self.tile // 10)) / 2
        return self.left + col * self.tile + offset, self.top + row * self.tile + offset

    def draw_ship(self, cells, name, *, ghost=False, sunk=False):
        """Draw a top-down hull, rotating the same artwork for vertical ships."""
        row, col = cells[0]
        cx, cy = self.center(row, col)
        vertical = cells[-1][0] != row
        tile = self.tile
        aft, bow = -.38, len(cells) - .62
        beam = .22 if name == "Submarine" else .28
        hull, trim, deck = {
            "Carrier": ("#6a9bb2", "#bdd9e6", "#36596f"),
            "Battleship": ("#8a9ebd", "#c2d1eb", "#425a7a"),
            "Cruiser": ("#73a5a0", "#bde0d4", "#3b6869"),
            "Submarine": ("#8895a8", "#bcc9d5", "#414e6a"),
            "Destroyer": ("#6c98a8", "#b6d9df", "#315b6e"),
        }.get(name, ("#83a9a9", "#bed4cb", "#3a6269"))
        if ghost:
            hull, trim, deck = "#5f9d8c", "#b3ecce", "#42796e"
        if sunk:
            hull, trim, deck = "#596268", "#8b8f88", "#3a4149"

        def points(vertices):
            return [value for u, v in vertices for value in
                    ((cx + v * tile, cy + u * tile) if vertical else (cx + u * tile, cy + v * tile))]

        def polygon(vertices, fill, outline=""):
            self.create_polygon(*points(vertices), fill=fill, outline=outline)

        def block(u, v, w, h, fill):
            polygon(((u, v), (u + w, v), (u + w, v + h), (u, v + h)), fill)

        profile = ((aft, -.16), (aft + .19, -beam), (bow - .40, -beam),
                   (bow, 0), (bow - .40, beam), (aft + .19, beam), (aft, .16))
        polygon(tuple((u + .04, v + .08) for u, v in profile), "#0d262e")
        polygon(profile, hull, trim)
        self.create_line(*points(((aft + .15, -beam + .08), (bow - .44, -beam + .08))), fill=trim)
        if name == "Carrier":
            for section in range(len(cells) * 2 - 1):
                block(aft + .23 + section * .47, -.035, .24, .07, "#e4e5cb")
            block(1.72, .09, .58, .13, deck)
        elif name == "Submarine":
            block(.64, -.055, 1.12, .11, deck)
            block(1.0, -.16, .39, .32, trim)
        elif not ghost:
            block(.63, -.13, .56, .26, deck)
            for position in (.12, bow - .64):
                block(position, -.12, .25, .24, deck)
                block(position + .2, -.03, .22, .06, trim)

    def animate(self, shot):
        self.stop_animation()
        self.effect = (shot["row"], shot["col"], shot["result"], shot["sunk"], 0)
        self.animation_frame()

    def stop_animation(self):
        if self.effect_id is not None:
            self.after_cancel(self.effect_id)
            self.effect_id = None
        self.effect = None
        self.delete("shot_effect")

    def animation_frame(self):
        row, col, result, sunk, frame = self.effect
        self.effect_id = None
        if frame == 30:
            self.stop_animation()
            return
        self.draw_effect()
        self.effect = row, col, result, sunk, frame + 1
        self.effect_id = self.after(30, self.animation_frame)

    def draw_effect(self):
        self.delete("shot_effect")
        if self.effect is None:
            return
        row, col, result, sunk, frame = self.effect
        x, y = self.center(row, col)
        if frame < 7:
            distance = (7 - frame) * self.tile * .35
            direction = 1 if self.target else -1
            tip_x, tip_y = x - direction * distance, y + distance
            for width, fill in ((5, "#91573d"), (2, "#ffe0a0")):
                self.create_line(tip_x - direction * self.tile * .7, tip_y + self.tile * .7,
                                 tip_x, tip_y, fill=fill, width=width, tags="shot_effect")
            return
        frame -= 7
        progress = frame / 23
        hit = result == "hit"
        color = ("#ffd17b" if frame < 9 else "#dd794e") if hit else ("#d4f4ff" if frame < 9 else "#7ab8cd")
        radius = self.tile * (.19 + progress * (.88 if sunk else .67))
        self.create_oval(x - radius, y - radius, x + radius, y + radius,
                         outline=color, width=2, tags="shot_effect")
        ripple = radius * .68
        self.create_oval(x - ripple, y - ripple, x + ripple, y + ripple,
                         outline=color, tags="shot_effect")
        if hit:
            particles = 12 if sunk else 8
            for index in range(particles):
                angle = index * math.tau / particles + .18
                dx, dy = math.cos(angle), math.sin(angle)
                start, end = radius * .66, radius * (1.50 - progress * .28)
                self.create_line(x + dx * start, y + dy * start, x + dx * end, y + dy * end,
                                 fill=color, width=2, tags="shot_effect")
        if frame < 5:
            flash = self.tile * (.29 - progress * .4)
            self.create_oval(x - flash, y - flash, x + flash, y + flash,
                             fill="#fff2d2" if hit else "#d2f5fd", outline="", tags="shot_effect")


class BattleshipWindow:
    def __init__(self, root, server_host=HOST):
        self.root = root
        self.server_host = server_host
        self.match = Match(server_host=server_host)
        self.state = None
        self.counter_id = None
        self.last_animated = 0
        self.local_names = DEFAULT_NAMES
        self.banner_text = ("", "", "")
        self.sweep = 0
        root.title("Battleship")
        root.configure(bg=PAPER)
        root.geometry(f"{min(1240, root.winfo_screenwidth() - 40)}x{min(780, root.winfo_screenheight() - 110)}")
        root.minsize(850, 690)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<KeyPress-r>", self.rotate)
        root.bind("<KeyPress-R>", self.rotate)
        self.configure_styles()
        self.build()
        self.refresh()
        self.poll_id = root.after(175, self.poll_online)
        self.radar_id = root.after(45, self.animate_radar)

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        for name, bg, fg, active, border in (
            ("Control", PANEL, INK, "#284754", EDGE),
            ("Primary", TEAL, "#092a2a", MINT, TEAL),
            ("Top", NAVY_LIGHT, INK, "#28535d", "#3c5961"),
        ):
            for widget in ("TButton", "TMenubutton"):
                key = f"{name}.{widget}"
                style.configure(key, background=bg, foreground=fg, bordercolor=border, padding=(10, 7),
                                font=(FONT, 11, "bold"), relief="flat", focusthickness=2, focuscolor="#aa7031")
                style.map(key, background=[("disabled", "#203541"), ("active", active)],
                          foreground=[("disabled", "#8399a1")])

    def build(self):
        bar = tk.Frame(self.root, bg=NAVY, padx=23, pady=10)
        bar.pack(fill="x")
        label(bar, "⌖", size=22, bg=TEAL, color=NAVY, bold=True, padx=7, pady=1).pack(side="left")
        label(bar, "BATTLESHIP", size=15, bg=NAVY, color=INK, bold=True).pack(side="left", padx=10)
        new_button = ttk.Menubutton(bar, text="New match", style="Top.TMenubutton")
        modes = tk.Menu(new_button, tearoff=False)
        for mode, text in MODE_LABELS.items():
            modes.add_command(label=text, command=lambda choice=mode: self.new_match(choice))
        new_button.configure(menu=modes)
        new_button.pack(side="right")
        ttk.Button(bar, text="How to play", style="Top.TButton", command=self.show_help).pack(side="right", padx=(0, 8))

        main = tk.Frame(self.root, bg=PAPER, padx=22, pady=16)
        main.pack(fill="both", expand=True)
        self.banner = tk.Canvas(main, height=143, bg=NAVY, borderwidth=0, highlightthickness=0)
        self.banner.pack(fill="x", pady=(0, 13))
        self.banner.bind("<Configure>", lambda _event: self.draw_banner())

        self.content = tk.Frame(main, bg=PAPER)
        self.content.pack(fill="both", expand=True)
        for column in (0, 1):
            self.content.grid_columnconfigure(column, weight=1, uniform="board")
        self.content.grid_columnconfigure(2, minsize=240)
        self.content.grid_rowconfigure(0, weight=1)

        own = self.card(0, (0, 6))
        self.own_title = self.card_title(own, "Your fleet", "◈", ACTIVE_PANEL, TEAL)
        self.own_note = label(own, color=MUTED, anchor="w")
        self.own_note.pack(fill="x", pady=(2, 6))
        self.own_board = BoardCanvas(own, self.dispatch)
        self.own_board.pack(fill="both", expand=True)

        enemy = self.card(1, (6, 6))
        self.card_title(enemy, "Target waters", "⌖", "#402e32", RUST)
        self.enemy_note = label(enemy, color=MUTED, anchor="w")
        self.enemy_note.pack(fill="x", pady=(2, 6))
        self.enemy_board = BoardCanvas(enemy, self.dispatch, target=True)
        self.enemy_board.pack(fill="both", expand=True)

        self.command = self.card(2, (6, 0))
        self.command.configure(width=234, height=320)
        self.command.pack_propagate(False)
        self.cards = (own, enemy, self.command)

        self.handoff = tk.Frame(self.content, bg=CARD, highlightthickness=1, highlightbackground=EDGE)
        handoff_body = tk.Frame(self.handoff, bg=CARD)
        handoff_body.place(relx=.5, rely=.5, anchor="center")
        label(handoff_body, "⇄", size=26, color=TEAL, bg=ACTIVE_PANEL, padx=11).pack()
        self.handoff_title = label(handoff_body, size=23, bold=True)
        self.handoff_title.pack(pady=(12, 3))
        label(handoff_body, "Both boards are hidden. Hand the device to the next player.",
              color=MUTED).pack(pady=(0, 13))
        self.handoff_button = self.button(handoff_body, "I'm ready", "handoff", primary=True)
        self.handoff_button.pack()
        self.handoff_button.bind("<Return>", lambda _event: self.handoff_button.invoke())

        footer = tk.Frame(main, bg=PAPER)
        footer.pack(fill="x", pady=(11, 0))
        for name, symbol, fill, ink in (
            ("Ship", "▰", "#18796a", "#eaf9f3"),
            ("Hit", "×", "#b34127", "#ffffff"),
            ("Miss", "•", "#d8e8ee", "#365e70"),
        ):
            label(footer, symbol, bg=fill, color=ink, bold=True, width=2).pack(side="left", padx=(0, 4))
            label(footer, name, bg=PAPER, color=MUTED, bold=True).pack(side="left", padx=(0, 14))
        self.feedback = label(footer, bg=PAPER, color=RUST, anchor="e", bold=True, wraplength=530, justify="right")
        self.feedback.pack(side="right", fill="x", expand=True)

    def card(self, column, padding):
        panel = tk.Frame(self.content, bg=CARD, padx=12, pady=12, highlightthickness=1, highlightbackground=EDGE)
        panel.grid(row=0, column=column, sticky="nsew", padx=padding)
        return panel

    def card_title(self, parent, title, icon, icon_bg, icon_fg):
        line = tk.Frame(parent, bg=CARD)
        line.pack(fill="x")
        heading = label(line, title, size=18, bold=True, anchor="w")
        heading.pack(side="left")
        label(line, icon, bg=icon_bg, color=icon_fg, size=17, bold=True, width=2).pack(side="right")
        return heading

    def draw_banner(self):
        canvas = self.banner
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        cx, cy = width - 168, height / 2
        canvas.create_rectangle(width - 360, 0, width, height, fill=NAVY_LIGHT, outline="")
        canvas.create_arc(cx - 151, cy - 151, cx + 151, cy + 151, start=self.sweep, extent=44,
                          fill="#1d4447", outline="", tags="sweep")
        for radius in (37, 75, 113, 151):
            canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, outline="#426560")
        canvas.create_line(cx - 151, cy, cx + 151, cy, fill="#426560")
        canvas.create_line(cx, 0, cx, height, fill="#426560")
        for dx, dy in ((-87, -42), (58, 45), (119, -16)):
            canvas.create_oval(cx + dx - 3, cy + dy - 3, cx + dx + 3, cy + dy + 3, fill=MINT, outline="")

        mode, title, description = self.banner_text
        canvas.create_text(24, 23, text=f"●  {mode}", anchor="nw", fill=MINT, font=(MONO, 10, "bold"))
        title_size = 25 if len(title) > 27 else 36
        canvas.create_text(22, 47, text=title, anchor="nw", fill="#f2faf4", font=(FONT, title_size, "bold"))
        canvas.create_text(25, 108, text=description, anchor="nw", fill="#c8ded6", font=(FONT, 12))

    def animate_radar(self):
        self.sweep = (self.sweep + 3) % 360
        self.banner.itemconfigure("sweep", start=self.sweep)
        self.radar_id = self.root.after(45, self.animate_radar)

    def button(self, parent, text, action, *, primary=False, enabled=True):
        return ttk.Button(
            parent, text=text, command=self.rematch if action == "rematch" else lambda: self.dispatch(action),
            style="Primary.TButton" if primary else "Control.TButton",
            state="normal" if enabled else "disabled",
        )

    def dispatch(self, action, **fields):
        with self.match.lock:
            try:
                self.match.act(action, fields)
            except ValueError as error:
                self.match.message = str(error)
            except OSError:
                self.match.message = "Could not complete the action. Check the connection or save folder."
        self.refresh()

    def rotate(self, _event):
        if self.state["phase"] == "setup" and not self.state["ready"]:
            self.dispatch("rotate")

    def refresh(self):
        with self.match.lock:
            previous = self.state
            state = self.match.snapshot()
        if state == previous:
            return
        self.state = state
        self.render()
        if state["phase"] == "counter" and self.counter_id is None:
            self.counter_id = self.root.after(750, self.counter_shot)
        if state["phase"] == "handoff":
            for board in (self.own_board, self.enemy_board):
                board.stop_animation()
        else:
            for shot in reversed(state["log"]):
                if shot["number"] > self.last_animated:
                    board = self.own_board if shot["target"] == state["side"] else self.enemy_board
                    board.animate(shot)
                    self.last_animated = shot["number"]

    def counter_shot(self):
        self.counter_id = None
        self.dispatch("counter")

    def poll_online(self):
        if self.match.mode in ONLINE_MODES:
            self.refresh()
        self.poll_id = self.root.after(55, self.poll_online)

    def new_match(self, mode):
        phase = self.state["phase"]
        has_match = (
            phase in ("battle", "counter", "report", "handoff", "waiting")
            or phase == "setup" and (self.state["position"] > 0 or self.state["side"] > 0)
        )
        if has_match and not messagebox.askyesno(
            "Start a new match?", "The current match will close. Start a new match?", parent=self.root,
        ):
            return
        if mode == "Local":
            self.ask_local_names()
        elif mode in ONLINE_MODES:
            host = simpledialog.askstring(
                "Connect to a game server",
                f"Enter its IP address or hostname.\nUse {HOST} when server.py runs on this computer.",
                initialvalue=self.server_host, parent=self.root,
            )
            if host and host.strip():
                self.server_host = host.strip()
                self.start_match(mode)
        else:
            self.start_match(mode)

    def ask_local_names(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Local multiplayer")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg=CARD)
        form = tk.Frame(dialog, bg=CARD, padx=24, pady=20)
        form.pack(fill="both", expand=True)
        label(form, "Name your captains", size=24, bold=True, anchor="w").pack(fill="x")
        label(form, "Share this screen and take turns commanding your fleets.",
              color=MUTED, anchor="w", wraplength=365, justify="left").pack(fill="x", pady=(3, 12))
        fields = []
        for index, name in enumerate(self.local_names, 1):
            label(form, f"Player {index}", size=10, bold=True, anchor="w").pack(fill="x", pady=(5, 2))
            entry = ttk.Entry(form, width=30, font=(FONT, 14))
            entry.insert(0, name)
            entry.pack(fill="x", ipady=4)
            fields.append(entry)
        error = label(form, color=RUST, size=10, anchor="w", wraplength=350, justify="left")
        error.pack(fill="x", pady=(6, 2))

        def submit(_event=None):
            try:
                self.local_names = player_names(*(entry.get() for entry in fields))
            except ValueError as exc:
                error.configure(text=str(exc))
                return
            dialog.destroy()
            self.start_match("Local", self.local_names)

        buttons = tk.Frame(form, bg=CARD)
        buttons.pack(fill="x", pady=(5, 0))
        ttk.Button(buttons, text="Start local match", style="Primary.TButton", command=submit).pack(side="right")
        ttk.Button(buttons, text="Cancel", style="Control.TButton", command=dialog.destroy).pack(side="right", padx=(0, 6))
        dialog.bind("<Return>", submit)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
        dialog.wait_visibility()
        dialog.grab_set()
        fields[0].focus_set()
        fields[0].selection_range(0, "end")

    def start_match(self, mode, names=DEFAULT_NAMES):
        self.cancel_counter()
        self.match.close()
        self.match = Match(mode, self.server_host, names)
        self.last_animated = 0
        for board in (self.own_board, self.enemy_board):
            board.stop_animation()
        self.refresh()

    def rematch(self):
        self.start_match(self.match.mode, self.match.names)

    def show_help(self):
        messagebox.showinfo(
            "How to play",
            "Place all five ships on your board. Click a square, use R to rotate, "
            "or choose Randomize to deploy the whole fleet.\n\n"
            "Take one shot per turn by choosing an unmarked square in Target waters. "
            "Sink all five opposing ships to win. In local multiplayer, review your shot, "
            "then use Pass screen to hide the boards before handing over the device.\n\n"
            "Keyboard: Tab to an active board, move with the arrow keys, and press Enter to select.",
            parent=self.root,
        )

    def cancel_counter(self):
        if self.counter_id is not None:
            self.root.after_cancel(self.counter_id)
            self.counter_id = None

    def close(self):
        self.root.after_cancel(self.poll_id)
        self.root.after_cancel(self.radar_id)
        self.cancel_counter()
        for board in (self.own_board, self.enemy_board):
            board.stop_animation()
        self.match.close()
        self.root.destroy()

    def render(self):
        state = self.state
        phase, side, mode = state["phase"], state["side"], state["mode"]
        player_name = state["names"][side]
        can_fire = state["can_fire"]
        placing = phase == "setup" and not state["ready"]
        winner = state["winner"]
        latest = state["log"][0] if state["log"] else None
        if mode == "Local":
            victory_title = f"{winner} wins!"
        else:
            victory_title = "Victory!" if winner == "You" else "Defeat"

        title, description = {
            "setup": (
                f"{player_name}, deploy your fleet" if mode == "Local" else "Deploy your fleet",
                "Click a square to place your next ship." if placing else "Your fleet is ready.",
            ),
            "waiting": (
                "Fleet linked" if state["online_name"] else "Connecting to server",
                "Waiting for the server to start the battle." if mode == "Online Computer"
                else "Both captains must deploy their fleets before the battle starts.",
            ),
            "handoff": ("Pass the screen", "The next player can reveal their fleet when ready."),
            "report": (
                self.shot_title(latest) if latest else "Shot complete",
                "Review the shot, then hide the boards before handing over.",
            ),
            "counter": (
                "Computer lining up a shot",
                self.shot_title(latest) if latest else "The computer is taking its turn.",
            ),
            "battle": (
                f"{player_name}’s turn" if mode == "Local" else
                "Your turn to fire" if can_fire else "Shot away" if state["pending"] else "Opponent’s turn",
                "Click an unmarked square in target waters." if can_fire else "Waiting for the next shot.",
            ),
            "finished": (
                victory_title,
                f"{winner} sank the opposing fleet." if mode == "Local" else
                "You sank the opposing fleet." if winner == "You" else "Your fleet has been sunk.",
            ),
            "offline": ("Connection closed", "Start a new online match to reconnect."),
        }[phase]
        self.banner_text = MODE_LABELS[mode].upper(), title, description
        self.draw_banner()
        self.feedback.configure(text=state["message"])

        if phase == "handoff":
            for card in self.cards:
                card.grid_remove()
            self.handoff_title.configure(text=f"{player_name}, you’re up")
            self.handoff.place(x=0, y=0, relwidth=1, relheight=1)
            self.handoff.lift()
            self.handoff_button.after_idle(self.handoff_button.focus_set)
            return

        self.handoff.place_forget()
        for card in self.cards:
            card.grid()
        self.own_title.configure(text=f"{player_name}’s fleet" if mode == "Local" else "Your fleet")
        self.own_note.configure(text="Place ships here." if phase == "setup" else "Your ships and incoming shots.")
        if phase == "setup":
            enemy_note = "Unlocks when battle begins."
        elif can_fire:
            enemy_note = "Ready to fire · choose an open square."
        else:
            enemy_note = "Enemy ship positions are hidden."
        self.enemy_note.configure(text=enemy_note, fg=TEAL if can_fire else MUTED)
        self.own_board.show(
            state["own"], "place" if placing else None,
            last=self.last_shot(side), fleet=state["fleet"],
            length=state["fleet"][state["position"]]["size"] if placing else 0,
            orientation=state["orientation"],
        )
        self.enemy_board.show(state["enemy"], "fire" if can_fire else None,
                              last=self.last_shot(1 - side), hint=state["hint"])

        focused = self.root.focus_get()
        focus_text = focused.cget("text") if isinstance(focused, ttk.Button) and focused.master == self.command else None
        for child in self.command.winfo_children():
            child.destroy()
        if phase == "setup":
            self.render_setup()
        else:
            self.render_battle()
        if focus_text is not None:
            for child in self.command.winfo_children():
                if isinstance(child, ttk.Button) and child.cget("text") == focus_text and not child.instate(["disabled"]):
                    child.focus_set()
                    break

    def last_shot(self, side):
        shot = next((shot for shot in self.state["log"] if shot["target"] == side), None)
        return (shot["row"], shot["col"]) if shot else None

    @staticmethod
    def shot_title(shot):
        square = square_name(shot["row"], shot["col"])
        return f"{shot['sunk']} sunk at {square}!" if shot["sunk"] else f"{shot['result'].title()} at {square}"

    def render_setup(self):
        state = self.state
        text = "Start battle"
        if state["mode"] in ONLINE_MODES:
            text = "Join online match"
        elif state["mode"] == "Local" and state["side"] == 0:
            text = "Pass screen"
        if state["can_resume"]:
            self.button(self.command, "Resume saved match", "resume").pack(side="bottom", fill="x", pady=(4, 0))
        self.button(self.command, text, "start", primary=True, enabled=state["ready"]).pack(
            side="bottom", fill="x", pady=(4, 0),
        )

        label(self.command, "Fleet setup", size=18, bold=True, anchor="w").pack(fill="x")
        if state["ready"]:
            instruction = "All five ships are in position."
        else:
            current = state["fleet"][state["position"]]
            instruction = f"Next: {current['name']} · {current['size']} squares"
        label(self.command, instruction, color=MUTED, anchor="w").pack(fill="x", pady=(3, 8))
        for index, ship in enumerate(state["fleet"]):
            selected = index == state["position"]
            background = ACTIVE_PANEL if selected else PANEL
            row = tk.Frame(self.command, bg=background, padx=6, pady=3)
            row.pack(fill="x", pady=2)
            label(row, ship["name"], bg=background, size=10, bold=selected).pack(side="left")
            color = TEAL if selected or ship["placed"] else MUTED
            label(row, "■" * ship["size"], bg=background, color=color, size=9, mono=True).pack(side="right")

        direction = "Horizontal" if state["orientation"] == HORIZONTAL else "Vertical"
        self.button(self.command, f"↻  {direction} (R)", "rotate", enabled=not state["ready"]).pack(fill="x", pady=(8, 3))
        tools = tk.Frame(self.command, bg=CARD)
        tools.pack(fill="x", pady=(0, 5))
        self.button(tools, "Randomize", "random").pack(side="left", fill="x", expand=True, padx=(0, 3))
        self.button(tools, "Undo", "undo", enabled=state["position"] > 0).pack(side="right", fill="x", expand=True)

    def render_battle(self):
        state = self.state
        phase = state["phase"]
        if phase == "finished":
            self.render_results()
            return
        if phase == "report":
            self.button(self.command, "Pass screen", "pass", primary=True).pack(side="bottom", fill="x", pady=(8, 0))
        elif phase in ("battle", "counter"):
            tools = tk.Frame(self.command, bg=CARD)
            tools.pack(side="bottom", fill="x", pady=(8, 0))
            self.button(tools, "Hint", "hint", enabled=state["can_fire"]).pack(side="left", fill="x", expand=True)
            if state["mode"] == "Computer":
                self.button(tools, "Save", "save").pack(side="right", fill="x", expand=True, padx=(4, 0))
        elif phase == "offline":
            self.button(self.command, "Set up again", "rematch", primary=True).pack(side="bottom", fill="x")

        label(self.command, "Battle report", size=18, bold=True, anchor="w").pack(fill="x")
        afloat = sum(not ship["sunk"] for ship in state["fleet"])
        hits, misses = state["stats"][state["side"]]
        status = f"{afloat} ships afloat  ·  {hits} hits / {hits + misses} shots"
        if state["online_name"]:
            status += f" · {state['online_name']}"
        label(self.command, status, color=MUTED, anchor="w", wraplength=198, justify="left").pack(fill="x", pady=(4, 10))
        if not state["log"]:
            label(self.command, "Shots will appear here.", color=MUTED, anchor="w").pack(fill="x")
            return
        latest, *history = state["log"]
        impact_color = RUST if latest["result"] == "hit" else "#a6dcf0"
        impact_background = "#402e32" if latest["result"] == "hit" else PANEL
        impact = tk.Frame(self.command, bg=impact_background, padx=8, pady=8)
        impact.pack(fill="x", pady=(0, 8))
        label(impact, latest["attacker"], bg=impact_background, color=impact_color, bold=True,
              size=9, anchor="w", wraplength=180, justify="left").pack(fill="x")
        label(impact, self.shot_title(latest), bg=impact_background, color=impact_color, bold=True,
              size=13, anchor="w", wraplength=180, justify="left").pack(fill="x")
        for shot in history[:4]:
            line = tk.Frame(self.command, bg=PANEL, padx=6, pady=4)
            line.pack(fill="x", pady=2)
            square = square_name(shot["row"], shot["col"])
            result = "Sunk" if shot["sunk"] else shot["result"].title()
            label(line, f"{square}  {result}", size=10, bg=PANEL,
                  color=RUST if shot["result"] == "hit" else MUTED, bold=True).pack(side="right")
            label(line, shot["attacker"], size=9, bg=PANEL, wraplength=105, justify="left").pack(side="left")

    def render_results(self):
        state = self.state
        self.button(self.command, "Play again", "rematch", primary=True).pack(side="bottom", fill="x", pady=(8, 0))
        if state["mode"] in ONLINE_MODES:
            label(self.command, "Restart the game server for the next online match.", color=MUTED, size=10,
                  wraplength=195, justify="left").pack(side="bottom", fill="x")
        label(self.command, "Match results", size=18, bold=True, anchor="w").pack(fill="x")
        rankings = merge_sort([
            {"name": name, "hits": hits, "misses": misses, "accuracy": calculate_accuracy(hits, misses)}
            for name, (hits, misses) in zip(state["names"], state["stats"])
        ])
        for entry in rankings:
            name, hits, misses = entry["name"], entry["hits"], entry["misses"]
            won = name == state["winner"]
            background = ACTIVE_PANEL if won else PANEL
            result = tk.Frame(self.command, bg=background, padx=8, pady=8)
            result.pack(fill="x", pady=(8, 0))
            label(result, name, size=13, bold=True, bg=background, anchor="w", wraplength=175,
                  justify="left").pack(fill="x")
            total = hits + misses
            accuracy = f"{entry['accuracy']:.0f}% accuracy" if total else "No shots fired"
            label(result, f"{hits} / {total} hits   ·   {accuracy}", size=10, bg=background,
                  color=MUTED, anchor="w").pack(fill="x")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-host", default=HOST, help="Host running server.py for online matches")
    options = parser.parse_args()
    try:
        root = tk.Tk()
    except tk.TclError as error:
        parser.exit(1, f"Could not open the Battleship window: {error}\n")
    BattleshipWindow(root, options.server_host)
    root.mainloop()


if __name__ == "__main__":
    main()
