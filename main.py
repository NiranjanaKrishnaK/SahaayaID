"""Launch SAHAAYA ID. Camera and face models run locally on CPU."""
import sys
from PySide6.QtWidgets import QApplication, QMessageBox

from config import CAMERA_INDEX, DB_PATH, FACE_THRESHOLD, KEY_PATH
from sahaaya.database import Database
from sahaaya.face_engine import FaceEngine
from sahaaya.security import load_or_create_key
from sahaaya.ui.application import run_ui


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        db = Database(DB_PATH)
        key = load_or_create_key(KEY_PATH)
        engine = FaceEngine(device="cpu")
    except Exception as exc:
        QMessageBox.critical(None, "SAHAAYA ID could not start", str(exc))
        print(f"SAHAAYA ID could not start: {exc}", file=sys.stderr)
        return 1
    return run_ui(db, key, engine, FACE_THRESHOLD, CAMERA_INDEX)


if __name__ == "__main__":
    raise SystemExit(main())

