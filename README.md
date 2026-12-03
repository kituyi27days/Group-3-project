# Battleship (Project name)

## The application

We are building a networked, multiplayer Battleship game where two players can play against each other or against a computer. Each player places their ships on a board and takes turns attacking the other player's board until one player wins.
## The team

| Full name | GitHub username |
|-----------|-----------------|
| Nathan Kituyi    | @kituyi27days     |
| Jean Gabriel Lauviah Mensah Ava    | @Jean-Lauviah     |
| Akshat Rana   | @akshatrana-cmd     |
<<<<<<< HEAD
| Nathan Kituyi    | kituyi27days     |
=======
| Alesha Husnain    | @aleshahusnain24 |
>>>>>>> a629fb8375ef1139b7fbcd118d342ab13cf7da0e
| Elroie Shiferaw    | Elroi4004    |

Note:  Be sure to [add all of the group members to as collaborators on this repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/inviting-collaborators-to-a-personal-repository).
Elroie Shiferaw

**Merge Sort – Player Accuracy Rankings

     I implemented Merge Sort in game_statistics.py to rank players based on their shooting accuracy after a game. The algorithm uses  Divide and Conquer           strategy by repeatedly splitting the player list into smaller halves, sorting each half recursively, and merging them back together in descending order of           accuracy.

     Time Complexity: O(n log n)(because it's merge sort)
     Space Complexity: O(n) 
**

<!-- Fill this in at Milestone 0. Teams of four: delete the fifth row.
     The GitHub username must be the one that authors your commits, so your work in the
     history can be matched to you - check yours with:  git log --format='%an <%ae>'
     Who owns which slice, and what each member contributed, go in CONTRIBUTIONS.md. -->

## Running it

```
python main.py
```

## Design

<Leave this until Milestone 3. Then add, in about a page: how the pieces fit together
(server, client, engine, storage), and a short **Big-O note** for the algorithm your team
implemented - what it does, its complexity, and why that is fast enough here.>

### Ship placement — Big-O

The computer fleet is placed by backtracking in `place_fleet_backtracking`. Ships are tried one at a time. On an N×N board each ship has O(N²) start cells and 2 orientations, and each try checks O(L) cells in the occupancy set. With K ships the worst case is O((N²)^K · L). A branch ends as soon as one ship cannot fit, so a standard fleet (N = 10, K = 5, 17 cells) finishes immediately. Extra space is O(N²) for the candidate list and the occupancy set, plus O(K) for the recursion and the undo stack.

That search runs on a `ship-placement` thread while the player is typing their own ships. The battle does not read the computer board until that thread has been joined.

## Required Files

| File | What it is |
|------|------------|
| [`MILESTONES.md`](MILESTONES.md) | **the project requirements** - all four milestones, what's due when |
| [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md) | who owns which slice, and which commit proves each member did each topic |
| [`AI-USAGE.md`](AI-USAGE.md) | the AI policy, and your team's disclosure |

> **This file is yours.** The sections above are part of your Milestone 0 write-up - fill
> them in together, and fill in the slices table in `CONTRIBUTIONS.md` at the same time.
> From Milestone 1 on, grow "The application" and "Running it" into a real README for your
> project, and keep the team table, the tech plan, and these pointers.
>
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
