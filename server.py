
import socket
import json
import threading
import queue

from board import create_board
from placement import PlacementBoard, handle_placement_message
from ship import create_fleet, setup_computer_fleet
from Computer import ComputerOpponent

HOST = "0.0.0.0"
PORT = 5001

BOARD_SIZE = 10
EMPTY = "~"
SHIP = "S"
TOTAL_SHIP_CELLS = 17


def send_json(connection, data):
    message = json.dumps(data) + "\n"
    connection.sendall(message.encode("utf-8"))


def receive_json(reader):
    message = reader.readline()

    if not message:
        raise ConnectionError("Client disconnected.")

    return json.loads(message)


def receive_messages(client_index, reader, message_queue):
    """Continuously receive messages from one client in its own thread."""
    while True:
        try:
            data = receive_json(reader)
            message_queue.put((client_index, data))

        except (ConnectionError, json.JSONDecodeError, OSError, ValueError):
            message_queue.put((client_index, None))
            return


def validate_board(board):
    if not isinstance(board, list) or len(board) != BOARD_SIZE:
        return False

    ship_cells = 0

    for row in board:
        if not isinstance(row, list) or len(row) != BOARD_SIZE:
            return False

        for cell in row:
            if cell not in (EMPTY, SHIP):
                return False

            if cell == SHIP:
                ship_cells += 1

    return ship_cells == TOTAL_SHIP_CELLS


def send_turn_message(clients, current_player):
    for i, client in enumerate(clients):
        send_json(client["connection"], {
            "type": "turn",
            "your_turn": i == current_player,
            "message": (
                "It is your turn. Enter your attack coordinates."
                if i == current_player
                else "Waiting for the other player to attack..."
            )
        })


def start_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    server.bind((HOST, PORT))

    server.listen(2)
    
    print(f"Server started on {HOST}:{PORT}")
    print("Waiting for players...")

    clients = []
    player_boards = {}
    message_queue = queue.Queue()

    try:
        # Accept the first player.
        connection, address = server.accept()
        reader = connection.makefile("r", encoding="utf-8")

        # Receive the selected game mode.
        join_message = receive_json(reader)
        game_mode = join_message.get("mode", "player")
        #print("Received game mode:", game_mode)

        clients.append({
            "connection": connection,
            "reader": reader,
            "name": "Player 1"
        })

        print(f"Player 1 connected from {address}")



        # Accept a second player for player-versus-player.
        if game_mode == "player":
            print("Waiting for the second player...")

            connection, address = server.accept()
            reader = connection.makefile("r", encoding="utf-8")

            receive_json(reader)

            clients.append({
                "connection": connection,
                "reader": reader,
                "name": "Player 2"
            })

            print(f"Player 2 connected from {address}")




        # Tell each client their player identity.
        for client in clients:
            send_json(client["connection"], {
                "player": client["name"],
                "message": "Connected successfully!"
            })

        print("\nPlayers connected!")

        # Start one receiving thread for each client.
        for i, client in enumerate(clients):
            thread = threading.Thread(
                target=receive_messages,
                args=(i, client["reader"], message_queue),
                daemon=True
            )
            thread.start()

        print("Receiving threads started.")
        print("Waiting for ship placements...\n")

        # One placement session per player.
        placements = []

        for _client in clients:
            placements.append({
                "session": PlacementBoard(BOARD_SIZE),
                "board": create_board(),
                "fleet": create_fleet(),
                "ready": False,
            })

        ready_count = 0

        while ready_count < len(clients):
            client_index, data = message_queue.get()

            if data is None:
                raise ConnectionError("A client disconnected.")

            client = clients[client_index]
            state = placements[client_index]

            if state["ready"]:
                send_json(client["connection"], {
                    "status": "rejected",
                    "reason": "Placement is already finished.",
                })
                continue

            response = handle_placement_message(
                state["session"],
                state["board"],
                state["fleet"],
                data,
            )

            send_json(client["connection"], response)

            if response.get("status") == "ready":
                state["ready"] = True
                player_boards[client["name"]] = state["board"]
                ready_count += 1
                print(f"{client['name']} finished ship placement.")

            elif response.get("status") == "rejected":
                print(
                    f"{client['name']} placement rejected: "
                    f"{response.get('reason')}"
                )

        print("\nAll players are ready!")

        for client in clients:
            send_json(client["connection"], {
                "type": "ready",
                "message": "Ship placement is finished. The game is ready!"
            })

        # COMPUTER MODE.
        if game_mode == "computer":
            computer_board = create_board()
            computer_fleet = create_fleet()
            setup_computer_fleet(computer_board, computer_fleet)

            computer_opponent = ComputerOpponent()
            player_board = player_boards["Player 1"]
            client = clients[0]

            print("Computer game started!")

            while True:
                # Human player's turn.
                send_json(client["connection"], {
                    "type": "turn",
                    "your_turn": True,
                    "message": "It is your turn. Enter your attack coordinates."
                })

                client_index, data = message_queue.get()

                if data is None:
                    raise ConnectionError("Client disconnected.")

                if client_index != 0:
                    continue

                if data.get("action") != "attack":
                    send_json(client["connection"], {
                        "type": "attack_result",
                        "status": "error",
                        "message": "Invalid action."
                    })
                    continue

                row = data.get("row")
                col = data.get("col")

                # Validate coordinates.
                if (
                    type(row) is not int
                    or type(col) is not int
                    or not (0 <= row < BOARD_SIZE)
                    or not (0 <= col < BOARD_SIZE)
                ):
                    send_json(client["connection"], {
                        "type": "attack_result",
                        "status": "error",
                        "message": "Invalid coordinates. Try again."
                    })
                    continue

                target_cell = computer_board[row][col]

                # Prevent attacking the same position twice.
                if target_cell in ("X", "O"):
                    send_json(client["connection"], {
                        "type": "attack_result",
                        "status": "error",
                        "message": "You already attacked that position."
                    })
                    continue

                # Process the human attack.
                if target_cell == SHIP:
                    computer_board[row][col] = "X"
                    result = "Hit!"
                else:
                    computer_board[row][col] = "O"
                    result = "Miss!"

                send_json(client["connection"], {
                    "type": "attack_result",
                    "status": "success",
                    "attacker": "Player 1",
                    "row": row,
                    "col": col,
                    "result": result
                })

                print(f"Player 1 attacked ({row}, {col}): {result}")

                # Check whether the computer has ships remaining.
                ships_remaining = any(
                    SHIP in board_row
                    for board_row in computer_board
                )

                if not ships_remaining:
                    send_json(client["connection"], {
                        "type": "game_over",
                        "winner": "Player 1",
                        "message": "Player 1 wins the game!"
                    })
                    break

                # Computer's turn.
                attack = computer_opponent.computer_attack(player_board)

                if attack is None:
                    send_json(client["connection"], {
                        "type": "game_over",
                        "winner": "Player 1",
                        "message": "Player 1 wins the game!"
                    })
                    break

                ai_row, ai_col = attack

                if player_board[ai_row][ai_col] == "X":
                    ai_result = "Hit!"
                else:
                    ai_result = "Miss!"

                send_json(client["connection"], {
                    "type": "attack_result",
                    "status": "success",
                    "attacker": "Computer",
                    "row": ai_row,
                    "col": ai_col,
                    "result": ai_result
                })

                print(
                    f"Computer attacked ({ai_row}, {ai_col}): "
                    f"{ai_result}"
                )

                # Check whether the player has ships remaining.
                player_ships_remaining = any(
                    SHIP in board_row
                    for board_row in player_board
                )

                if not player_ships_remaining:
                    send_json(client["connection"], {
                        "type": "game_over",
                        "winner": "Computer",
                        "message": "Computer wins the game!"
                    })
                    break



        # PLAYER-VERSUS-PLAYER MODE.
        else:
            current_player = 0

            while True:
                send_turn_message(clients, current_player)

                # Wait for a message from either receiving thread.
                while True:
                    client_index, data = message_queue.get()

                    if data is None:
                        raise ConnectionError("A client disconnected.")

                    # Only the active player can attack.
                    if client_index != current_player:
                        send_json(clients[client_index]["connection"], {
                            "type": "attack_result",
                            "status": "error",
                            "message": "It is not your turn."
                        })
                        continue

                    break

                attacking_client = clients[current_player]
                opponent_index = 1 - current_player
                opponent_name = clients[opponent_index]["name"]

                if data.get("action") != "attack":
                    send_json(attacking_client["connection"], {
                        "type": "attack_result",
                        "status": "error",
                        "message": "Invalid action."
                    })
                    continue

                row = data.get("row")
                col = data.get("col")

                # Validate coordinates.
                if (
                    type(row) is not int
                    or type(col) is not int
                    or not (0 <= row < BOARD_SIZE)
                    or not (0 <= col < BOARD_SIZE)
                ):
                    send_json(attacking_client["connection"], {
                        "type": "attack_result",
                        "status": "error",
                        "message": "Invalid coordinates. Try again."
                    })
                    continue

                # Get the opponent's board.
                target_board = player_boards[opponent_name]
                target_cell = target_board[row][col]

                # Prevent attacking the same position twice.
                if target_cell in ("X", "O"):
                    send_json(attacking_client["connection"], {
                        "type": "attack_result",
                        "status": "error",
                        "message": "You already attacked that position. Try again."
                    })
                    continue

                # Process the attack.
                if target_cell == SHIP:
                    target_board[row][col] = "X"
                    result = "Hit!"
                else:
                    target_board[row][col] = "O"
                    result = "Miss!"

                print(
                    f"{attacking_client['name']} attacked "
                    f"({row}, {col}): {result}"
                )

                # Send the result to both players.
                for client in clients:
                    send_json(client["connection"], {
                        "type": "attack_result",
                        "status": "success",
                        "attacker": attacking_client["name"],
                        "row": row,
                        "col": col,
                        "result": result
                    })

                # Check whether the opponent has ships remaining.
                ships_remaining = any(
                    SHIP in board_row
                    for board_row in target_board
                )

                if not ships_remaining:
                    winner = attacking_client["name"]

                    print(f"\n{winner} wins!")

                    for client in clients:
                        send_json(client["connection"], {
                            "type": "game_over",
                            "winner": winner,
                            "message": f"{winner} wins the game!"
                        })

                    break

                # Switch turns after a valid attack.
                current_player = opponent_index

    except (ConnectionError, json.JSONDecodeError, OSError, ValueError) as error:
        print(f"Server error: {error}")

    finally:
        for client in clients:
            client["reader"].close()
            client["connection"].close()

        server.close()
        print("Server closed.")


if __name__ == "__main__":
    start_server()
