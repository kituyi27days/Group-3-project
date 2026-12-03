from board import SHIP, HIT, MISS, BOARD_SIZE
import json
import argparse
from AttackStack import AttackStack

parser = argparse.ArgumentParser()

parser.add_argument(
    "--show-history",
    action="store_true",
    help="Show the player's previous attack coordinates"
)

args = parser.parse_args()





class PlayerAttack:

    def __init__(self, show_history=False):
        self.previous_attacks = []
        self.hits = 0
        self.misses = 0
        self.show_history = show_history 
        self.attack_stack = AttackStack()


    def get_attack_coordinates(self):

        valid_coordinates = False

        while valid_coordinates == False:

            try:
                attack_row = int(
                    input("Enter the row you want to attack between 0 and 9 (inclusive): ")
                )

                attack_column = int(
                    input("Enter the column you want to attack between 0 and 9 (inclusive): ")
                )

                if attack_row < 0 or attack_row >= BOARD_SIZE:
                    print("Invalid row. Please enter a value between 0 and 9.")

                elif attack_column < 0 or attack_column >= BOARD_SIZE:
                    print("Invalid column. Please enter a value between 0 and 9.")

                else:
                    valid_coordinates = True

            except ValueError:
                print("Please enter numbers only.")

        return attack_row, attack_column


    def already_attacked(self, row, column):

        if [row, column] in self.previous_attacks:
            return True

        else:
            return False


    def record_attack(self, row, column):

        self.previous_attacks.append([row, column])


    def attack(self, board):

        if self.show_history:
            self.display_attack_history()

        choice = input(
            "Press H for an attack hint or Enter to continue: "
        ).lower().strip()

        if choice == "h":
            self.display_attack_hint(board)

        attack_row, attack_column = self.get_attack_coordinates()

        if self.already_attacked(attack_row, attack_column):
            print("You already attacked this location.")
            return self.attack(board)

        self.record_attack(attack_row, attack_column)

        if board[attack_row][attack_column] == SHIP:
            board[attack_row][attack_column] = HIT
            self.hits += 1
            result = "Hit"

        else:
            board[attack_row][attack_column] = MISS
            self.misses += 1
            result = "Miss"

        self.attack_stack.push(attack_row, attack_column, result)

        print(result + "!")


    def attack_at(self, board, attack_row, attack_column):

        if attack_row < 0 or attack_row >= BOARD_SIZE:
            return "Invalid row"

        if attack_column < 0 or attack_column >= BOARD_SIZE:
            return "Invalid column"

        if self.already_attacked(attack_row, attack_column):
            return "Already attacked"

        self.record_attack(attack_row, attack_column)

        if board[attack_row][attack_column] == SHIP:
            board[attack_row][attack_column] = HIT
            self.hits += 1
            return "Hit!"

        else:
            board[attack_row][attack_column] = MISS
            self.misses += 1
            return "Miss!"
    

    def to_dict(self):
        data = {
            "previous_attacks": self.previous_attacks,
            "hits": self.hits,
            "misses": self.misses,
            "attack_stack": self.attack_stack.to_list()
        }

        return data


    def from_dict(self, data):
        self.previous_attacks = data["previous_attacks"]
        self.hits = data["hits"]
        self.misses = data["misses"]

        if "attack_stack" in data:
            self.attack_stack.from_list(data["attack_stack"])
        else:
            self.attack_stack = AttackStack()

            for row, column in self.previous_attacks:
                self.attack_stack.push(row, column, "Unknown")


    def save_state(self, filename="savegame.json"):

        try:
            with open(filename, "r") as file:
                save_data = json.load(file)

        except FileNotFoundError:
            save_data = {
                "board": {},
                "ships": {},
                "player_attack": {},
                "computer": {},
                "game_state": {}
            }

        except json.JSONDecodeError:
            save_data = {
                "board": {},
                "ships": {},
                "player_attack": {},
                "computer": {},
                "game_state": {}
            }

        save_data["player_attack"] = self.to_dict()

        with open(filename, "w") as file:
            json.dump(save_data, file, indent=4)


    def load_state(self, filename="savegame.json"):

        try:
            with open(filename, "r") as file:
                save_data = json.load(file)

            if "player_attack" in save_data:

                player_attack_data = save_data["player_attack"]

                if player_attack_data != {}:
                    self.from_dict(player_attack_data)

        except FileNotFoundError:
            print("No saved game was found.")

        except json.JSONDecodeError:
            print("The save file is empty or invalid.")

    def display_attack_history(self):

        print("\n--- Attack History ---")

        if self.attack_stack.is_empty():
            print("No previous attacks.")
            return

        history = self.attack_stack.get_history()

        for attack in history:
            print(
                "Row:", attack["row"],
                "| Column:", attack["column"],
                "| Result:", attack["result"]
            )

        print("Total attacks:", self.attack_stack.size())

    def get_attack_hint(self, board):

        best_score = -1
        best_position = None
        size = len(board)

        directions = [
            (-1, 0),
            (1, 0),
            (0, -1),
            (0, 1)
        ]

        for row in range(size):
            for column in range(size):

                # Skip positions that have already been attacked
                if board[row][column] in (HIT, MISS):
                    continue

                score = 0

                # Prioritize positions next to existing hits
                for dr, dc in directions:

                    new_row = row + dr
                    new_column = column + dc

                    if 0 <= new_row < size and 0 <= new_column < size:

                        if board[new_row][new_column] == HIT:
                            score += 10

                # Encourage a checkerboard search pattern
                if (row + column) % 2 == 0:
                    score += 1

                # Store the best available attack
                if score > best_score:
                    best_score = score
                    best_position = (row, column)

        return best_position
    
    def display_attack_hint(self, board):

        hint = self.get_attack_hint(board)

        if hint is None:
            print("No available attacks remaining.")
            return

        row, column = hint

        print("\n--- Attack Hint ---")
        print(f"Recommended row: {row}")
        print(f"Recommended column: {column}")

    def create_attack_message(self, board):

        if self.show_history:
            self.display_attack_history()

        choice = input(
            "Press H for a hint or Enter to continue: "
        ).lower().strip()

        if choice == "h":
            self.display_attack_hint(board)

        while True:

            row, col = self.get_attack_coordinates()

            if self.already_attacked(row, col):
                print("You already attacked this position.")

            else:
                return {
                    "action": "attack",
                    "row": row,
                    "col": col
                }

    def handle_attack_result(
        self, data, player_name, player_board, enemy_board
    ):

        if data["status"] == "error":
            print(data["message"])
            return

        row = data["row"]
        col = data["col"]
        result = data["result"]

        if result == "Hit!":
            marker = HIT
        else:
            marker = MISS

        if data["attacker"] == player_name:

            if self.already_attacked(row, col):
                return

            enemy_board[row][col] = marker

            self.record_attack(row, col)

            if marker == HIT:
                self.hits += 1
            else:
                self.misses += 1

            self.attack_stack.push(
                row, col, result.rstrip("!")
            )

        else:
            player_board[row][col] = marker

        print(
            f"{data['attacker']} attacked "
            f"({row}, {col}): {result}"
        )




    


        


