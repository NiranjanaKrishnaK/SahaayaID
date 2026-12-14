"""SQLite persistence. Biometric vectors are encrypted before they reach this layer."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class _ClosingConnection(sqlite3.Connection):
    """SQLite's connection context manager commits but does not close its handle."""
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        con = sqlite3.connect(self.path, timeout=10, factory=_ClosingConnection)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def initialize(self):
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY, salt BLOB NOT NULL, password_hash BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS auth_state(id INTEGER PRIMARY KEY CHECK(id=1), failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);
            INSERT OR IGNORE INTO auth_state(id,failures,locked_until) VALUES(1,0,0);
            CREATE TABLE IF NOT EXISTS customers(customer_id TEXT PRIMARY KEY, full_name TEXT NOT NULL,
              notes TEXT NOT NULL DEFAULT '', balance_cents INTEGER NOT NULL DEFAULT 500000,
              created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS biometrics(id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
              embedding BLOB NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
              kind TEXT NOT NULL, amount_cents INTEGER NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS assistance(id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
              message TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, event TEXT NOT NULL, customer_id TEXT, created_at TEXT NOT NULL);
            """)

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def has_admin(self):
        with self.connect() as c: return c.execute("SELECT 1 FROM admins LIMIT 1").fetchone() is not None

    def add_admin(self, username, salt, password_hash):
        with self.connect() as c: c.execute("INSERT INTO admins VALUES(?,?,?)", (username, salt, password_hash))

    def get_admin(self, username):
        with self.connect() as c: return c.execute("SELECT * FROM admins WHERE username=?", (username,)).fetchone()

    def add_customer(self, customer_id, name, notes, encrypted_embeddings):
        now = self.now()
        with self.connect() as c:
            c.execute("INSERT INTO customers(customer_id,full_name,notes,created_at) VALUES(?,?,?,?)", (customer_id, name, notes, now))
            c.executemany("INSERT INTO biometrics(customer_id,embedding,created_at) VALUES(?,?,?)",
                          [(customer_id, e, now) for e in encrypted_embeddings])
            c.execute("INSERT INTO activity(event,customer_id,created_at) VALUES(?,?,?)", ("Enrollment", customer_id, now))

    def customers(self):
        with self.connect() as c: return c.execute("SELECT customer_id,full_name,notes,balance_cents,created_at FROM customers ORDER BY full_name").fetchall()

    def recent_activity(self):
        with self.connect() as c: return c.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 8").fetchall()

    def delete_customer(self, customer_id):
        with self.connect() as c: c.execute("DELETE FROM customers WHERE customer_id=?", (customer_id,))

    def embeddings(self):
        with self.connect() as c: return c.execute("SELECT customer_id,embedding FROM biometrics ORDER BY id").fetchall()

    def customer(self, customer_id):
        with self.connect() as c: return c.execute("SELECT * FROM customers WHERE customer_id=?", (customer_id,)).fetchone()

    def balance(self, customer_id):
        row = self.customer(customer_id)
        if row is None: raise KeyError("Customer not found.")
        return row["balance_cents"]

    def withdraw(self, customer_id, amount_cents):
        if not isinstance(amount_cents, int) or amount_cents <= 0: raise ValueError("Enter a positive withdrawal amount.")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT balance_cents FROM customers WHERE customer_id=?", (customer_id,)).fetchone()
            if row is None: raise KeyError("Customer not found.")
            if amount_cents > row[0]: raise ValueError("Withdrawal exceeds the available simulated balance.")
            c.execute("UPDATE customers SET balance_cents=balance_cents-? WHERE customer_id=?", (amount_cents, customer_id))
            c.execute("INSERT INTO transactions(customer_id,kind,amount_cents,created_at) VALUES(?,?,?,?)", (customer_id,"SIMULATED WITHDRAWAL",amount_cents,self.now()))
        return self.balance(customer_id)

    def transactions(self, customer_id, limit=20):
        with self.connect() as c: return c.execute("SELECT * FROM transactions WHERE customer_id=? ORDER BY id DESC LIMIT ?", (customer_id,limit)).fetchall()

    def request_assistance(self, customer_id, message="Customer requested staff assistance"):
        with self.connect() as c: c.execute("INSERT INTO assistance(customer_id,message,created_at) VALUES(?,?,?)", (customer_id,message,self.now()))

