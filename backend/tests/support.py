class MemoryStore:
    """Non-persistent replacement only for isolated test processes."""

    def __init__(self):
        self.keys = {}

    def get_password(self, service, username):
        return self.keys.get((service, username))

    def set_password(self, service, username, value):
        self.keys[service, username] = value

    def delete_password(self, service, username):
        del self.keys[service, username]
