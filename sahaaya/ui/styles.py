STYLE = """
QWidget { background:#0c1010; color:#effff9; font-family:'Segoe UI'; font-size:16px; }
QLabel#title { color:#55ffc0; font-size:25px; font-weight:700; }
QLabel#status { color:#70e9df; font-size:17px; font-weight:600; padding:6px 10px; }
QPushButton { background:#142521; color:#f2fff9; border:1px solid #35dca2; border-radius:7px; padding:8px 14px; min-height:28px; font-size:16px; font-weight:600; }
QPushButton:hover { background:#205344; }
QPushButton:pressed { background:#0d1815; padding-top:9px; }
QPushButton:focus { border:2px solid #73ffe4; }
QPushButton:disabled { color:#91a39c; border-color:#475d55; background:#171c1b; }
QPushButton#adminAccess { background:transparent; color:#7ea79a; border:1px solid #36564c; font-size:14px; padding:7px 12px; }
QPushButton#adminAccess:hover { color:#55ffc0; border-color:#55ffc0; }
QPushButton#secondaryAction { background:#171e1d; color:#c7d9d2; border-color:#52675f; }
QPushButton#secondaryAction:hover { background:#202c28; color:#effff9; }
QPushButton#dangerAction { background:#2b1919; color:#ffd4ce; border-color:#b85f57; }
QPushButton#dangerAction:hover { background:#492421; }
QLineEdit, QTextEdit, QListWidget, QTableWidget { background:#171e1d; color:#fff; border:1px solid #55756a; border-radius:6px; padding:7px; selection-background-color:#087e66; }
QLineEdit:focus, QTextEdit:focus { border:2px solid #55e8eb; }
QScrollArea#pageScrollArea { border:0; background:transparent; }
QScrollBar:vertical { background:#101615; width:10px; margin:2px; border-radius:5px; }
QScrollBar::handle:vertical { background:#278f75; min-height:28px; border-radius:5px; }
QScrollBar::handle:vertical:hover { background:#55ffc0; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar:horizontal { height:0; }
QTableWidget { gridline-color:#334942; alternate-background-color:#1c2522; }
QHeaderView::section { background:#17231f; color:#7fffd0; border:0; border-bottom:1px solid #3a6557; padding:8px; font-weight:700; }
QFrame#balancePanel { background:#151f1c; border:1px solid #35a985; border-radius:9px; }
QFrame#balancePanel QLabel { background:transparent; }
QLabel#balanceAmount { color:#7fffd0; font-size:26px; font-weight:700; padding:5px; }
QFrame#scannerPanel { background:#151c1b; border:1px solid #245a4a; border-radius:10px; }
QProgressBar { background:#121917; border:1px solid #42695c; border-radius:5px; color:#effff9; text-align:center; min-height:18px; }
QProgressBar::chunk { background:#22b987; border-radius:4px; }
QLabel#stageTitle { color:#b8d8ce; font-size:13px; font-weight:700; background:transparent; }
QLabel#stageNumber { color:#647b73; font-size:17px; font-weight:700; background:transparent; }
QLabel#stageSuccess, QLabel#stageNumberSuccess { color:#55ffc0; font-size:13px; font-weight:700; background:transparent; }
QLabel#stageProcessing, QLabel#stageNumberProcessing { color:#55e8eb; font-size:13px; font-weight:700; background:transparent; }
QLabel#stageFailure, QLabel#stageNumberFailure { color:#ff7777; font-size:13px; font-weight:700; background:transparent; }
QLabel#stagePending, QLabel#stageNumberPending { color:#84948e; font-size:13px; background:transparent; }
QLabel#accessGranted { color:#55ffc0; font-size:42px; font-weight:800; padding:18px; }
QLabel#accessDenied { color:#ff7777; font-size:42px; font-weight:800; padding:18px; }
QLabel#accessCustomerName { color:#effff9; font-size:32px; font-weight:700; padding:10px; }
QLabel#accessResultDetail { color:#e1eee9; font-size:20px; padding:12px; }
QMessageBox { background:#101414; }
""".replace("thirty", "30")
