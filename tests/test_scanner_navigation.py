import os

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from PySide6.QtWidgets import QApplication, QScrollArea, QTableWidget, QLabel
from sahaaya.database import Database
from sahaaya.ui.application import Window


_app=None


def test_customer_welcome_and_separate_first_admin_setup(tmp_path):
    global _app
    _app=QApplication.instance() or QApplication([])
    window=Window(Database(tmp_path/"scanner.sqlite3"),b"k"*32,object(),0.72,0)
    assert window.centralWidget() is not None
    window.show_admin_access()
    assert hasattr(window,"pw2")
    assert window.centralWidget().findChild(QScrollArea) is not None
    window.show_kiosk()
    assert window.centralWidget().findChild(QScrollArea) is None
    window.start_camera=lambda mode: None
    window.show()
    window.resize(800,600)
    _app.processEvents()
    assert window.preview.minimumWidth()<=420
    window.close()


def test_customer_dashboard_requires_authorized_match(tmp_path):
    global _app
    _app=QApplication.instance() or QApplication([])
    window=Window(Database(tmp_path/"scanner.sqlite3"),b"k"*32,object(),0.72,0)
    window.match_id="C1"; window.access_authorized=False
    window.open_customer("C1")
    assert window.customer_id is None
    window.close()


def test_small_enrollment_screen_keeps_controls_scroll_reachable(tmp_path):
    global _app
    _app=QApplication.instance() or QApplication([])
    window=Window(Database(tmp_path/"scanner.sqlite3"),b"k"*32,object(),0.72,0)
    window.resize(800,600); window.admin=True; window.show_enroll()
    assert window.centralWidget().findChild(QScrollArea) is not None
    assert window.preview.minimumWidth()<=700
    window.close()


def test_customer_balance_and_transaction_rows_use_inr(tmp_path):
    global _app
    _app=QApplication.instance() or QApplication([])
    db=Database(tmp_path/"scanner.sqlite3")
    db.add_customer("C1","Demo Customer","",[])
    db.withdraw("C1",12345)
    window=Window(db,b"k"*32,object(),0.72,0)
    window.customer_id="C1"; window.show_customer()
    amounts=window.centralWidget().findChildren(QLabel)
    assert any(label.text()=="₹4,876.55" for label in amounts)
    window.show_transactions()
    table=window.centralWidget().findChild(QTableWidget)
    assert table is not None and table.rowCount()==1
    assert table.item(0,2).text()=="DEBIT"
    assert table.item(0,3).text()=="₹123.45"
    assert table.item(0,4).text()=="COMPLETED · SIMULATED"
    window.close()
