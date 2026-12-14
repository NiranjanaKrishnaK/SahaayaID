"""Small domain facade for the simulated local account functions."""

class Banking:
    def __init__(self, db): self.db=db
    def balance(self, customer_id): return self.db.balance(customer_id)
    def withdraw(self, customer_id, amount_cents): return self.db.withdraw(customer_id, amount_cents)
    def transactions(self, customer_id): return self.db.transactions(customer_id)
    def request_assistance(self, customer_id, message="Please send a staff member"): return self.db.request_assistance(customer_id,message)

