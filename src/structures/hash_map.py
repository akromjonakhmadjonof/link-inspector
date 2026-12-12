class HashMap:
    def __init__(self, capacity=8):
        if not isinstance(capacity, int) or capacity < 1:
            raise ValueError("Capacity must be a positive integer")

        self.buckets = [[] for _ in range(capacity)]
        self.count = 0

    def put(self, key, value):
        index = hash(key) % len(self.buckets)
        # Keys with the same bucket index share this list.
        bucket = self.buckets[index]

        for pair in bucket:
            if pair[0] == key:
                pair[1] = value
                return

        bucket.append([key, value])
        self.count += 1

    def get(self, key, default=None):
        index = hash(key) % len(self.buckets)

        for pair in self.buckets[index]:
            if pair[0] == key:
                return pair[1]

        return default

    def contains(self, key):
        index = hash(key) % len(self.buckets)

        for pair in self.buckets[index]:
            if pair[0] == key:
                return True

        return False

    def remove(self, key):
        index = hash(key) % len(self.buckets)
        bucket = self.buckets[index]

        for i in range(len(bucket)):
            if bucket[i][0] == key:
                pair = bucket.pop(i)
                self.count -= 1
                return pair[1]

        raise KeyError(key)

    def keys(self):
        keys = []
        for bucket in self.buckets:
            for key, value in bucket:
                keys.append(key)
        return keys

    def items(self):
        items = []
        for bucket in self.buckets:
            for key, value in bucket:
                items.append((key, value))
        return items

    def size(self):
        return self.count

    def is_empty(self):
        return self.count == 0
