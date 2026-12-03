import socket
import json
import sys
import threading
import queue

from board import create_board
from ship import create_fleet, setup_fleet
from PlayerAttack import PlayerAttack

HOST = "127.0.0.1"
PORT = 5001

reader = None
receiver_thread = None

def send_json(connection, data):
    message = json.dumps(data) + "\n"
    connection.sendall(message.encode("utf-8"))


def receive_json(reader):
    message = reader.readline()

    if not message:
        raise ConnectionError("Server disconnected.")

    return json.loads(message)


def get_attack_coordinates():
    while True:
        try:
            row = int(input("Enter attack row (0-9): "))
            col = int(input("Enter attack column (0-9): "))

            if 0 <= row <= 9 and 0 <= col <= 9:
                return row, col

            print("Coordinates must be between 0 and 9.")

        except ValueError:
            print("Please enter numbers only.")

def receive_game_messages(reader, message_queue):

    while True:

        try:
            data = receive_json(reader)

            message_queue.put(data)

            if data.get("type") == "game_over":
                return

        except (ConnectionError, OSError, ValueError) as error:

            message_queue.put({
                "type": "connection_error",
                "message": str(error)
            })

            return


def start_client():
    game_mode = "computer" if len(sys.argv) > 1 and sys.argv[1] == "computer" else "player"
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        client.connect((HOST, PORT))
        reader = client.makefile("r", encoding="utf-8")

        #send game mode to server
        send_json(client, {
            "action": "join",
            "mode": game_mode
        })


        # Receive player identity.
        player_info = receive_json(reader)
        player_name = player_info["player"]

        print(player_info["message"])
        print(f"You are {player_name}.")

        # Create the local board. Each ship is sent to the server as it is placed.
        player_board = create_board()
        enemy_board = create_board()
        player_attack = PlayerAttack()
        player_ships = create_fleet()

        def confirm_place(ship, row, col, orientation):
            send_json(client, {
                "action": "place_ship",
                "ship": ship.ship_name,
                "row": row,
                "col": col,
                "orientation": orientation,
            })
            response = receive_json(reader)
            if response.get("status") == "ok":
                return True, ""
            return False, response.get("reason", "Server rejected that ship.")

        def confirm_undo():
            send_json(client, {"action": "undo_ship"})
            response = receive_json(reader)
            if response.get("status") == "ok":
                return True, ""
            return False, response.get("reason", "Server could not undo that ship.")

        def confirm_done():
            send_json(client, {"action": "placement_done"})
            response = receive_json(reader)
            if response.get("status") == "ready":
                return True, ""
            return False, response.get("reason", "Server did not accept the fleet.")

        setup_fleet(
            player_name,
            player_board,
            player_ships,
            confirm_place=confirm_place,
            confirm_undo=confirm_undo,
            confirm_done=confirm_done,
        )

        ready_message = receive_json(reader)
        print("\n" + ready_message["message"])

        message_queue = queue.Queue()

        receiver_thread = threading.Thread(
            target=receive_game_messages,
            args=(reader, message_queue),
            daemon=True
        )

        receiver_thread.start()

        # Online game loop.
        while True:
            data = message_queue.get()
            message_type = data.get("type")

            if message_type == "turn":
                print("\n" + data["message"])

                if data["your_turn"]:
                    attack_message = player_attack.create_attack_message(
                        enemy_board
                    )

                    send_json(client, attack_message)

            elif message_type == "attack_result":

                player_attack.handle_attack_result(
                    data,
                    player_name,
                    player_board,
                    enemy_board
                )

            elif message_type == "game_over":
                print("\n" + data["message"])
                
            elif message_type == "connection_error":

                print(data["message"])
                break

            else:
                print("\nUnexpected server message: " + str(data))

    except ConnectionRefusedError:
        print("Could not connect. Is the server running?")

    except (ConnectionError, json.JSONDecodeError, OSError) as error:
        print(f"Connection error: {error}")

    finally:

        try:
            client.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

        if receiver_thread is not None:
            receiver_thread.join()

        if reader is not None:
            reader.close()

        client.close()


if __name__ == "__main__":
    start_client()