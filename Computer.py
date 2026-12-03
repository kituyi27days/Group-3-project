
# 1. Connect to board branch so that the computer can choose a row col to attack
import board
# computer generates random row col to attack
import random
import json
import argparse
import tkinter as tk


class ArrayQueue:
    def __init__(self): #creates empty queue
        self.items = []


    def enqueue(self, item):
        self.items.append(item) #adds new positon to the back queue

    def dequeue(self):
        if self.is_empty():
            return None
        return self.items.pop(0)# removes and returns the positon at the front 
    
    def front(self):
        if self.is_empty():
            return None
        return self.items[0] # looks at next positon without removing 

    def is_empty(self):
        return len(self.items) == 0

    def contains(self,item):
        return item in self.items 



class ComputerOpponent:
    def __init__(self, difficulty="easy"):
        self.difficulty = difficulty
        self.computer_previous_attacks = [] # stores locations alr attacked
        self.hits = 0
        self.misses = 0
        self.target_queue = ArrayQueue() #connects the queue to computer --> stores positions the computer plans to look through queue to attack 


#Create computer opponent

# repeat till gets a valid attack
#tracks the previous attacks using a list/dictionary decides whether it hit or missed
# and  uses functions to manage he computer turn
# the computer chooses a location to attack
# and checks if that location was attacked already


# FROM PLAYER-ATTACK BRANCH  -  to check which locations are already attacked
#computer_previous_attacks = []


#CHECK IF COMPUTER ATTACK IS VALID-> ATTACKED
    def already_attacked(self,attack_row, attack_col): # def already_attacked(attack_row, attack_col, previous_attacks):


        if [attack_row, attack_col] in self.computer_previous_attacks: #if[attack_row, attack_col] in previous_attacks:
            return True
        else:
            return False


#STORE COMPUTER ATTACKS
    def record_attack(self,attack_row, attack_col):
        self.computer_previous_attacks.append([attack_row, attack_col])

    



# NEIGHBOURING POSTION INSIDE A QUEUE TO CHECK GOOPD TARGET
    def add_neighbouring_targets(self, row, col, game_board):
        neighbours = [
         (row-1, col), #UP
         (row+1, col), #DOWN
         (row, col-1), #L
         (row, col+1)  #R
        ]

        for r, c in neighbours:

            #check if the neighbouring positons are in the boards
            if 0 <= r < len(game_board) and 0<= c <len(game_board[r]):
                 #check if attacked oe added to queue
                if not self.already_attacked(r,c) and not self.target_queue.contains((r,c)):
                    self.target_queue.enqueue((r,c))


# GREEDY ALGORITHM
    def greedy_attack(self, game_board):
        best_target = None
        best_score = -1

        queue_size = len(self.target_queue.items)

    #chjeck every target in the queue
        for i in range(queue_size):
            row, col = self.target_queue.dequeue()

            if not self.already_attacked(row, col):
                score = 0 

                neighbours = [
                    (row-1, col),      
                    (row+1, col),
                    (row, col-1),
                    (row, col+1)
                ]

                for r,c in neighbours: # counts the neighbouring postions that have not been  attacked and uses the unattacked neighbour and targets
                    if 0 <= r < len(game_board) and 0 <= c < len(game_board[r]):
                        if not self.already_attacked(r,c):
                            score += 1

                # choose target with highest score 
                if score > best_score:
                     best_score = score
                     best_target = (row,col)

            self.target_queue.enqueue((row,col)) # put target in the queue list


        if best_target is not None:
            queue_size = len(self.target_queue.items)

            for i in range(queue_size):
                target = self.target_queue.dequeue()
                
                if  target != best_target:
                    self.target_queue.enqueue(target) # remove the selected target from the queue

        return best_target



#COMPUTER ATTACK FUNCTION
    def computer_attack(self, game_board): #def computer_attack(game_board, computer_previous_attacks):

        if self.all_positions_attacked(game_board):  # recursion function 
            print("Computer attacked at every position!")
            return None # all positions are taken



        target = self.greedy_attack(game_board)

        if target is not None:
            attack_row, attack_col = target

        # while not self.target_queue.is_empty(): #part of queue 

        #     attack_row, attack_col = self.target_queue.dequeue()
        #     if not self.already_attacked(attack_row, attack_col): #Check if not attacked
        #         break

        else: 
            # if the queue created is empty then choose a random position
            valid_attack = False
        
            while valid_attack == False:

                # board size comes form borad.py
                attack_row = random.randint(0, len(game_board) - 1)
                attack_col = random.randint(0, len(game_board[attack_row]) - 1)

                # check if the random genrated location is attacked already
                if self.already_attacked(attack_row, attack_col):
                    print("Computer already attacked this location. Generating a new attack...")
            
                else:
                    valid_attack =  True # successful at making an attack so end loop 
            

        #store the attack in th list
        self.record_attack(attack_row, attack_col)
        
        # refer to board class - check if the attack was a hit or miss
        if game_board[attack_row][attack_col] == board.SHIP:
            game_board[attack_row][attack_col] = board.HIT
            self.hits+=1
            print("Computer hit a ship!")
            
            self.add_neighbouring_targets(attack_row, attack_col, game_board) # add neighbouring positons to the queue

 
        else:
            #no ship at the location
            game_board[attack_row][attack_col] = board.MISS
            self.misses+=1
            print("Computer missed")


        return attack_row, attack_col




    
    # SAVE FILE I/O --> reading/writing to json file
    def save_data(self, filename="savegame.json"):
        try:
            with open(filename, "r") as file:
                save_data = json.load(file)
        except (FileNotFoundError, json.JSONDecodeError):
            save_data = {}

        save_data["computer"] = {
            "difficulty": self.difficulty,
            "hits": self.hits,
            "misses": self.misses,
            "attacks": self.computer_previous_attacks
        }

        with open(filename, "w") as file:
            json.dump(save_data, file, indent=4)

    def load_data(self, filename="savegame.json"):
        try:
            with open(filename, "r") as file:
                save_data = json.load(file)

            data = save_data.get("computer", {})
            self.difficulty = data.get("difficulty", self.difficulty)
            self.hits = data.get("hits", 0)
            self.misses = data.get("misses", 0)
            self.computer_previous_attacks = data.get("attacks", [])

        except (FileNotFoundError, json.JSONDecodeError):
            print("No saved computer data found.")



    def all_positions_attacked(self, game_board, position=0): # check if attacked every position on board
        total_positions = len(game_board) * len(game_board[0]) #10*10

        # BASE CASE
        if position  == total_positions: 
            return True

        columns  = len(game_board[0]) # to figure out row and col of position num
        row = position // columns
        col = position % columns

        # now check if its attacked or not 

        if not self.already_attacked(row,col):
            return False

        #RECURSIVE : moves on to next positon to check 
        return self.all_positions_attacked(game_board, position +1)



    
    # GUI INTERFACE ->have tkinter button for option difficulty selection menu
    def computer_display(self):
         # create window
        display = tk.Tk()
        display.title("Battleship - Computer Opponent")
        display.geometry("350x350")


        # TEST board
        game_board = [[board.EMPTY for col in range(10)]for row in range(10)]
        # add sample ships to the board
        game_board[0][0] = board.SHIP
        game_board[4][5] = board.SHIP
        game_board[9][9] = board.SHIP

        # button title
        heading = tk.Label(display, text="BATTLESHIP\nCOMPUTER OPPONENT", font=("Arial", 16, "bold"))
        heading.pack(pady=15)

        # display difficulty chosen to play with
        difficulty_label = tk.Label(display, text="Difficulty: " + self.difficulty, font=("Arial", 12))
        difficulty_label.pack(pady=5)

        # display menu to choose from
        updated_label = tk.Label(display, text="Choose an option:", font=("Arial", 11))
        updated_label.pack(pady=10)

        # display hits, misses and attacks counted
        display_label = tk.Label(display,   text="Hits: 0 | Misses: 0 | Attacks: 0",    font=("Arial", 11))
        display_label.pack(pady=5)

        # update statistics after an attack
        def update_values():
            display_label.config(
                text="Hits: " + str(self.hits)+" | Misses: " + str(self.misses)+" | Attacks: " + str(len(self.computer_previous_attacks)))


         # BUTTON 1 - computer attack
        def make_attack():
            result = self.computer_attack(game_board)

            if result is None:
                updated_label.config(text="All positions are attacked!")
            else:
                row, col = result
                updated_label.config(text="Computer attacked row " + str(row)+ ", column " + str(col))

            update_values()#method call to update counter
        attack_button = tk.Button(display, text="Computer Attack", width=22, command=make_attack)
        attack_button.pack(pady=8)


         # BUTTON 2 - view update vlaues for hit miss or attack
        def view_statistics():
            updated_label.config(text="Hits: " + str(self.hits) + " | Misses: " + str(self.misses) + " | Total attacks: " + str(len(self.computer_previous_attacks)))

        #menu option 
        stats_button = tk.Button(display, text="View updated values",width=22, command=view_statistics)
        stats_button.pack(pady=8)

        # BUTTON 3 - exit
        exit_button = tk.Button(display, text="Exit", width=22, command=display.destroy)
        exit_button.pack(pady=8)

        # keep window open
        display.mainloop()

        
        
#ARGPARSE -->has computer opponents difficulty selection 
if __name__ == "__main__":  # file can be imported 
    parser = argparse.ArgumentParser(description = "Game difficulty")

    parser.add_argument("--difficulty", choices= ["easy", "medium", "hard"], default= "easy")

    args = parser.parse_args() # collects the choice selected and passes it into the class
    computer = ComputerOpponent(difficulty = args.difficulty)

    computer.computer_display()





        