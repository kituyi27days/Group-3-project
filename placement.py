"""Ship-placement state: an occupancy set and an undo stack.

The board grid stays the picture the rest of the game draws and attacks.
This module is the placement record beside that grid.

Occupancy set
    A set of (row, col) cells that already hold a ship. Membership is
    expected O(1). Checking a ship of length L is therefore O(L) set
    lookups. Scanning the whole N x N grid, or walking every ship already
    placed, is not required.

Undo stack
    Each accepted ship is pushed as one record. Undo pops that record and
    clears exactly those cells. The stack depth is the number of ships
    placed, at most K. Push and pop are O(1); clearing a ship is O(L).

Space is O(C) for the set, where C is the number of ship cells (17 on a
standard fleet), and O(K) for the stack.
"""

import random
import threading

from board import EMPTY

HORIZONTAL = "H"
VERTICAL = "V"


class PlacementMove:
    """One accepted placement, stored so it can be undone later."""

    def __init__(self, ship_name, cells, row, col, orientation):
        self.ship_name = ship_name
        self.cells = cells
        self.row = row
        self.col = col
        self.orientation = orientation


class PlacementBoard:
    """Occupancy set plus a stack of placement moves."""

    def __init__(self, size):
        self.size = size
        self._occupied = set()
        self._stack = []
        # One placement session can be updated from a worker thread.
        # The lock covers the check-then-occupy update, not the whole search.
        self._lock = threading.Lock()

    def depth(self):
        """How many ships are currently on the undo stack."""
        return len(self._stack)

    def is_occupied(self, row, col):
        """Expected O(1) occupancy query."""
        return (row, col) in self._occupied

    def cells_for(self, length, row, col, orientation):
        """Return the cells a ship would cover, or None if it does not fit.

        Bounds are decided here in O(1). The cell list itself is O(L).
        """
        orientation = orientation.upper()

        if orientation == HORIZONTAL:
            if not (0 <= row < self.size and 0 <= col and col + length <= self.size):
                return None
            return [(row, col + offset) for offset in range(length)]

        if orientation == VERTICAL:
            if not (0 <= col < self.size and 0 <= row and row + length <= self.size):
                return None
            return [(row + offset, col) for offset in range(length)]

        return None

    def can_place(self, length, row, col, orientation):
        """Reject a ship that leaves the board or hits an occupied cell.

        Overlap is decided by the set, not by scanning other ships.
        """
        cells = self.cells_for(length, row, col, orientation)
        if cells is None:
            return False, "Invalid placement! Check the orientation and board boundaries."

        for cell in cells:
            if cell in self._occupied:
                return False, "Invalid placement! That ship overlaps another ship."

        return True, ""

    def place(self, ship, board, row, col, orientation):
        """Occupy cells, write them on the grid, and push the move.

        Check and update happen together so the set and the grid stay
        on the same cells. Overlap check is O(L); the push is O(1).
        """
        with self._lock:
            orientation = orientation.upper()
            allowed, reason = self.can_place(ship.size, row, col, orientation)
            if not allowed:
                return False, reason

            ship.apply_placement(board, row, col, orientation)
            cells = list(ship.coordinates)

            for cell in cells:
                self._occupied.add(cell)

            self._stack.append(
                PlacementMove(ship.ship_name, cells, row, col, orientation)
            )
            return True, ""

    def undo(self, board, fleet):
        """Pop the last ship and free its cells. Return that move, or None.

        Pop is O(1). Clearing the ship is O(L).
        """
        with self._lock:
            if not self._stack:
                return None

            move = self._stack.pop()

            for row, col in move.cells:
                board[row][col] = EMPTY
                self._occupied.discard((row, col))

            for ship in fleet:
                if ship.ship_name == move.ship_name:
                    ship.coordinates = []
                    ship.orientation = HORIZONTAL
                    break

            return move


def place_fleet_backtracking(session, board, fleet, index=0):
    """Place fleet[index:] by backtracking. Return True when every ship fits.

    Algorithm
        Ships are placed one at a time, largest index first as given.
        For the current ship, every start cell and both orientations are
        tried. The occupancy set rejects overlaps. If a later ship cannot
        fit, the current ship is popped off the undo stack and the next
        candidate is tried.

    Time
        An N x N board has O(N^2) start cells and 2 orientations, so one
        ship has O(N^2) candidates. Each candidate checks O(L) cells.
        With K ships the worst case is O((N^2)^K * L): every candidate of
        every ship is explored. The search stops a branch as soon as one
        ship has no open cells, so a normal 10 x 10 fleet (K = 5, 17
        cells) finishes immediately instead of reaching that bound.

    Space
        O(N^2) for the candidate list and the occupancy set, plus O(K)
        for the recursion depth and the undo stack.
    """
    if index == len(fleet):
        return True

    ship = fleet[index]
    candidates = []
    for row in range(session.size):
        for col in range(session.size):
            candidates.append((row, col, HORIZONTAL))
            candidates.append((row, col, VERTICAL))

    # Order changes which legal fleet we find. Every candidate is still tried
    # before the search gives up on this ship.
    random.shuffle(candidates)

    for row, col, orientation in candidates:
        placed, _reason = session.place(ship, board, row, col, orientation)
        if not placed:
            continue
        if place_fleet_backtracking(session, board, fleet, index + 1):
            return True
        session.undo(board, fleet)

    return False


def handle_placement_message(session, board, fleet, message):
    """Apply one client placement message and return the reply to send back.

    place_ship checks the occupancy set and pushes the undo stack.
    undo_ship pops that stack. placement_done is accepted only when all
    K ships are on the board. The attack loop is not handled here.
    """
    if not isinstance(message, dict):
        return {"status": "rejected", "reason": "Placement message must be an object."}

    action = message.get("action")

    if action == "place_ship":
        ship_name = message.get("ship")
        row = message.get("row")
        col = message.get("col")
        orientation = message.get("orientation")
        ship = None
        for candidate in fleet:
            if candidate.ship_name == ship_name:
                ship = candidate
                break

        if ship is None:
            return {"status": "rejected", "reason": "Unknown ship."}
        if ship.coordinates:
            return {"status": "rejected", "reason": f"{ship.ship_name} is already placed."}
        if type(row) is not int or type(col) is not int or not isinstance(orientation, str):
            return {"status": "rejected", "reason": "Row, column, and orientation are required."}

        placed, reason = session.place(ship, board, row, col, orientation)
        if not placed:
            return {"status": "rejected", "reason": reason}

        return {
            "status": "ok",
            "ship": ship.ship_name,
            "placed": session.depth(),
            "message": f"{ship.ship_name} placed.",
        }

    if action == "undo_ship":
        move = session.undo(board, fleet)
        if move is None:
            return {"status": "rejected", "reason": "Nothing to undo."}
        return {
            "status": "ok",
            "ship": move.ship_name,
            "placed": session.depth(),
            "message": f"Removed {move.ship_name}.",
        }

    if action == "placement_done":
        if session.depth() != len(fleet):
            return {
                "status": "rejected",
                "reason": "Place all five ships before finishing.",
            }
        return {"status": "ready", "message": "Ship placement accepted."}

    return {"status": "rejected", "reason": "Unknown placement action."}
