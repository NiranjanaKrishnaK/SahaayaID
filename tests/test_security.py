import pytest
from sahaaya.database import Database
from sahaaya.admin import AdminAuth
from sahaaya.security import hash_password, verify_password


def test_password_hash_and_verify():
    salt,digest=hash_password("correct horse battery")
    assert verify_password("correct horse battery",salt,digest)
    assert not verify_password("wrong password",salt,digest)
    with pytest.raises(ValueError): hash_password("short")


def test_admin_lockout(tmp_path):
    auth=AdminAuth(Database(tmp_path/"db.sqlite3"),max_attempts=2,lock_seconds=60)
    auth.setup("admin","a-long-demo-password")
    assert not auth.login("admin","wrong")
    assert not auth.login("admin","wrong")
    with pytest.raises(PermissionError): auth.login("admin","a-long-demo-password")

