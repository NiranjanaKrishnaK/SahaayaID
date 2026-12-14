"""Administrator authentication and in-memory lockout."""
import time
from .security import hash_password, verify_password


class AdminAuth:
    def __init__(self, db, max_attempts=5, lock_seconds=60):
        self.db, self.max_attempts, self.lock_seconds = db, max_attempts, lock_seconds

    def setup(self, username, password):
        if self.db.has_admin(): raise ValueError("Administrator setup is already complete.")
        if not username.strip(): raise ValueError("Enter an administrator username.")
        salt, digest = hash_password(password)
        self.db.add_admin(username.strip(), salt, digest)

    def login(self, username, password):
        now = time.time()
        with self.db.connect() as c:
            state = c.execute("SELECT failures,locked_until FROM auth_state WHERE id=1").fetchone()
        if now < state["locked_until"]: raise PermissionError(f"Login locked. Try again in {int(state['locked_until']-now)+1} seconds.")
        row = self.db.get_admin(username.strip())
        ok = bool(row and verify_password(password, row["salt"], row["password_hash"]))
        failures = 0 if ok else state["failures"] + 1
        locked = now + self.lock_seconds if failures >= self.max_attempts else state["locked_until"]
        if failures >= self.max_attempts: failures = 0
        with self.db.connect() as c:
            c.execute("UPDATE auth_state SET failures=?,locked_until=? WHERE id=1", (failures, 0.0 if ok else locked))
        if ok: return True
        return False

