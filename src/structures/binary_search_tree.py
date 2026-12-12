class TreeNode:
    def __init__(self, value):
        self.value = value
        self.left = None
        self.right = None


class BinarySearchTree:
    def __init__(self):
        self.root = None
        self.count = 0

    def insert(self, value):
        if self.root is None:
            self.root = TreeNode(value)
            self.count += 1
            return

        current = self.root
        while current is not None:
            if value == current.value:
                return

            if value < current.value:
                if current.left is None:
                    current.left = TreeNode(value)
                    self.count += 1
                    return
                current = current.left
            else:
                if current.right is None:
                    current.right = TreeNode(value)
                    self.count += 1
                    return
                current = current.right

    def contains(self, value):
        current = self.root

        while current is not None:
            if value == current.value:
                return True
            if value < current.value:
                current = current.left
            else:
                current = current.right

        return False

    def remove(self, value):
        parent = None
        node = self.root
        while node is not None and node.value != value:
            parent = node
            node = node.left if value < node.value else node.right
        if node is None:
            raise KeyError(value)
        # Replace a two-child node with its next larger value.
        if node.left is not None and node.right is not None:
            parent = node
            successor = node.right
            while successor.left is not None:
                parent = successor
                successor = successor.left
            node.value = successor.value
            node = successor
        child = node.left if node.left is not None else node.right
        if parent is None:
            self.root = child
        elif parent.left is node:
            parent.left = child
        else:
            parent.right = child
        self.count -= 1

    def to_list(self):
        values = []
        # Use a stack to visit values in sorted order.
        stack = []
        node = self.root
        while node is not None or stack:
            while node is not None:
                stack.append(node)
                node = node.left
            node = stack.pop()
            values.append(node.value)
            node = node.right
        return values

    def size(self):
        return self.count

    def is_empty(self):
        return self.count == 0
