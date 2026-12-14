# SAHAAYA ID

SAHAAYA ID is an offline, local desktop demonstration of an accessible assisted-banking kiosk. Administrator-managed customer profiles use encrypted face embeddings for identity matching, followed by a basic interactive liveness challenge. Banking actions affect only a dummy SQLite balance; no real bank credentials or services are used.

## Features

- Administrator first-run setup, PBKDF2-HMAC-SHA256 password hashes, and a temporary login lockout.
- Customer enrollment restricted to the authenticated administrator, with multiple aligned face samples.
- CPU-only MTCNN detection/alignment and FaceNet InceptionResnetV1 VGGFace2 embeddings (512 dimensions).
- AES-GCM authenticated encryption for stored embeddings, using a local 256-bit key.
- Cosine similarity matching with a configurable threshold; unmatched customers are rejected.
- MediaPipe Face Mesh blink/head-turn challenge, separated from the identity decision.
- Local demo balance, transaction history, withdrawal, and saved staff assistance requests.
- Large controls, high contrast, and a live camera preview.

## Technology and structure

Python 3.12, PySide6, OpenCV, MTCNN/FaceNet through `facenet-pytorch`, CPU PyTorch, MediaPipe, NumPy, SQLite, Cryptography, and pytest. `sahaaya/database.py` handles persistence; `security.py` handles password and biometric cryptography; `face_engine.py`, `recognition.py`, `liveness.py`, and `camera_worker.py` handle the vision pipeline; `ui/application.py` contains the desktop workflows.

## Setup and launch

Use the existing Python 3.12 virtual environment. Install the listed packages only if they are missing from that environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

The FaceNet checkpoint is required before launch. Place the pretrained VGGFace2 checkpoint named `20180402-114759-vggface2.pt` or `facenet-vggface2.pt` in `models/checkpoints/`. The loader also checks PyTorch's standard user checkpoint cache. The application will not download weights at runtime. MTCNN uses the `facenet-pytorch` package's bundled detector weights.

The customer-facing welcome scanner opens first and starts the webcam automatically. Use **ADMIN ACCESS** to create the first administrator account or sign in on later launches. Only an authenticated administrator can enroll customers. Administrators enter the customer's ID and name, then open enrollment. Its webcam starts automatically; MTCNN and the live face mesh guide automatic capture of 22 clear, stable, distinct samples. The customer should follow the head-position prompts. FaceNet embeddings are generated automatically, and the administrator reviews the details and presses **Save enrollment**. Captured photographs are not stored. The similarity threshold is `FACE_THRESHOLD` in `config.py`.

At the welcome scanner, look at the camera. Recognition runs continuously; an unknown identity is denied and directed to bank staff. A known match starts the randomized liveness challenge, which the customer must complete before the dashboard opens. **Restart camera** is available as a recovery control. Allow Windows camera access and close other apps that may hold the camera. Leaving enrollment or the kiosk, logging out, or closing the application stops the camera worker.

## Tests

Run the webcam-independent tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Data and limitations

Local database and key files are stored under `data/`, which is git-ignored. The biometric key is restricted to the current Windows account with `icacls` where available; back up the key and database together if records must be retained. Losing the key makes encrypted embeddings unreadable. Do not copy either file to shared storage.

The blink/head-turn checks are a basic academic challenge-response demonstration, not certified anti-spoofing. They are not guaranteed to defeat photographs, videos, masks, or sophisticated attacks. Camera/model quality, lighting, and threshold choices affect matching. This is a banking simulation for coursework and is not a production identity, accessibility, or banking security system.

