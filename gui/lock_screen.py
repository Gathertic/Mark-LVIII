"""gui/lock_screen.py — minimal cover + PIN fallback; HUD lives elsewhere.

Rajkumar asked for the old premium Qt lock UI to be removed ("pahale wala
hata dena"). The face-auth visual is now src/face_auth_hud.py (OpenCV HUD,
same design/state machine as src/face-auth-hud.html), launched here while
core/inputlock is held. This widget only covers the Jarvis window, keeps
siblings disabled, and offers the PIN way back in. Backend is unchanged:
plugins/face_lock.py enrolls/verifies and reports real state + frames
through core/inputlock; the HUD displays exactly that, nothing simulated.
"""
from __future__ import annotations

import threading

from core.qt.QtCore import QEvent, QObject, Qt, QTimer, Signal
from core.qt.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from core import inputlock


class _Bridge(QObject):
    show = Signal(object)
    hide = Signal()
    frame = Signal(bytes)


class LockScreen(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("LockScreen")
        self.hide()
        self._state: dict = {}
        self._disabled: list = []
        self._frame = None
        self._hud_stop = threading.Event()
        self._hud_thread: threading.Thread | None = None
        self.setStyleSheet("background:#020914;color:#dff7ff;")

        lay = QVBoxLayout(self)
        lay.addStretch(1)
        self._title = QLabel("FACE AUTHENTICATION", self)
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title.setStyleSheet(
            "font-size:22px;font-weight:800;letter-spacing:4px;"
            "color:#6ff3ff;background:transparent;")
        lay.addWidget(self._title)
        self._line = QLabel("Looking for the owner's face...", self)
        self._line.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._line.setStyleSheet("background:transparent;color:#8fb8cc;")
        lay.addWidget(self._line)
        row = QHBoxLayout()
        row.addStretch(1)
        self._other = QPushButton("Unlock another way", self)
        self._other.clicked.connect(self._open_key)
        row.addWidget(self._other)
        row.addStretch(1)
        lay.addLayout(row)
        key_row = QHBoxLayout()
        key_row.addStretch(1)
        self._key = QLineEdit(self)
        self._key.setEchoMode(QLineEdit.EchoMode.Password)
        self._key.setPlaceholderText("Unlock PIN")
        self._key.returnPressed.connect(self._try_key)
        key_row.addWidget(self._key)
        btn = QPushButton("Unlock", self)
        btn.clicked.connect(self._try_key)
        key_row.addWidget(btn)
        key_row.addStretch(1)
        self._key_row_widget = QWidget(self)
        self._key_row_widget.setLayout(key_row)
        self._key_row_widget.hide()
        lay.addWidget(self._key_row_widget)
        self._key_msg = QLabel("", self)
        self._key_msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._key_msg.hide()
        lay.addWidget(self._key_msg)
        lay.addStretch(1)

        self._bridge = _Bridge(self)
        self._bridge.show.connect(self._on_show)
        self._bridge.hide.connect(self._on_hide)
        self._bridge.frame.connect(self._on_frame)
        self._raiser = QTimer(self)
        self._raiser.timeout.connect(self._keep_on_top)
        parent.installEventFilter(self)
        inputlock.bind_screen(self._bridge.show.emit, self._bridge.hide.emit,
                              self._bridge.frame.emit)

    # ── HUD (src/face_auth_hud.py) ───────────────────────────────────────
    def _hud_state(self) -> dict:
        values = self._state.get("values") or {}
        stage = str(values.get("stage") or "")
        tone = self._state.get("tone") or "idle"
        if stage == "verified" or tone == "ok":
            state = "AUTHENTICATED"
        elif stage == "failed" or tone == "bad":
            state = "FAILED"
        elif stage == "verifying":
            state = "LIVENESS"
        elif self._frame is not None:
            state = "DETECTING"
        else:
            state = "INITIALIZING"
        progress = values.get("progress")
        return {"state": state,
                "progress": int(progress) if str(progress).isdigit()
                else None,
                "line": str(self._state.get("line") or "")}

    def _start_hud(self) -> None:
        if self._hud_thread is not None and self._hud_thread.is_alive():
            return
        self._hud_stop.clear()

        def work():
            try:
                from src.face_auth_hud import run_hud
                run_hud(get_state=self._hud_state,
                        get_frame=lambda: self._frame,
                        stop_event=self._hud_stop)
            except Exception as e:  # HUD must never break the lock itself
                print(f"[Lock] HUD unavailable: {type(e).__name__}: {e}")

        self._hud_thread = threading.Thread(target=work, daemon=True,
                                            name="face-auth-hud")
        self._hud_thread.start()

    # ── what the holder sends ────────────────────────────────────────────
    def _on_show(self, state: dict) -> None:
        self._state = dict(state or {})
        title = str(self._state.get("title") or "").upper()
        self._title.setText(title if title and title != "LOCKED"
                            else "FACE AUTHENTICATION")
        self._line.setText(str(self._state.get("line") or ""))
        locked = bool(self._state.get("fallback"))
        self._other.setVisible(locked
                               and not self._key_row_widget.isVisible())
        if not locked:
            self._key_row_widget.hide()
            self._key_msg.hide()
        if not self.isVisible():
            self._cover()
        self._start_hud()

    def _on_frame(self, data: bytes) -> None:
        try:
            import cv2
            import numpy as np
            img = cv2.imdecode(np.frombuffer(data, np.uint8),
                               cv2.IMREAD_COLOR)
            if img is not None:
                self._frame = img
        except Exception:
            pass

    def _on_hide(self) -> None:
        self._hud_stop.set()
        self._raiser.stop()
        self.hide()
        self._key.clear()
        self._key_row_widget.hide()
        self._key_msg.hide()
        self._frame = None
        for w in self._disabled:
            try:
                w.setEnabled(True)
            except RuntimeError:
                pass
        self._disabled = []

    # ── covering the window ──────────────────────────────────────────────
    def _cover(self) -> None:
        parent = self.parentWidget()
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self._disable_rest()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self._raiser.start(400)

    def _disable_rest(self) -> None:
        parent = self.parentWidget()
        for w in parent.findChildren(
                QWidget,
                options=Qt.FindChildOption.FindDirectChildrenOnly):
            if w is not self and w.isEnabled():
                w.setEnabled(False)
                self._disabled.append(w)

    def _keep_on_top(self) -> None:
        self.raise_()
        self._disable_rest()

    def eventFilter(self, obj, event):
        if (obj is self.parentWidget()
                and event.type() == QEvent.Type.Resize
                and self.isVisible()):
            self.setGeometry(obj.rect())
        return super().eventFilter(obj, event)

    # ── the way back in ──────────────────────────────────────────────────
    def _open_key(self) -> None:
        if not self._state.get("fallback"):
            return
        self._other.hide()
        self._key_row_widget.show()
        self._key.setFocus()

    def _try_key(self) -> None:
        typed = self._key.text()
        self._key.clear()
        if not typed.strip():
            return
        ok, wait = inputlock.unlock_with_licence(typed)
        if ok:
            return
        self._key_msg.setText(
            f"Wait {wait} seconds and try again." if wait
            else "That PIN does not match.")
        self._key_msg.show()

    def keyPressEvent(self, e):
        e.accept()
