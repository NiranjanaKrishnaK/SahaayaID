import pytest
from sahaaya.database import Database


def test_balance_withdrawal_transactions_assistance(tmp_path):
    db=Database(tmp_path/"db.sqlite3")
    db.add_customer("K1","Demo User","",[])
    assert db.balance("K1")==500000
    assert db.withdraw("K1",12500)==487500
    assert len(db.transactions("K1"))==1
    with pytest.raises(ValueError): db.withdraw("K1",600000)
    with pytest.raises(ValueError): db.withdraw("K1",0)
    db.request_assistance("K1")
    with db.connect() as c: assert c.execute("SELECT count(*) FROM assistance").fetchone()[0]==1

