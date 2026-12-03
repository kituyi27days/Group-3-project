# Battleship (Project name)

## The application

We are building a networked, multiplayer Battleship game where two players can play against each other or against a computer. Each player places their ships on a board and takes turns attacking the other player's board until one player wins.
## The team

| Full name | GitHub username |
|-----------|------------------|
|Alesha Husnain |@aleshahusnain24|
| Nathan Kituyi    | @kituyi27days     |
| Jean Gabriel Lauviah Mensah Ava    | @Jean-Lauviah     |
| Akshat Rana   | @akshatrana-cmd     |
| Elroie Shiferaw    | Elroi4004    |

Note:  Be sure to [add all of the group members to as collaborators on this repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/inviting-collaborators-to-a-personal-repository).

### Merge Sort – Player Accuracy Rankings

     I implemented Merge Sort in game_statistics.py to rank players based on their shooting accuracy after a game. The algorithm uses  Divide and Conquer           strategy by repeatedly splitting the player list into smaller halves, sorting each half recursively, and merging them back together in descending order of           accuracy.

     Time Complexity: O(n log n)(because it's merge sort)
     Space Complexity: O(n) 



## Running it

```
python3 main.py
```

On Windows, use `python main.py`. The game opens a Python Tkinter window. Choose **New match** for local two-player, online multiplayer, or either computer mode.

Click your own board to place ships. Press **R** to rotate, **Undo** to remove the last ship, or **Randomize** to deploy all five. Once battle begins, click an unmarked square in **Target waters** to fire. Local two-player hides the boards when you pass the screen.

### Online play

1. Run `python3 server.py` in a separate terminal on the host computer.
2. Launch `python3 main.py` on each player's computer. Choose **New match → Online multiplayer** and enter the host computer's IP address. Use `127.0.0.1` for both windows when playing on one computer.
3. Deploy both fleets and click **Join online match** in each window. For **Online vs computer**, only one window needs to join.

Connect from the same local network when using two computers. The server listens on TCP port `5001` and runs one match per launch. Restart it before the next online match.

To use the original terminal interface, run `python3 game.py`.

## Design

## Player Attack Greedy Algorithim And Time Complexity
For my algorithm strategy, I implemented a greedy attack hint system that helps the player decide where to attack next.

The algorithm assigns scores to available coordinates, prioritizing positions adjacent to existing hits and using a checkerboard pattern to improve its search strategy.

It is considered greedy because it selects the best immediate option without considering future moves.

The time complexity is O(n²) because the algorithm traverses every position on the board and checks a maximum of four neighbouring coordinates. Its auxiliary space complexity is O(1) because it uses a fixed number of variables.

### Computer Opponent — Queue and Greedy Algorithm
The Computer Opponent uses an ArrayQueue to store possible attack positions. The queue follows the First-In, First-Out (FIFO) principle. When the computer hits a ship, the four valid neighbouring positions are added to the queue if they have not already been attacked or added.

The computer uses a greedy algorithm in greedy_attack() to choose its next target. It checks each position in the queue and gives it a score based on the number of valid neighbouring positions that have not been attacked. It selects the position with the highest score. If there are no available queued targets, the computer chooses a random valid position.

Time Complexity: O(n²) in the worst case for the greedy_attack(), where n is the number of queued targets. Removing an item from the front of the list using pop(0) takes O(n) time, and the algorithm processes the queue.

Space Complexity: O(n) for storing target positions in the queue.

###  COMPUTER OPPONENT — Socket and Concurrency

The Computer Opponent is integrated into the server-client system. When a player selects computer mode, the client connects to the server through a TCP socket. The client sends game actions to the server using JSON messages.

The server creates a ComputerOpponent object and calls `computer_attack()` when it is the computer's turn. The server processes the attack and sends the result back to the client using JSON messages. This allows the player to interact with the computer opponent through the same client-server communication system.

The server also uses separate receiving threads for connected clients. These threads allow the server to receive messages from clients while managing the game.

### Ship placement — Big-O

The computer fleet is placed by backtracking in `place_fleet_backtracking`. Ships are tried one at a time. On an N×N board each ship has O(N²) start cells and 2 orientations, and each try checks O(L) cells in the occupancy set. With K ships the worst case is O((N²)^K · L). A branch ends as soon as one ship cannot fit, so a standard fleet (N = 10, K = 5, 17 cells) finishes immediately. Extra space is O(N²) for the candidate list and the occupancy set, plus O(K) for the recursion and the undo stack.

That search runs on a `ship-placement` thread while the player is typing their own ships. The battle does not read the computer board until that thread has been joined.

## Required Files

| File | What it is |
|------|------------|
| [`MILESTONES.md`](MILESTONES.md) | **the project requirements** - all four milestones, what's due when |
| [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md) | who owns which slice, and which commit proves each member did each topic |
| [`AI-USAGE.md`](AI-USAGE.md) | the AI policy, and your team's disclosure |




| Constant | Value | What it means |
|---|---:|---|
| `BOARD_SIZE` | `10` | The board is 10 × 10 |
| `EMPTY` | `"~"` | An untouched water position |
| `SHIP` | `"S"` | A position containing a ship |
| `HIT` | `"X"` | A ship position that has been hit |
| `MISS` | `"O"` | An attack that missed |
| `HORIZONTAL` | `"H"` | Horizontal ship placement |
| `VERTICAL` | `"V"` | Vertical ship placement |
| `PLAYER` | `"Player"` | Used when referring to the human player |
| `COMPUTER` | `"Computer"` | Used when referring to the computer |
| `TOTAL_SHIPS` | `5` | Number of ships each player has |

| Ship | Size |
|---|---:|
| Carrier | 5 |
| Battleship | 4 |
| Cruiser | 3 |
| Submarine | 3 |
| Destroyer | 2 |
