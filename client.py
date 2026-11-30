import socket
import json

from board import create_board
from ship import create_fleet, setup_fleet

HOST = "127.0.0.1"
PORT = 5000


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


def start_client():
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        client.connect((HOST, PORT))
        reader = client.makefile("r", encoding="utf-8")

        # Receive player identity.
        player_info = receive_json(reader)
        player_name = player_info["player"]

        print(player_info["message"])
        print(f"You are {player_name}.")

        # Create and place ships locally.
        player_board = create_board()
        player_ships = create_fleet()

        setup_fleet(player_name, player_board, player_ships)

        # Send ship placement to the server.
        send_json(client, {
            "action": "place_ships",
            "board": player_board
        })

        response = receive_json(reader)

        if response["status"] != "success":
            print(response["message"])
            return

        print(response["message"])

        ready_message = receive_json(reader)
        print("\n" + ready_message["message"])

        # Online game loop.
        while True:
            data = receive_json(reader)
            message_type = data.get("type")

            if message_type == "turn":
                print("\n" + data["message"])

                if data["your_turn"]:
                    row, col = get_attack_coordinates()

                    send_json(client, {
                        "action": "attack",
                        "row": row,
                        "col": col
                    })

            elif message_type == "attack_result":
                if data["status"] == "error":
                    print("\n" + data["message"])
                else:
                    print(
                        f"\n{data['attacker']} attacked "
                        f"({data['row']}, {data['col']}): "
                        f"{data['result']}"
                    )

            elif message_type == "game_over":
                print("\n" + data["message"])
                break

    except ConnectionRefusedError:
        print("Could not connect. Is the server running?")

    except (ConnectionError, json.JSONDecodeError, OSError) as error:
        print(f"Connection error: {error}")

    finally:
        client.close()


if __name__ == "__main__":
    start_client()