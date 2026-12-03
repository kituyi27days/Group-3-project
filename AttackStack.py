class AttackStack:

    def __init__(self):
        self.stack = []

    def push(self, row, column, result):
        attack = {
            "row": row,
            "column": column,
            "result": result
        }

        self.stack.append(attack)

    def pop(self):
        if self.is_empty():
            return None

        return self.stack.pop()

    def peek(self):
        if self.is_empty():
            return None

        return self.stack[-1]

    def is_empty(self):
        return len(self.stack) == 0

    def size(self):
        return len(self.stack)

    def get_history(self):
        temporary_stack = AttackStack()
        temporary_stack.stack = self.stack.copy()

        history = []

        while not temporary_stack.is_empty():
            history.append(temporary_stack.pop())

        return history

    def to_list(self):
        return self.stack.copy()

    def from_list(self, data):
        self.stack = data.copy()