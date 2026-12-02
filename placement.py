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
