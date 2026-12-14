"""Local configuration for SAHAAYA ID."""
from pathlib import Path

APP_NAME = "SAHAAYA ID"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MODEL_DIR = BASE_DIR / "models" / "checkpoints"
DB_PATH = DATA_DIR / "sahaaya.sqlite3"
KEY_PATH = DATA_DIR / ".biometric.key"
FACE_THRESHOLD = 0.72
SAMPLE_COUNT = 22
CAMERA_INDEX = 0

