# =========================================================
# IMPORTS (From Person 1's board module & constants)
# =========================================================
from board import EMPTY, SHIP, BOARD_SIZE
from placement import PlacementBoard, place_fleet_backtracking
import json
import threading

HORIZONTAL = "H"
VERTICAL = "V"

def clear_screen():
    print("\033[2J\033[3J\033[H", end="", flush=True) 
# =========================================================
# SHIP CLASS (Person 2)
# =========================================================
class Ship:
    """
    Represents an individual ship in Battleship and manages its placement, 
    coordinates, and status on the 2D grid array.
    """
    def __init__(self, ship_name: str, size: int):
        self.ship_name = ship_name                  # Ship's name (e.g. "Carrier", "Battleship")
        self.size = size                            # Ship's length
        self.coordinates = []                       # List of occupied grid tuples: [(row, col), ...]
        self.orientation = HORIZONTAL               # "H" for Horizontal, "V" for Vertical
        self.hits = 0                               # Number of hits received

    def check_if_sunk(self) -> bool:
        """Returns True if the ship has taken hits equal to or exceeding its size."""
        return self.hits >= self.size

    def validate_placement(self, board: list[list[str]], row: int, col: int, orientation: str) -> bool:
        """
        Checks if the ship fits on the 10x10 board without going out of bounds 
        or overlapping existing ships ('~' represents untouched water).
        """
        num_rows = len(board)
        num_cols = len(board[0])
        orientation = orientation.upper()

        if orientation == HORIZONTAL:
            # 1. Right boundary check
            if col + self.size > num_cols:
                return False
            # 2. Overlap check against existing ships
            for c in range(col, col + self.size):
                if board[row][c] != EMPTY:
                    return False
                    
        elif orientation == VERTICAL:
            # 1. Bottom boundary check
            if row + self.size > num_rows:
                return False
            # 2. Overlap check against existing ships
            for r in range(row, row + self.size):
                if board[r][col] != EMPTY:
                    return False
        else:
            return False  # Invalid orientation input string

        return True

    def apply_placement(self, board: list[list[str]], row: int, col: int, orientation: str):
        """
        Updates the 2D grid cells with 'S' and stores the coordinates in self.coordinates.
        Must be called AFTER validate_placement() returns True.
        """
        self.orientation = orientation.upper()
        self.coordinates = []

        if self.orientation == HORIZONTAL:
            for c in range(col, col + self.size):
                board[row][c] = SHIP
                self.coordinates.append((row, c))
                
        elif self.orientation == VERTICAL:
            for r in range(row, row + self.size):
                board[r][col] = SHIP
                self.coordinates.append((r, col))


# =========================================================
# FLEET HELPER & SETUP LOOP
# =========================================================
def create_fleet() -> list[Ship]:
    """Instantiates the 5 standard Battleship game ships as objects."""
    return [
        Ship("Carrier", 5),
        Ship("Battleship", 4),
        Ship("Cruiser", 3),
        Ship("Submarine", 3),
        Ship("Destroyer", 2)
    ]



"""def setup_fleet(player_name: str, board: list[list[str]], fleet: list[Ship]):
    
    Interactively prompts the player to place all 5 ships in their fleet onto their 2D game board.
    
    print(f"\n==========================================")
    print(f" SHIP PLACEMENT PHASE: {player_name}")
    print(f"==========================================")
    
    for ship in fleet:
        placed = False
        while not placed:
            print_board(board, show_ships=True)
            print(f"\nPlacing: {ship.ship_name} (Size: {ship.size})")
            try:
                row = int(input(f"Enter starting ROW (0-{BOARD_SIZE - 1}): "))
                col = int(input(f"Enter starting COL (0-{BOARD_SIZE - 1}): "))
                orientation = input(f"Enter orientation ({HORIZONTAL} for Horizontal, {VERTICAL} for Vertical): ").strip().upper()

                # Validate input coordinates stay within 0-9 bounds
                if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
                    print(f"⚠️ Invalid coordinates! Row and Column must be between 0 and {BOARD_SIZE - 1}.")
                    continue

                # Run validation logic via the Ship instance method
                if ship.validate_placement(board, row, col, orientation):
                    ship.apply_placement(board, row, col, orientation)
                    placed = True
                    print(f"✅ Successfully placed {ship.ship_name} at {ship.coordinates}!")
                else:
                    print("❌ Invalid placement! Ship goes out of bounds or overlaps another ship. Try again.")

            except ValueError:
                print("⚠️ Invalid input! Please enter integer numbers for Row and Column.")
                
    print(f"\n🎉 All ships successfully placed for {player_name}!\n")
    print_board(board)"""

def start_computer_placement(board, fleet):
    """Place the computer fleet on a worker thread and return that thread.

    The caller keeps running, usually waiting for the human to type a
    ship position. The worker searches for a legal fleet at the same
    time. Join the thread before the battle reads the computer board.
    """
    errors = []

    def worker():
        try:
            session = PlacementBoard(len(board))
            if not place_fleet_backtracking(session, board, fleet):
                errors.append("No legal placement for the computer fleet.")
        except Exception as error:
            errors.append(str(error))

    thread = threading.Thread(target=worker, name="ship-placement")
    thread.placement_errors = errors
    thread.start()
    return thread


def setup_computer_fleet(board, fleet):
    """Place the computer fleet, waiting until the placement thread finishes."""
    thread = start_computer_placement(board, fleet)
    thread.join()
    if thread.placement_errors:
        raise RuntimeError(thread.placement_errors[0])
    print("Computer has placed all its ships!")

RESET = "\033[0m"

# Five distinct blues for the fleet the local player is placing.
FRIENDLY_SHIP_COLORS = {
    "Carrier": "\033[38;5;33m",
    "Battleship": "\033[38;5;45m",
    "Cruiser": "\033[38;5;39m",
    "Submarine": "\033[38;5;27m",
    "Destroyer": "\033[38;5;87m",
}

# Five distinct reds for the opposing fleet.
ENEMY_SHIP_COLORS = {
    "Carrier": "\033[38;5;196m",
    "Battleship": "\033[38;5;160m",
    "Cruiser": "\033[38;5;202m",
    "Submarine": "\033[38;5;124m",
    "Destroyer": "\033[38;5;210m",
}


def ship_color(ship_name, friendly):
    """Friendly ships stay in blue. Enemy ships stay in red."""
    palette = FRIENDLY_SHIP_COLORS if friendly else ENEMY_SHIP_COLORS
    return palette.get(ship_name, "\033[97m")


def paint(text, color):
    return f"{color}{text}{RESET}"


def print_fleet_board(board, fleet, friendly=True, hide_ships=False):
    """Color each placed ship so the five hulls can be told apart.

    hide_ships covers unhit ship cells with water. Hits and misses stay
    visible, so an opponent's placement is not shown at the start of battle.
    """
    color_at = {}
    for ship in fleet:
        color = ship_color(ship.ship_name, friendly)
        for cell in ship.coordinates:
            color_at[tuple(cell)] = color

    size = len(board)
    print("   " + " ".join(str(i) for i in range(size)))
    print("  " + "-" * (size * 2 + 1))

    for row_number, row in enumerate(board):
        pieces = []
        for col, cell in enumerate(row):
            if hide_ships and cell == SHIP:
                pieces.append(EMPTY)
                continue

            color = color_at.get((row_number, col))
            if color is None:
                pieces.append(cell)
            else:
                pieces.append(paint(cell, color))
        print(f"{row_number} | " + " ".join(pieces))


def print_ship_legend(fleet, friendly):
    """Show which color belongs to which ship."""
    side = "Friendly fleet: blue" if friendly else "Enemy fleet: red"
    print(f"\n{side}")
    for ship in fleet:
        color = ship_color(ship.ship_name, friendly)
        print(f"  {paint('S', color)} {paint(ship.ship_name, color)} ({ship.size})")


def setup_fleet(
    player_name: str,
    board: list[list[str]],
    fleet: list[Ship],
    confirm_place=None,
    confirm_undo=None,
    confirm_done=None,
):
    """Place the fleet. Undo is available only in this phase.

    U pops the last ship off the placement stack so a mistake can be
    corrected before the battle starts. Once this function returns, that
    stack is gone and undo can no longer be used.

    confirm_place, confirm_undo, and confirm_done are optional. The online
    client uses them to send each change to the server and wait for the
    reply before the local board keeps that change.
    """
    session = PlacementBoard(BOARD_SIZE)
    confirmations = []
    error_message = ""
    index = 0
    # This phase is always the current player's own fleet.
    friendly = True

    def show_placement():
        clear_screen()

        print(f"SHIP PLACEMENT: {player_name}\n")
        print_fleet_board(board, fleet, friendly)
        print_ship_legend(fleet, friendly)
        print(f"\nShips placed: {session.depth()} of {len(fleet)}")

        for message in confirmations:
            colored = message
            for ship in fleet:
                if ship.ship_name in message:
                    colored = paint(message, ship_color(ship.ship_name, friendly))
                    break
            print(colored)

        if error_message:
            print(f"\n{error_message}")

    def undo_last_ship():
        """Undo one placement. Returns None when the stack is empty.

        Online play asks the server to pop first. The local stack is
        popped only after the server accepts, so the two sides stay matched.
        """
        nonlocal error_message

        if confirm_undo is not None:
            allowed, reason = confirm_undo()
            if not allowed:
                error_message = reason
                return False

        move = session.undo(board, fleet)
        if move is None:
            return None

        if confirmations:
            confirmations.pop()

        return move

    # Stay in placement until every ship is down and the player keeps it.
    while True:
        reviewing = index >= len(fleet)

        if reviewing:
            show_placement()
            print(f"\nAll ships are placed for {player_name}.")
            print("Type U if the last ship was a mistake.")
            print("Press Enter to keep this fleet and leave placement.")

            choice = input("U or Enter: ").strip()

            if choice == "":
                if confirm_done is not None:
                    allowed, reason = confirm_done()
                    if not allowed:
                        error_message = reason
                        continue
                break

            if choice.upper() == "U":
                move = undo_last_ship()
                if move is None:
                    error_message = "Nothing to undo."
                elif move is False:
                    pass
                else:
                    index -= 1
                    error_message = (
                        f"Removed {move.ship_name}. Place it again."
                    )
            else:
                error_message = "Type U to undo the last ship, or press Enter."

            continue

        ship = fleet[index]
        show_placement()
        ship_label = paint(
            f"Placing: {ship.ship_name} (Size: {ship.size})",
            ship_color(ship.ship_name, friendly),
        )
        print(f"\n{ship_label}")

        if session.depth() > 0:
            print("Type U if the previous ship was a mistake.")

        try:
            row_text = input(
                f"Enter starting ROW (0-{BOARD_SIZE - 1}): "
            ).strip()

            if row_text.upper() == "U":
                move = undo_last_ship()
                if move is None:
                    error_message = "No ship has been placed yet."
                elif move is False:
                    pass
                else:
                    index -= 1
                    error_message = (
                        f"Removed {move.ship_name}. Place it again."
                    )
                continue

            row = int(row_text)
            col = int(
                input(f"Enter starting COL (0-{BOARD_SIZE - 1}): ")
            )
            orientation = input(
                f"Enter orientation ({HORIZONTAL} for Horizontal, "
                f"{VERTICAL} for Vertical): "
            ).strip().upper()

            accepted, reason = session.place(
                ship, board, row, col, orientation
            )

            if accepted and confirm_place is not None:
                remote_ok, remote_reason = confirm_place(
                    ship, row, col, orientation
                )
                if not remote_ok:
                    session.undo(board, fleet)
                    accepted = False
                    reason = remote_reason

            if accepted:
                confirmations.append(
                    f"Successfully placed {ship.ship_name} "
                    f"at {ship.coordinates}!"
                )
                error_message = ""
                index += 1
            else:
                error_message = reason

        except ValueError:
            error_message = (
                "Please enter integer numbers for Row and Column."
            )

    clear_screen()
    
def save_ships(player_ships, computer_ships, filename="savegame.json"):

    try:
        with open(filename, "r") as file:
            save_data = json.load(file)

    except (FileNotFoundError, json.JSONDecodeError):
        save_data = {
            "board": {},
            "ships": {},
            "player_attack": {},
            "computer": {},
            "game_state": {}
        }

    save_data["ships"] = {
        "player": [],
        "computer": []
    }

    for ship in player_ships:
        save_data["ships"]["player"].append({
            "name": ship.ship_name,
            "size": ship.size,
            "coordinates": ship.coordinates,
            "orientation": ship.orientation,
            "hits": ship.hits
        })

    for ship in computer_ships:
        save_data["ships"]["computer"].append({
            "name": ship.ship_name,
            "size": ship.size,
            "coordinates": ship.coordinates,
            "orientation": ship.orientation,
            "hits": ship.hits
        })

    with open(filename, "w") as file:
        json.dump(save_data, file, indent=4)
def load_ships(filename="savegame.json"):

    try:
        with open(filename, "r") as file:
            save_data = json.load(file)

    except (FileNotFoundError, json.JSONDecodeError):
        return [], []

    player_ships = []
    computer_ships = []

    for data in save_data["ships"]["player"]:
        ship = Ship(data["name"], data["size"])
        ship.coordinates = [tuple(position) for position in data["coordinates"]]
        ship.orientation = data["orientation"]
        ship.hits = data["hits"]
        player_ships.append(ship)

    for data in save_data["ships"]["computer"]:
        ship = Ship(data["name"], data["size"])
        ship.coordinates = [tuple(position) for position in data["coordinates"]]
        ship.orientation = data["orientation"]
        ship.hits = data["hits"]
        computer_ships.append(ship)

    return player_ships, computer_ships