def calculate_accuracy(hits, misses):
    total_attacks = hits + misses

    if total_attacks == 0:
        return 0

    return (hits / total_attacks) * 100


def merge_sort(players):
    if len(players) <= 1:
        return players

    middle = len(players) // 2

    left_half = merge_sort(players[:middle])
    right_half = merge_sort(players[middle:])

    return merge(left_half, right_half)


def merge(left, right):
    sorted_players = []
    i = 0
    j = 0

    while i < len(left) and j < len(right):
        if left[i]["accuracy"] >= right[j]["accuracy"]:
            sorted_players.append(left[i])
            i += 1
        else:
            sorted_players.append(right[j])
            j += 1

    sorted_players.extend(left[i:])
    sorted_players.extend(right[j:])

    return sorted_players


def display_rankings(players):

    for player in players:
        player["accuracy"] = calculate_accuracy(
            player["hits"],
            player["misses"]
        )

    sorted_players = merge_sort(players)

    print("\n========== PLAYER ACCURACY RANKINGS ==========")

    for position, player in enumerate(sorted_players, start=1):
        print(
            f"{position}. {player['name']} | "
            f"Hits: {player['hits']} | "
            f"Misses: {player['misses']} | "
            f"Accuracy: {player['accuracy']:.2f}%"
        )

    print("==============================================")