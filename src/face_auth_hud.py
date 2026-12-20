"""src/face_auth_hud.py — JARVIS Optical Face Authentication HUD (OpenCV).

Standalone:  python src/face_auth_hud.py
Integrated:  gui/lock_screen.py launches run_hud() while Face Lock holds
             the input lock; backend state/frames come from
             plugins/face_lock.py via core/inputlock. No fake success:
             AUTHENTICATED only when the backend reports it (or, in the
             standalone demo, when you press the test keys yourself).

Keys: 1 IDLE · 2 DETECTING · 3 LIVENESS · 4 AUTHENTICATED · 5 FAILED
      6 INITIALIZING · Space run sequence · q quit
No external assets. Live webcam when available, simulated mesh fallback.
"""
from __future__ import annotations

import math
import time

import cv2
import numpy as np

W, H = 1280, 720
BG = (24, 10, 2)          # BGR dark navy
CYAN = (255, 215, 25)
CYAN2 = (255, 243, 111)
DIM = (163, 135, 95)
GREEN = (154, 244, 37)
RED = (87, 59, 255)
AMBER = (46, 176, 255)
WHITE = (255, 247, 223)
FONT = cv2.FONT_HERSHEY_SIMPLEX

STATES = {
    "INITIALIZING": ("INITIALIZING", "Optical sensors coming online", 0, CYAN),
    "IDLE": ("READY", "Awaiting face in frame", 0, CYAN),
    "DETECTING": ("SCANNING", "Analyzing facial features", 42, CYAN),
    "LIVENESS": ("LIVENESS CHECK", "Confirming a live subject", 74, CYAN),
    "AUTHENTICATED": ("IDENTITY VERIFIED", "Welcome back, Rajkumar", 100, GREEN),
    "FAILED": ("ACCESS DENIED", "Identity could not be verified", 0, RED),
}
KEYMAP = {ord("1"): "IDLE", ord("2"): "DETECTING", ord("3"): "LIVENESS",
          ord("4"): "AUTHENTICATED", ord("5"): "FAILED",
          ord("6"): "INITIALIZING"}
SEQUENCE = ["INITIALIZING", "IDLE", "DETECTING", "LIVENESS",
            "AUTHENTICATED"]


def _text(img, s, xy, scale=0.6, color=WHITE, thick=1):
    cv2.putText(img, s, xy, FONT, scale, color, thick, cv2.LINE_AA)


def _panel(img, x1, y1, x2, y2):
    cv2.rectangle(img, (x1, y1), (x2, y2), (43, 24, 4), -1)
    cv2.rectangle(img, (x1, y1), (x2, y2), CYAN, 1)


def _brackets(img, cx, cy, r, t, color):
    """Staggered corner brackets: each corner eases in with its own delay."""
    corners = [(-1, -1), (1, -1), (-1, 1), (1, 1)]
    for i, (dx, dy) in enumerate(corners):
        p = min(1.0, max(0.0, (t - i * 0.16) / 0.55))
        ease = 1 - (1 - p) ** 3
        off = int((1 - ease) * 46)
        x, y = cx + dx * (r + 34 + off), cy + dy * (r + 34 + off)
        n = 52
        cv2.line(img, (x, y), (x - dx * n, y), color, 3, cv2.LINE_AA)
        cv2.line(img, (x, y), (x, y - dy * n), color, 3, cv2.LINE_AA)


def _sim_face(img, cx, cy, r, t):
    """Simulated tracking mesh (demo fallback, labelled on screen)."""
    sway, bob = math.sin(t / 1.4) * 9, math.cos(t / 1.7) * 6
    pts = []
    for row in range(7):
        for col in range(9):
            a = (col / 8 - 0.5) * 1.9
            pts.append((int(cx + math.sin(a) * (r * 0.52 - row * 3)
                            + sway * (1 - row / 9)),
                        int(cy - r * 0.62 + row * r * 0.2 + bob
                            + math.cos(a) * 14)))
    for row in range(7):
        for col in range(8):
            cv2.line(img, pts[row * 9 + col], pts[row * 9 + col + 1],
                     (120, 110, 20), 1, cv2.LINE_AA)
    for col in range(9):
        for row in range(6):
            cv2.line(img, pts[row * 9 + col], pts[(row + 1) * 9 + col],
                     (120, 110, 20), 1, cv2.LINE_AA)
    for p in pts:
        cv2.circle(img, p, 2, CYAN2, -1, cv2.LINE_AA)
    cv2.ellipse(img, (int(cx + sway * 0.6), int(cy + bob)),
                (int(r * 0.58), int(r * 0.74)), 0, 0, 360, CYAN2, 2,
                cv2.LINE_AA)
    _text(img, "DEMO TRACKING", (cx - r + 18, cy - r + 34), 0.55, CYAN2, 2)


def _draw(frame, state, t, started, progress=None, line=""):
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = BG
    for x in range(0, W, 56):
        cv2.line(img, (x, 0), (x, H), (38, 26, 8), 1)
    for y in range(0, H, 56):
        cv2.line(img, (0, y), (W, y), (38, 26, 8), 1)
    title, sub, pct, color = STATES[state]
    if progress is not None:
        pct = max(0, min(100, int(progress)))
    if line:
        sub = line[:64]
    # header
    _panel(img, 18, 14, W - 18, 88)
    _text(img, "J.A.R.V.I.S.", (44, 52), 0.95, WHITE, 2)
    _text(img, "Advanced Personal AI Assistant", (44, 76), 0.5, DIM)
    _text(img, "FACE AUTHENTICATION", (W // 2 - 168, 50), 0.82, WHITE, 2)
    _text(img, "Biometric Security System", (W // 2 - 118, 74), 0.5, DIM)
    _text(img, "System Online", (W - 238, 48), 0.6, GREEN, 2)
    _text(img, time.strftime("%d %b %Y  %I:%M:%S %p"), (W - 300, 74),
          0.55, DIM)
    # left checklist
    _panel(img, 18, 104, 268, H - 84)
    _text(img, "IDENTITY VERIFICATION", (38, 140), 0.55, CYAN2, 2)
    steps = [("Camera Ready", state != "INITIALIZING"),
             ("Face Detected", state in ("DETECTING", "LIVENESS",
                                         "AUTHENTICATED")),
             ("Liveness Check", state in ("LIVENESS", "AUTHENTICATED")),
             ("Verifying Identity", state == "AUTHENTICATED")]
    for i, (label, done) in enumerate(steps):
        y = 196 + i * 44
        cv2.circle(img, (52, y - 6), 11, GREEN if done else DIM, 2)
        if done:
            _text(img, "v", (47, y), 0.55, GREEN, 2)
        _text(img, label, (76, y), 0.58, WHITE if done else DIM)
    for i in range(24):  # waveform
        h = int(8 + 20 * abs(math.sin(t * 3 + i * 0.55)))
        cv2.line(img, (44 + i * 8, 430 - h), (44 + i * 8, 430 + h),
                 CYAN, 2)
    _text(img, "Please look directly", (38, 492), 0.55, DIM)
    _text(img, "at the camera.", (38, 518), 0.55, DIM)
    # centre orb
    cx, cy, r = W // 2, 372, 218
    if frame is not None:
        crop = cv2.resize(frame, (r * 2, r * 2))
        mask = np.zeros((r * 2, r * 2), np.uint8)
        cv2.circle(mask, (r, r), r, 255, -1)
        roi = img[cy - r:cy + r, cx - r:cx + r]
        roi[mask > 0] = crop[mask > 0]
    else:
        cv2.circle(img, (cx, cy), r, (38, 22, 6), -1)
        _sim_face(img, cx, cy, r, t)
    cv2.ellipse(img, (cx, cy), (int(r * 0.48), int(r * 0.64)), 0, 0, 360,
                CYAN2, 1, cv2.LINE_AA)
    for i, (rad, speed, col, thick) in enumerate(
            [(r + 14, 42, color, 3), (r + 30, -24, CYAN, 1),
             (r + 48, 18, AMBER, 5)]):
        start = (t * speed) % 360
        cv2.ellipse(img, (cx, cy), (rad, rad), 0, start, start + 118,
                    col, thick, cv2.LINE_AA)
        cv2.ellipse(img, (cx, cy), (rad, rad), 0, start + 180,
                    start + 252, col, thick, cv2.LINE_AA)
    if state in ("DETECTING", "LIVENESS"):
        # volumetric scan sweep: soft band + bright laser edge
        phase = (t % 2.4) / 2.4
        sy = int(cy - r + phase * 2 * r)
        for k in range(46):
            y = sy - k
            if cy - r < y < cy + r:
                half = int(math.sqrt(max(0, r * r - (y - cy) ** 2)))
                a = int(70 * (1 - k / 46))
                overlay = img.copy()
                cv2.line(overlay, (cx - half, y), (cx + half, y),
                         CYAN, 1)
                cv2.addWeighted(overlay, a / 255.0, img, 1 - a / 255.0,
                                0, img)
        half = int(math.sqrt(max(0, r * r - (sy - cy) ** 2)))
        cv2.line(img, (cx - half, sy), (cx + half, sy), CYAN2, 2,
                 cv2.LINE_AA)
    _brackets(img, cx, cy, r, t - started, color)
    cv2.circle(img, (cx - 190, cy + r + 42), 38, color, 3, cv2.LINE_AA)
    _text(img, f"{pct}%", (cx - 214, cy + r + 50), 0.75, WHITE, 2)
    _text(img, title, (cx - 128, cy + r + 38), 0.85, color, 2)
    _text(img, sub, (cx - 128, cy + r + 64), 0.55, DIM)
    # right panel
    _panel(img, W - 338, 104, W - 18, H - 84)
    _text(img, "USER IDENTIFIED", (W - 312, 140), 0.6, CYAN2, 2)
    _text(img, "Rajkumar Yadav", (W - 312, 182), 0.85, WHITE, 2)
    _text(img, "Security Level", (W - 312, 226), 0.58, DIM)
    _text(img, "ULTRA", (W - 150, 226), 0.65, GREEN, 2)
    for i, s in enumerate(["Full Access", "System Control",
                           "Personal Data"]):
        _text(img, "v  " + s, (W - 312, 272 + i * 36), 0.62, WHITE)
    verdict = {"AUTHENTICATED": ("IDENTITY VERIFIED", GREEN),
               "FAILED": ("ACCESS DENIED", RED)}.get(
                   state, (title, DIM))
    cv2.rectangle(img, (W - 312, 404), (W - 44, 500), verdict[1], 2)
    _text(img, verdict[0], (W - 292, 448), 0.78, verdict[1], 2)
    _text(img, "Welcome back, Rajkumar!" if state == "AUTHENTICATED"
          else "JARVIS is standing by.", (W - 292, 478), 0.55, DIM)
    _text(img, "Device : This Device", (W - 312, 548), 0.55, DIM)
    _text(img, f"State  : {state}", (W - 312, 578), 0.55, DIM)
    # bottom telemetry bar
    _panel(img, 18, H - 68, W - 18, H - 14)
    _text(img, '"Access Granted. You are the one."', (40, H - 34), 0.55,
          CYAN2)
    _text(img, "J.A.R.V.I.S. SECURITY PROTOCOLS - ACTIVE",
          (W // 2 - 230, H - 34), 0.55, DIM)
    _text(img, "Keys 1-6 states  Space sequence  q quit",
          (W - 430, H - 34), 0.52, DIM)
    return img


def run_hud(get_state=None, get_frame=None, stop_event=None,
            window="JARVIS // Optical Face Authentication"):
    """Run the HUD. Integrated mode passes backend callbacks; standalone
    mode opens the webcam (simulated mesh if no camera) with test keys."""
    cap = None
    if get_frame is None:
        for idx in (0, 1, 2):
            c = cv2.VideoCapture(idx)
            if c.isOpened() and c.read()[0]:
                cap = c
                break
            c.release()
    state, seq_at, seq_i = "INITIALIZING", None, 0
    started = last = time.monotonic()
    try:
        while stop_event is None or not stop_event.is_set():
            now = time.monotonic()
            dt = min(0.05, now - last)
            last = now
            frame, progress, line = None, None, ""
            if get_frame is not None:
                frame = get_frame()
            elif cap is not None:
                ok, f = cap.read()
                frame = cv2.flip(f, 1) if ok else None
            if get_state is not None:
                info = get_state() or {}
                state = info.get("state", state)
                progress, line = info.get("progress"), info.get("line", "")
            if seq_at is not None and now - seq_at > 1.15:
                seq_i += 1
                if seq_i >= len(SEQUENCE):
                    seq_at = None
                else:
                    state, seq_at = SEQUENCE[seq_i], now
            img = _draw(frame, state, now - started, 0.0, progress, line)
            cv2.imshow(window, img)
            key = cv2.waitKeyEx(max(1, int(dt * 1000))) & 0xFF
            if key in (ord("q"), 27):
                break
            if get_state is None:      # test keys: standalone/demo only
                if key in KEYMAP:
                    state, seq_at = KEYMAP[key], None
                elif key == ord(" "):
                    seq_i, seq_at, state = 0, now, SEQUENCE[0]
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        if cap is not None:
            cap.release()
        cv2.destroyWindow(window)


if __name__ == "__main__":
    run_hud()
