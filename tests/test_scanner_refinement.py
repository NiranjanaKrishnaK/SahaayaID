import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from sahaaya.database import Database
from sahaaya.ui.application import Window


_app = None


def test_face_track_continuity_rejects_background_jump():
    assert Window._boxes_contiguous((100, 100, 220, 220), (108, 104, 228, 224))
    assert not Window._boxes_contiguous((100, 100, 220, 220), (320, 100, 440, 220))
    assert not Window._boxes_contiguous(None, (100, 100, 220, 220))


def test_identity_candidate_requires_three_contiguous_matches():
    cid, box, count, ready = Window._candidate_progress(None, None, 0, "C1", (100, 100, 220, 220))
    assert (cid, count, ready) == ("C1", 1, False)
    cid, box, count, ready = Window._candidate_progress(cid, box, count, "C1", (105, 102, 225, 222))
    assert count == 2 and not ready
    cid, box, count, ready = Window._candidate_progress(cid, box, count, "C1", (110, 105, 230, 225))
    assert count == 3 and ready
    _, _, count, ready = Window._candidate_progress(cid, box, count, "C2", (110, 105, 230, 225))
    assert count == 1 and not ready


def test_selected_identity_is_paused_or_cancelled_safely():
    event = Window._selected_face_event
    assert event(2, None, "C1") == "multiple"
    assert event(0, None, "C1") == "temporarily-lost"
    assert event(1, None, "C1") == "temporarily-lost"
    assert event(1, "C2", "C1") == "different-person"
    assert event(1, "C1", "C1") == "same-person"


def test_grant_screen_names_matched_customer_and_waits_for_continue(tmp_path):
    global _app
    _app = QApplication.instance() or QApplication([])
    db = Database(tmp_path / "scanner.sqlite3")
    db.add_customer("C1", "Asha Rao", "", [])
    window = Window(db, b"k" * 32, object(), 0.72, 0)
    window.match_id = "C1"
    window.access_authorized = True
    window.show_access_result(True, "C1", "Identity and physical presence verified.")
    labels = window.centralWidget().findChildren(QLabel)
    assert any(label.text() == "ACCESS GRANTED" for label in labels)
    assert any(label.text() == "Asha Rao" for label in labels)
    assert window.result_deadline is not None
    assert window.customer_id is None
    action = window.centralWidget().findChild(QPushButton)
    assert action is not None and action.text() == "CONTINUE"
    window.close()


def test_denial_screen_hides_name_and_retry_restarts_cleanly(tmp_path):
    global _app
    _app = QApplication.instance() or QApplication([])
    window = Window(Database(tmp_path / "scanner.sqlite3"), b"k" * 32, object(), 0.72, 0)
    window.start_camera = lambda mode: None
    window.show_access_result(False, "", "Identity not verified.")
    labels = window.centralWidget().findChildren(QLabel)
    assert any(label.text() == "ACCESS DENIED" for label in labels)
    assert not any(label.text() == "Asha Rao" for label in labels)
    action = window.centralWidget().findChild(QPushButton)
    assert action is not None and action.text() == "TRY AGAIN"
    action.click()
    assert window.result_deadline is None
    window.close()
