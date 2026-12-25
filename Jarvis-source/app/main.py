"""Jarvis: the window."""
import ctypes, os, re, sys, time, traceback, webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import engine as E
E.DATA.mkdir(parents=True, exist_ok=True)
if "JARVIS_CONSOLE" not in os.environ:                                   # a windowed program has no console: keep a small log instead
    LOG = E.DATA / "jarvis.log"
    if LOG.exists() and LOG.stat().st_size > 500_000: LOG.unlink()
    sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
from PySide6.QtCore import QLockFile, QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPolygonF, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QSystemTrayIcon, QTextEdit, QVBoxLayout, QWidget)
from stage import Stage, load_stl
from voice import Voice, split_wake

HERE = Path(__file__).resolve().parent
STYLE = """
*{color:#e6efec;font-size:15px} QWidget#root,QDialog{background:#0b1110} QToolTip{background:#101917;border:1px solid #25332f}
QFrame#side{border:0} QFrame#line{background:#25332f} QLabel#dim,QCheckBox#dim{color:#8aa09a} QLabel#small{color:#8aa09a;font-size:13px} QLabel#good{color:#c9f266} QLabel#bad{color:#ff8a5c}
QLabel#h1{font-size:26px;font-weight:600} QLabel#h2{font-size:22px;font-weight:600} QLabel#head{color:#8aa09a;font-size:14px;padding-top:16px} QLabel#say{font-size:21px}
QPushButton{background:transparent;border:1px solid #25332f;border-radius:6px;padding:8px 14px} QPushButton:hover{border-color:#8aa09a} QPushButton:focus{border-color:#c9f266} QPushButton:disabled{color:#5d6f6a}
QPushButton:checked,QPushButton#go{background:#c9f266;color:#10160a;border-color:#c9f266} QPushButton#go:disabled{background:#4c5a2f;border-color:#4c5a2f} QPushButton#warn{background:#ff8a5c;color:#1c0d06;border-color:#ff8a5c}
QPushButton#news{border:0;padding:3px 0;text-align:left;font-size:14px} QPushButton#news:hover{color:#c9f266}
QLineEdit,QPlainTextEdit,QComboBox{background:#101917;border:1px solid #25332f;border-radius:6px;padding:8px 10px;selection-background-color:#c9f266;selection-color:#10160a}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus{border-color:#c9f266} QComboBox QAbstractItemView{background:#101917;selection-background-color:#25332f}
QTextEdit{background:transparent;border:0} QScrollArea,QScrollArea>QWidget>QWidget{background:transparent;border:0}
QScrollBar:vertical{background:transparent;width:8px} QScrollBar::handle:vertical{background:#25332f;border-radius:4px;min-height:30px} QScrollBar::add-line,QScrollBar::sub-line{height:0} QScrollBar::add-page,QScrollBar::sub-page{background:transparent}
QCheckBox{spacing:10px} QCheckBox::indicator{width:16px;height:16px;border:1px solid #8aa09a;border-radius:4px;background:transparent} QCheckBox::indicator:checked{background:#c9f266;border-color:#c9f266}
QProgressBar{background:#25332f;border:0;border-radius:2px;max-height:4px;min-height:4px} QProgressBar::chunk{background:#c9f266;border-radius:2px}
QSlider::groove:horizontal{background:#25332f;height:4px;border-radius:2px} QSlider::handle:horizontal{background:#c9f266;width:14px;margin:-5px 0;border-radius:7px}
QMenu{background:#101917;border:1px solid #25332f;padding:6px} QMenu::item{padding:7px 26px;border-radius:4px} QMenu::item:selected{background:#25332f} QMenu::separator{height:1px;background:#25332f;margin:5px 8px}
QFrame#ask{background:#101917;border:1px solid #ff8a5c;border-radius:10px} QFrame#ask QPlainTextEdit{background:#0b1110;border:0;font-family:Consolas,monospace;font-size:14px}
"""
def label(text="", name="", wrap=True):
    l = QLabel(); l.setTextFormat(Qt.PlainText); l.setText(text); l.setObjectName(name); l.setWordWrap(wrap); l.setIndent(0); return l     # plain text: nothing from outside can add formatting or links
def button(text, fn=None, name="", check=False):
    b = QPushButton(text); b.setObjectName(name); b.setCheckable(check); b.setCursor(Qt.PointingHandCursor)
    if fn: b.clicked.connect(lambda *_: fn())
    return b
def row(*items, stretch=True):
    h = QHBoxLayout(); h.setSpacing(8)
    for i in items: h.addStretch(1) if i is None else h.addWidget(i)
    if stretch and None not in items: h.addStretch(1)
    return h
def clear(box):
    while box.count():
        w = box.takeAt(0).widget()
        if w: w.hide(); w.deleteLater()
def dark_title(w):
    if E.WIN:
        try: ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(w.winId())), 20, ctypes.byref(ctypes.c_int(1)), 4)
        except Exception: pass

class Later(QObject):
    """Run slow work off the window's thread, then hand the result back to it."""
    back = Signal(object, object, object)
    def __init__(self): super().__init__(); self.pool = ThreadPoolExecutor(4); self.back.connect(self.deliver, Qt.QueuedConnection)
    def deliver(self, cb, res, err): cb(res, err)
    def do(self, fn, cb=lambda r, e: None):
        def job():
            try: r, e = fn(), None
            except (E.ToolError, ValueError) as x: r, e = None, str(x)
            except Exception: traceback.print_exc(); r, e = None, "Something went wrong."
            try: self.back.emit(cb, r, e)
            except RuntimeError: pass                                    # window already closed
        self.pool.submit(job)

class Spark(QWidget):
    def __init__(self, title):
        super().__init__(); self.title, self.vals, self.extra, self.bad = title, [], "", False; self.setFixedHeight(54)
    def push(self, v, extra="", bad=False): self.vals = (self.vals + [v])[-60:]; self.extra, self.bad = extra, bad; self.update()
    def paintEvent(self, _):
        if not self.vals: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height(); p.setPen(QColor("#e6efec"))
        p.drawText(0, 16, self.title); s = f"{self.vals[-1]}%{self.extra}"; p.drawText(w - p.fontMetrics().horizontalAdvance(s), 16, s)
        pts = [QPointF(w - (len(self.vals) - 1 - i) * w / 59, h - 4 - 24 * v / 100) for i, v in enumerate(self.vals)]
        p.setPen(QPen(QColor("#ff8a5c" if self.bad else "#c9f266"), 1.6)); p.drawPolyline(QPolygonF(pts if len(pts) > 1 else [QPointF(w - 4, pts[0].y()), pts[0]]))

class Main(QWidget):
    delta = Signal(int, str); step = Signal(int, str); done = Signal(int, object); moved = Signal()
    def __init__(self, background=False):
        super().__init__(); self.quitting = False; self.setObjectName("root"); self.setWindowTitle(E.cfg()["name"]); self.resize(1320, 820); self.setMinimumSize(960, 600)
        self.later, self.chatter = Later(), ThreadPoolExecutor(1); self.voice = Voice(); self.voice.store = E.DATA; self.voice.choose(E.cfg()["hearing"], E.listen_for()); self.voice.progress.connect(self.on_progress); self.turn = 0; self.busy = False; self.pending = None; self.queued = None
        self.awake = 0; self.streamed = self.buf = ""; self.sentry_on = False; self.warned = {}; self.hot = 0; self.setup = None; self.newskey = None; self.taskkey = None; self.talk = False
        self.build(); v = self.voice
        v.heard.connect(self.heard); v.level.connect(self.on_level); v.speaking.connect(self.on_speaking); v.problem.connect(self.alert); v.talking.connect(self.on_talking); self.delta.connect(self.on_delta); self.step.connect(self.on_step); self.done.connect(self.on_done); self.moved.connect(self.on_moved)
        QShortcut(QKeySequence("Escape"), self, self.escape); QShortcut(QKeySequence("Ctrl+Space"), self, self.mic.click)
        self.clock = QTimer(self); self.clock.timeout.connect(self.poll); self.clock.start(1000); self.poll(); self.later.do(E.warm_up); self.apply()
        hour = time.localtime().tm_hour; who = E.cfg()["user"]; self.hello = f"Good {'morning' if hour < 12 else 'afternoon' if hour < 18 else 'evening'}{', ' + who if who else ''}. All systems online."
        if E.cfg()["setup_done"]:
            self.tray_up()
            if background: self.note(self.hello)
            else: self.answer(self.hello)
            if E.cfg()["listen"]: self.set_listen(True)
        else: self.tray_up(); QTimer.singleShot(300, lambda: self.open_setup(True))
    # ---- living in the background
    def tray_up(self):
        self.tray = QSystemTrayIcon(self.windowIcon() if not self.windowIcon().isNull() else QIcon(str(HERE / "jarvis.ico")), self); m = QMenu(self); m.addAction("Open", self.reveal); self.lact = m.addAction("Listening", lambda: (self.set_listen(self.lact.isChecked()), E.save_config({"listen": self.lact.isChecked()}))); self.lact.setCheckable(True)
        m.addSeparator(); m.addAction("Quit", self.leave); self.tray.setContextMenu(m); self.tray.activated.connect(self.tray_click); self.tray.messageClicked.connect(self.reveal); self.tray.show()
        if E.WIN:
            u = ctypes.windll.user32; self.wm = {u.RegisterWindowMessageW("Jarvis.Show"): self.reveal, u.RegisterWindowMessageW("Jarvis.Quit"): self.leave}; u.RegisterHotKey(ctypes.c_void_p(int(self.winId())), 1, 0x4003, 0x4A)     # Ctrl+Alt+J
    def nativeEvent(self, kind, msg):
        if E.WIN and hasattr(self, "wm"):
            from ctypes import wintypes
            m = wintypes.MSG.from_address(int(msg))
            if m.message == 0x0312: QTimer.singleShot(0, self.reveal if not self.isActiveWindow() else self.close)
            elif m.message in self.wm: QTimer.singleShot(0, self.wm[m.message])
        return False, 0
    def tray_click(self, why):
        if why in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick): self.reveal()
    def reveal(self): self.setWindowState(self.windowState() & ~Qt.WindowMinimized); self.show(); self.raise_(); self.activateWindow()
    def leave(self): self.quitting = True; self.close(); self.quitting and self.shut()
    def away(self): return not self.isVisible() or self.isMinimized()
    # ---- layout
    def build(self):
        g = QGridLayout(self); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(0); g.setColumnStretch(2, 1)
        self.left = QWidget(); self.left.setFixedWidth(270); L = QVBoxLayout(self.left); L.setContentsMargins(22, 20, 22, 20); L.setSpacing(4)
        self.title = label("", "h1"); self.date = label("", "dim"); L.addWidget(self.title); L.addWidget(self.date); self.hearing = label("", "good"); self.hearing.hide(); L.addWidget(self.hearing)
        self.pname, self.pnow = label("", "head"), label(); self.news = QVBoxLayout(); self.news.setSpacing(2); L.addWidget(self.pname); L.addWidget(self.pnow); L.addLayout(self.news)
        L.addWidget(label("System", "head")); self.g = {k: Spark(n) for k, n in (("cpu", "Processor"), ("ram", "Memory"), ("disk", "Disk used"), ("battery", "Battery"))}
        for s in self.g.values(): L.addWidget(s)
        L.addWidget(label("Timers", "head")); self.timers = label("None running"); L.addWidget(self.timers); L.addWidget(label("To do", "head")); self.tasks = QVBoxLayout(); L.addLayout(self.tasks); L.addStretch(1)
        ls = QScrollArea(); ls.setWidget(self.left); ls.setWidgetResizable(True); ls.setFixedWidth(270); ls.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.leftbox = ls; self.left.setMinimumWidth(0); self.left.setMaximumWidth(270)
        mid = QWidget(); M = QVBoxLayout(mid); M.setContentsMargins(24, 18, 24, 22); M.setSpacing(12); self.state = label("Starting", "dim", False)
        self.apart = QSlider(Qt.Horizontal); self.apart.setFixedWidth(120); self.apart.valueChanged.connect(lambda x: setattr(self.stage, "explode", x / 100)); self.apartl = label("Take apart", "dim", False); self.stop = button("Close model", lambda: self.project("core"))
        M.addLayout(row(self.state, None, self.apartl, self.apart, button("Load STL", self.pick_stl), self.stop)); self.stage = Stage(); self.stage.dropped.connect(self.load_model); M.addWidget(self.stage, 1)
        self.line = label("", "say"); self.line.setAlignment(Qt.AlignHCenter | Qt.AlignTop); self.line.setMinimumHeight(64)
        sc = QScrollArea(); sc.setWidget(self.line); sc.setWidgetResizable(True); sc.setFixedHeight(104); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); M.addWidget(sc)
        self.mic = button("Listen", self.toggle_listen, check=True); self.text = QLineEdit(); self.text.returnPressed.connect(self.typed); self.text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); h = row(self.mic, self.text, button("Send", self.typed), stretch=False); h.setStretch(1, 1); M.addLayout(h)
        right = QWidget(); right.setFixedWidth(330); r = QVBoxLayout(right); r.setContentsMargins(20, 18, 16, 18); self.vbtn = button("Voice", self.toggle_voice, check=True)
        r.addLayout(row(self.vbtn, button("Accounts", lambda: self.open_setup(False)), button("Settings", self.open_settings))); self.log = QTextEdit(); self.log.setReadOnly(True); self.log.document().setMaximumBlockCount(600); r.addWidget(self.log, 1)
        line = lambda: (f := QFrame(), f.setObjectName("line"), f.setFixedWidth(1))[0]
        for i, w in enumerate((ls, line(), mid, line(), right)): g.addWidget(w, 0, i)
        self.right = right; self.ask = QFrame(self); self.ask.setObjectName("ask"); a = QVBoxLayout(self.ask); a.setContentsMargins(24, 20, 24, 20); a.setSpacing(12); self.askt = label("", "h2"); self.askb = QPlainTextEdit(); self.askb.setReadOnly(True); self.askb.setMaximumHeight(200); self.askh = label("", "dim")
        self.no, self.yes = button("Don't allow", lambda: self.decide(False)), button("Allow once", lambda: self.decide(True), "warn")
        for w in (self.askt, self.askb, self.askh): a.addWidget(w)
        a.addLayout(row(None, self.no, self.yes)); self.ask.hide(); self.model_buttons()
    def resizeEvent(self, e):
        self.leftbox.setVisible(self.width() >= 1150); self.place_ask()
    def place_ask(self):
        c = self.stage.parentWidget().geometry(); w = min(500, c.width() - 30); self.ask.setFixedWidth(w); self.ask.adjustSize(); self.ask.move(c.x() + (c.width() - w) // 2, c.y() + (c.height() - self.ask.height()) // 2); self.ask.raise_()
    def apply(self):
        c = E.cfg(); self.title.setText(c["name"]); self.setWindowTitle(c["name"]); self.vbtn.setChecked(c["voice"]); self.text.setPlaceholderText(f'Type here, or say "{c["name"]}" and then your request')
    # ---- words on screen
    def note(self, text, kind="it"):
        f = QTextCharFormat(); f.setForeground(QColor({"me": "#8aa09a", "it": "#e6efec", "alert": "#ff8a5c"}[kind])); c = self.log.textCursor(); c.movePosition(QTextCursor.End)
        if not self.log.document().isEmpty(): c.insertBlock()
        b = c.blockFormat(); b.setBottomMargin(12); c.setBlockFormat(b); c.insertText(text.replace("\n", "\u2028"), f); s = self.log.verticalScrollBar(); s.setValue(s.maximum())
    def answer(self, text, kind="it"): self.note(text, kind); self.line.setText(text); self.speak(text)
    def speak(self, text, run=None):
        if E.cfg()["voice"]: self.voice.say(text, run)
        else: self.awake = time.time() + 10
    def alert(self, text):
        self.note(text, "alert"); self.line.setText(text)
        if self.away(): self.tray.showMessage(E.cfg()["name"], text, self.tray.icon(), 8000)
        if not self.busy and not self.pending: self.speak(text)
    def refresh(self):
        m = "asking" if self.pending else "thinking" if self.busy and not self.talk else "speaking" if self.talk else "listening" if self.voice.on else "ready"; self.stage.mode = m; n = E.cfg()["name"]
        self.state.setText({"asking": "Waiting for your approval", "thinking": "Thinking", "speaking": "Speaking", "ready": "Ready"}.get(m) or ("Listening to you" if time.time() < self.awake else f'Say "{n}"' if self.voice.asr else "Getting ready to listen")); self.lact.setChecked(self.voice.on) if hasattr(self, "lact") else None; hasattr(self, "tray") and self.tray.setToolTip(f"{n}: listening" if self.voice.on else f"{n}: not listening")
    # ---- voice
    def on_progress(self, n):
        self.hearing.setVisible(0 <= n <= 100); self.hearing.setText(f"Improving my hearing: {n}%")
        if n == 101 and not E.cfg().get("ears"): E.cfg()["ears"] = 1; E.S.save(); self.answer("My hearing just got better.")
        if n == -2: E.save_config({"hearing": "light"}); self.note("The better hearing doesn't work on this computer, so I switched to the light version. You can try again in Settings.", "alert")
        if n == -1: self.note("I couldn't finish improving my hearing. I'll try again next time you start me.", "alert")
    def on_level(self, v): self.stage.level = v; self.setup and self.setup.meter(v)
    def on_talking(self): self.later.do(E.WIRE.warm)                        # you started talking: open the connection now
    def on_speaking(self, on):
        self.talk = on
        if not on: self.awake = time.time() + 9
        self.refresh()
    def set_listen(self, on):
        ok = self.voice.listen(on, E.cfg()["mic"]); self.mic.setChecked(on and ok); self.stage.level = 0; self.refresh(); return ok
    def toggle_listen(self):
        on = self.mic.isChecked(); self.set_listen(on); E.save_config({"listen": on})
        if on: self.awake = time.time() + 9
        self.refresh()
    def toggle_voice(self): E.save_config({"voice": self.vbtn.isChecked()}); self.voice.hush()
    def heard(self, t):
        if self.setup and self.setup.heard(t): return
        if self.setup: return
        low = re.sub(r"[^\w' ]", "", t.lower()).strip(); after = split_wake(t, E.cfg()["name"])
        if self.pending and not self.busy:
            w = re.sub(r"[^\w' ]", "", (after or t).lower()).strip()
            if re.match(r"(no|nope|don't|dont|cancel|stop|deny)\b", w): return self.decide(False)
            if re.fullmatch(r"(yes|yeah|yep|approve|allow|allow it|go ahead|do it|confirm)( please)?", w): return self.answer("That one needs a click.") if self.pending["click"] else self.decide(True)
        if after is not None:
            if not after: self.awake = time.time() + 9; self.voice.tone(660, 880); return self.refresh()
            return self.send(after)
        if time.time() < self.awake and len(low) > 1: self.send(t)
    def escape(self):
        if self.pending: self.decide(False)
        else: self.voice.hush()
    # ---- conversation
    def typed(self):
        t = self.text.text().strip()
        if t: self.text.clear(); self.send(t)
    def send(self, t):
        if self.busy: self.queued = t; return
        self.pending = None; self.ask.hide(); self.note(t, "me"); self.start(lambda: E.A.chat(t[:8000]))
    def start(self, fn):
        self.turn += 1; n = self.turn; self.busy = True; self.streamed = self.buf = ""; self.run = self.voice.hush(); self.line.setText(""); self.refresh(); E.A.on_text = lambda s: self.delta.emit(n, s); E.A.on_step = lambda s: self.step.emit(n, s)
        def job():
            try: r = fn()
            except Exception: traceback.print_exc(); r = {"text": "Something broke. The details are in my log.", "events": []}
            self.done.emit(n, r)
        self.chatter.submit(job)
    def on_delta(self, n, s):
        if n != self.turn: return
        self.streamed += s; self.buf += s; self.line.setText(self.streamed.strip()); *ready, self.buf = re.split(r"(?<=[.!?])\s+|\n+", self.buf)
        for x in ready: x.strip() and self.speak(x, self.run)
    def on_step(self, n, s):
        if n == self.turn: self.line.setText(s); self.speak(s, self.run); self.project("core") if self.stage.shape != "core" else None
    def on_done(self, n, r):
        if n != self.turn: return
        self.busy = False; got = self.streamed.strip()
        if self.buf.strip(): self.speak(self.buf, self.run)
        self.buf = ""
        if got: self.note(got)
        if not got.endswith(r["text"].strip()) or not got: self.note(r["text"]); self.line.setText((got + "\n" + r["text"]).strip()); self.speak(r["text"], self.run)
        for e in r.get("events", []):
            if "holo" in e: self.project(e["holo"])
            if "parts" in e: self.stage.show_parts(e["title"], e["parts"]); self.model_buttons()
            if "move" in e: self.move_model(e["move"])
            if self.away() and {"holo", "parts", "place"} & set(e): self.reveal()
            if "place" in e: self.stage.pin(e["place"]); self.model_buttons()
            if "sentry" in e: self.sentry(e["sentry"])
        if r.get("approve"):
            self.open_ask(r["approve"])
            if self.away(): self.reveal()
        elif self.away() and not E.cfg()["voice"]: self.tray.showMessage(E.cfg()["name"], (got or r["text"])[:240], self.tray.icon(), 9000)
        self.poll(); self.refresh()
        if self.queued: q, self.queued = self.queued, None; self.send(q)
    def open_ask(self, a):
        self.pending = a; d = a["details"]; self.askt.setText(a["title"] + "?"); self.askb.setPlainText(next(iter(d.values())) if len(d) == 1 else "\n".join(f"{k}: {v}" for k, v in d.items())); self.askb.setVisible(bool(d))
        self.askb.setFixedHeight(min(200, 30 + 22 * max(1, sum(1 + len(x) // 50 for x in self.askb.toPlainText().split("\n")))))
        self.askh.setText("This one can't be approved by voice. Check it, then click." if a["click"] else "Click, or say yes or no."); self.ask.show(); self.place_ask(); self.no.setFocus()
    def decide(self, ok):
        if not self.pending or self.busy: return
        a, self.pending = self.pending, None; self.ask.hide(); self.note("Allowed" if ok else "Not allowed", "me"); p = E.A.pending
        if not p or p["id"] != a["id"] or p["i"] != a["i"]: return self.answer("That request has expired.")
        self.start(lambda: E.A.finish(ok))
    # ---- projection
    def model_buttons(self): c = self.stage.shape == "core"; self.stop.setVisible(not c); m = not c and self.stage.count > 1 and not self.stage.marker; self.apart.setVisible(m); self.apartl.setVisible(m); self.apart.setValue(0)
    def project(self, name): self.stage.project(name); self.model_buttons()
    def move_model(self, what):
        if what == "close": return self.project("core")
        if what.startswith("zoom"): self.stage.zoom = max(.4, min(5, self.stage.zoom * (1.4 if what == "zoom in" else .7))); return
        self.goal = 45 if what == "take apart" else 0; self.glide()
    def glide(self):
        v = self.apart.value(); d = self.goal - v
        if d and self.apart.isVisibleTo(self): self.apart.setValue(v + (max(1, d // 8) if d > 0 else min(-1, d // 8))); QTimer.singleShot(16, self.glide)
    def pick_stl(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a 3D model", str(E.HOME), "3D models (*.stl)")
        if f: self.load_model(f)
    def load_model(self, f):
        if not f.lower().endswith(".stl"): return self.alert("I can project STL files. That's a different type.")
        def shown(r, err):
            if err: return self.alert(err)
            parts, n = r; self.stage.show_parts("stl", parts); self.model_buttons(); self.answer(f"Projecting {Path(f).stem}. {n:,} triangles, {len(parts)} separate part{'s' if len(parts) != 1 else ''}.")
        self.later.do(lambda: load_stl(f), shown)
    # ---- camera watch
    def sentry(self, on):
        if on == self.sentry_on: return
        self.sentry_on = on
        if on: self.later.do(self.watch, lambda r, e: (setattr(self, "sentry_on", False), self.alert(e)) if e else None)
    def watch(self):
        import cv2
        cam = cv2.VideoCapture(0, cv2.CAP_DSHOW) if E.WIN else cv2.VideoCapture(0)
        try:
            if not cam.isOpened(): raise E.ToolError("I can't open the camera. Check that it's allowed in Windows and not in use.")
            prev, quiet = None, time.time() + 4
            while self.sentry_on:
                ok, f = cam.read()
                if not ok: raise E.ToolError("The camera stopped. Sentry mode is off.")
                x = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(f, (96, 72)), cv2.COLOR_BGR2GRAY), (5, 5), 0)
                if prev is not None and (cv2.absdiff(x, prev) > 22).mean() > .025 and time.time() > quiet: quiet = time.time() + 20; self.moved.emit()
                prev = x; time.sleep(.3)
        finally: cam.release()
    def on_moved(self): self.voice.tone(880, 880); self.alert(f"Movement detected at {time.strftime('%H:%M')}.")
    # ---- side panel
    def poll(self):
        d = E.state(); s = d["status"]; self.date.setText(time.strftime("%A %d %B, %H:%M"))
        for k, g in self.g.items():
            v = s.get(k); g.setVisible(v is not None)
            if v is not None: g.push(v, " charging" if k == "battery" and s["charging"] else "", v < 20 if k == "battery" else v > 90)
        left = lambda x: (lambda t: f"{t // 3600}:{t % 3600 // 60:02}:{t % 60:02}" if t >= 3600 else f"{t // 60}:{t % 60:02}")(max(0, round(x)))
        self.timers.setText("\n".join(f"{left(x)}  {n}" for n, x in d["alarms"]) or "None running"); self.show_tasks(d["tasks"]); self.show_place(d["place"])
        for a in d["due"]: self.voice.tone(660, 880, 660, 880); self.alert("Your timer is finished." if a["label"] == "timer" else f"Reminder: {a['label']}.")
        b = s.get("battery"); low = b is not None and b < 20 and not s["charging"]
        if low and not self.warned.get("b"): self.alert(f"Battery is down to {b} percent. I'd plug in.")
        self.hot = self.hot + 1 if s.get("cpu", 0) > 92 else 0
        if self.hot == 40: self.alert("The processor has been flat out for a while. Ask me for diagnostics to see why.")
        self.warned["b"] = low; self.refresh()
    def show_tasks(self, tasks):
        if tasks == self.taskkey: return
        self.taskkey = tasks; clear(self.tasks)
        if not tasks: self.tasks.addWidget(label("Nothing on your list", "dim"))
        for t in tasks:
            c = QCheckBox(t if len(t) < 30 else t[:28] + "\u2026"); c.setToolTip(t.replace("<", "&lt;")); c.toggled.connect(lambda _, t=t: (E.run_tool("complete_task", {"text": t}), QTimer.singleShot(250, self.poll))); self.tasks.addWidget(c)
    def show_place(self, p):
        for w in (self.pname, self.pnow): w.setVisible(bool(p))
        if not p:
            if self.newskey: clear(self.news); self.newskey = None
            return
        w = p["weather"]; self.pname.setText(p["name"]); self.pnow.setText(f"{time.strftime('%H:%M', time.gmtime(time.time() + w['offset']))}, {w['temp']}\u00b0 and {w['sky']}" if w else "Weather unavailable"); key = (p["name"], [h["title"] for h in p["headlines"]])
        if key == self.newskey: return
        self.newskey = key; clear(self.news)
        for h in p["headlines"]:
            b = button("", (lambda u=h["link"]: webbrowser.open(u)), "news"); fm = b.fontMetrics(); words, lines = h["title"].split(), [""]
            for x in words:
                if fm.horizontalAdvance(lines[-1] + " " + x) > 215 and lines[-1]: lines.append("")
                lines[-1] = (lines[-1] + " " + x).strip()
            b.setText("\n".join(lines[:3]).replace("&", "&&") + ("\u2026" if len(lines) > 3 else "")); self.news.addWidget(b); self.news.addWidget(label(h["source"], "small"))
        if not p["headlines"]: self.news.addWidget(label("No recent headlines", "dim"))
    # ---- windows
    def open_setup(self, wizard, page=None):
        was = self.voice.on; self.voice.hush(); self.set_listen(False); self.setup = Setup(self, wizard, page); finished = self.setup.exec(); self.setup = None; self.apply(); self.poll()
        if wizard and finished: self.answer(f"All set{', ' + E.cfg()['user'] if E.cfg()['user'] else ''}. Say \"{E.cfg()['name']}, brief me\" whenever you're ready."); self.set_listen(E.cfg()["listen"])
        elif wizard: self.note("Setup paused. It continues next time you start me.")
        if not wizard and was: self.set_listen(True)
        if finished == 2: self.open_setup(True, 0)
    def open_settings(self): Settings(self).exec(); self.apply(); self.voice.choose(E.cfg()["hearing"], E.listen_for())
    def closeEvent(self, e):
        if not self.quitting and E.cfg()["background"] and QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore(); self.hide()
            if not E.cfg()["told"]: E.save_config({"told": True}); self.tray.showMessage(E.cfg()["name"], "I'm still here" + (" and listening" if self.voice.on else "") + ". Find me near the clock, or press Ctrl+Alt+J. Right-click my icon to quit.", self.tray.icon(), 8000)
        else: e.accept(); self.quitting = True; self.shut()
    def shut(self):
        if getattr(self, "down", False): return
        self.down = True; self.sentry_on = False; self.clock.stop(); self.voice.close(); self.tray.hide(); self.hide(); QTimer.singleShot(350, lambda: os._exit(0))

STEPS = ["Let's set me up", "Link Gemini", "Link GitHub", "Link Gmail", "Choose your location", "Voice and microphone", "You're ready"]
CARDS = {
 "gemini": ("Gemini", "The brain for normal conversation, pictures and web answers.", [("Create a key in Google AI Studio", "https://aistudio.google.com/apikey")], "Create a free key, copy it, and paste it here.", ["API key"]),
 "github": ("GitHub", "See your repositories, commits, issues and builds. I can create an issue only after you click to allow it, and I can't change your code.",
   [("Open the GitHub token page", "https://github.com/settings/personal-access-tokens/new?name=Jarvis&description=Jarvis+desktop+assistant&expires_in=90&contents=read&issues=write&pull_requests=read&actions=read")], "Choose which repositories I may see, generate the token, and paste it here.", ["Access token"]),
 "gmail": ("Gmail", "Search your inbox and read emails. I open it read-only, so I can't send, delete or mark anything as read.", [("Create an app password", "https://myaccount.google.com/apppasswords")],
   "Google needs 2-Step Verification on first. Paste the 16 letters here, never your normal password.", ["Gmail address", "App password"]),
 "location": ("Location", "Shows the local time, weather and headlines for the place you choose.", [], "", ["City"])}

class Card(QWidget):
    def __init__(self, setup, kind):
        super().__init__(); self.s, self.kind = setup, kind; title, about, links, how, fields = CARDS[kind]; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        self.name = label(title, "", False); self.name.setVisible(not setup.wizard); self.who = label("", "dim", False); self.un = button("Remove" if kind == "location" else "Unlink", lambda: self.run(lambda: E.unlink({"kind": kind}))); v.addLayout(row(self.name, self.who, None, self.un))
        self.form = QWidget(); f = QVBoxLayout(self.form); f.setContentsMargins(0, 0, 0, 0); f.setSpacing(10); f.addWidget(label(about, "dim"))
        if links: f.addLayout(row(*[button(t, lambda u=u: webbrowser.open(u)) for t, u in links]))
        if how: f.addWidget(label(how))
        self.f = []
        for n in fields:
            e = QLineEdit(); e.setAccessibleName(n); f.addWidget(label(n)); f.addWidget(e); self.f.append(e); e.textChanged.connect(setup.nav); e.returnPressed.connect(self.link)
            if n in ("API key", "Access token", "App password"): e.setEchoMode(QLineEdit.Password)
        b = [button("Use this city" if kind == "location" else f"Link {title}", self.link, "go")] + ([button("Find my location", lambda: self.run(lambda: (E.detect_place(), E.accounts())[1]))] if kind == "location" else []); f.addLayout(row(*b)); v.addWidget(self.form); self.err = label("", "bad"); self.err.hide(); v.addWidget(self.err)
        for x in self.findChildren(QPushButton): x.setAutoDefault(False)
        self.show_state()
    def linked(self): a = E.accounts(); return ("Linked" if a["gemini"] else "") if self.kind == "gemini" else a["place"] if self.kind == "location" else a[self.kind]
    def filled(self): return self.form.isVisibleTo(self) and any(e.text().strip() for e in self.f)
    def show_state(self):
        w = self.linked(); self.who.setText(w or "Not linked"); self.who.setObjectName("good" if w else "dim"); self.who.style().unpolish(self.who); self.who.style().polish(self.who); self.un.setVisible(bool(w)); self.form.setVisible(not w or self.kind == "location")
    def link(self, then=None):
        x = [e.text().strip() for e in self.f]; d = {"kind": self.kind, **({"city": x[0]} if self.kind == "location" else {"email": x[0], "secret": x[1]} if self.kind == "gmail" else {"secret": x[0]})}; self.run(lambda: E.link(d), then)
    def run(self, fn, then=None):
        self.err.hide(); self.setEnabled(False); self.s.next.setEnabled(False); self.who.setText("Checking")
        def after(r, e):
            if self.s.gone: return
            self.setEnabled(True); self.s.next.setEnabled(True)
            if e: self.err.setText(e); self.err.show()
            else: [x.clear() for x in self.f]
            self.show_state(); self.s.nav()
            if not e and then: then()
        self.s.main.later.do(fn, after)

class Setup(QDialog):
    def __init__(self, main, wizard, page=None):
        super().__init__(main); self.main, self.wizard, self.gone, self.ok, self.testing = main, wizard, False, False, False; self.setWindowTitle("Setup" if wizard else "Accounts"); dark_title(self); self.finished.connect(self.leave)
        v = QVBoxLayout(self); v.setContentsMargins(30, 26, 30, 22); v.setSpacing(14); self.next = button("Next", self.forward, "go"); self.cards = {k: Card(self, k) for k in CARDS}; safe = label("Keys are encrypted with your Windows login and stay on this computer." if E.WIN else "Keys stay in a private file on this computer.", "small")
        if not wizard:
            self.resize(600, 680); box = QWidget(); b = QVBoxLayout(box); b.setSpacing(18); b.setContentsMargins(0, 0, 14, 0)
            for c in self.cards.values(): b.addWidget(c)
            b.addStretch(1); s = QScrollArea(); s.setWidget(box); s.setWidgetResizable(True); s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); v.addWidget(label("Linked accounts", "h2")); v.addWidget(safe); v.addWidget(s, 1); v.addLayout(row(button("Run setup again", lambda: self.done(2)), None, button("Done", self.accept, "go"))); return
        self.setFixedSize(600, 620); self.count = label("", "small"); self.bar = QProgressBar(); self.bar.setTextVisible(False); self.bar.setMaximum(len(STEPS)); self.head = label("", "h2"); self.pages = QStackedWidget()
        for w in (self.count, self.bar, self.head): v.addWidget(w)
        def page_of(*w):
            x = QWidget(); l = QVBoxLayout(x); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(10)
            for i in w: l.addLayout(i) if isinstance(i, QHBoxLayout) else l.addWidget(i)
            l.addStretch(1); self.pages.addWidget(x)
        c = E.cfg(); self.user, self.name = QLineEdit(c["user"]), QLineEdit(c["name"]); self.werr = label("", "bad")
        page_of(label("You can skip any account and come back to it later.", "dim"), label("What should I call you?"), self.user, label("What will you call me?"), self.name, label("This word wakes me up. Two or more syllables work best.", "small"), self.werr)
        for k in CARDS: page_of(self.cards[k], *([safe] if k == "gemini" else []))
        self.mics = QComboBox(); self.mics.addItem("Windows default", ""); [self.mics.addItem(n, n) for n in Voice.devices()]; self.mics.setCurrentIndex(max(0, self.mics.findData(c["mic"]))); self.mics.currentIndexChanged.connect(self.pick_mic)
        self.lev = QProgressBar(); self.lev.setTextVisible(False); self.lev.setMaximum(100); self.got = label(""); self.got.setMinimumHeight(46); self.test = button("Test microphone", self.toggle_test)
        page_of(row(button("Hear my voice", self.hello)), label("Microphone", "head"), self.mics, row(self.test), self.lev, self.got, label("Your voice is understood on this computer. No audio is sent online.", "small"))
        self.sum = label(""); self.tries = label("", "dim"); page_of(self.sum, label("Try saying", "head"), self.tries); v.addWidget(self.pages, 1); self.back = button("Back", lambda: self.go(self.step - 1)); self.quit = button("Finish later", self.reject); v.addLayout(row(self.quit, None, self.back, self.next))
        for b in self.findChildren(QPushButton): b.setAutoDefault(False)
        self.user.returnPressed.connect(self.forward); self.name.returnPressed.connect(self.forward); self.step = 0; self.go(page if page is not None else E.cfg().get("step", 0))
    def leave(self, *_): self.gone = True; self.testing = False; self.main.voice.hush(); self.main.set_listen(False)
    def card(self): return self.cards.get(["", *CARDS, "", ""][self.step])
    def go(self, n):
        self.step = max(0, min(len(STEPS) - 1, n)); E.cfg()["step"] = self.step; E.S.save(); self.stop_test(); self.pages.setCurrentIndex(self.step); self.head.setText(STEPS[self.step]); self.count.setText(f"Step {self.step + 1} of {len(STEPS)}"); self.bar.setValue(self.step + 1); c = self.card()
        if c: c.err.hide(); c.show_state()
        if self.step == 6:
            a = E.accounts(); rows = [("Gemini", "linked" if a["gemini"] else ""), ("GitHub", a["github"]), ("Gmail", a["gmail"]), ("Location", a["place"]), ("Microphone", "working" if self.ok else "")]
            self.sum.setText("\n".join(f"{n}: {x or ('not tested' if n == 'Microphone' else 'skipped')}" for n, x in rows)); w = E.cfg()["name"]; self.tries.setText("\n".join(f'"{w}, {x}"' for x in ["brief me", a["github"] and "check my GitHub", a["gmail"] and "check my email", a["place"] and "what's happening there", "show the drone"] if x))
        self.nav(); (self.user if self.step == 0 else self.next).setFocus()
    def nav(self, *_):
        if not self.wizard or not hasattr(self, "back"): return
        c = self.card(); plain = bool(c and not c.linked() and not c.filled()); self.next.setText("Finish" if self.step == 6 else "Skip for now" if plain else "Link and continue" if c and c.filled() else "Next"); self.back.setVisible(self.step > 0); self.quit.setVisible(self.step < 6)
    def forward(self):
        c = self.card()
        if self.step == 0:
            if not self.name.text().strip(): return self.werr.setText("Give me a name so I know when you're talking to me.")
            self.werr.setText(""); E.save_config({"user": self.user.text(), "name": self.name.text()}); self.main.apply()
        if self.step == 6: E.cfg()["step"] = 0; E.save_config({"setup_done": True}); return self.accept()
        if c and c.filled(): return c.link(lambda: self.go(self.step + 1))
        self.go(self.step + 1)
    def hello(self): self.stop_test(); self.main.voice.hush(); u = E.cfg()["user"]; self.main.voice.say(f"Good to meet you{', ' + u if u else ''}. I'm {E.cfg()['name']}.")
    def pick_mic(self): E.save_config({"mic": self.mics.currentData()}); self.testing and self.main.set_listen(True)
    def toggle_test(self):
        if self.testing: return self.stop_test()
        self.main.voice.hush(); self.testing = True; self.test.setText("Stop"); self.got.setText("Say something, like \"what time is it\"." if self.main.voice.asr else "Loading my listening files. Try speaking in a moment.")
        if not self.main.set_listen(True): self.stop_test(); self.got.setText("I can't open a microphone. Check Windows Settings, Privacy, Microphone.")
    def stop_test(self):
        if self.testing: self.testing = False; self.main.set_listen(False); self.test.setText("Test microphone"); self.lev.setValue(0)
    def meter(self, v): self.testing and self.lev.setValue(int(v * 100))
    def heard(self, t):
        if self.testing: self.ok = True; self.got.setText(f"I heard: {t}\nYour microphone works.")
        return True

class Settings(QDialog):
    def __init__(self, main):
        super().__init__(main); self.main = main; self.setWindowTitle("Settings"); self.resize(580, 660); dark_title(self); c = E.cfg(); v = QVBoxLayout(self); v.setContentsMargins(30, 24, 30, 22); v.setSpacing(8); v.addWidget(label("Settings", "h2")); box = QWidget(); top, v = v, QVBoxLayout(box); v.setContentsMargins(0, 0, 14, 0); v.setSpacing(8)
        self.user, self.name = QLineEdit(c["user"]), QLineEdit(c["name"]); self.speed = QComboBox(); self.speed.addItem("Fastest replies", "fast"); self.speed.addItem("Smartest replies, a little slower", "smart"); self.speed.setCurrentIndex(c["speed"] == "smart")
        self.ears = QComboBox(); self.ears.addItem("Best: understands far more, 490 MB download", "best"); self.ears.addItem("Light: for slower computers", "light"); self.ears.setCurrentIndex(c["hearing"] == "light"); self.words = QLineEdit(", ".join(c["words"])); self.dev = QPlainTextEdit("\n".join(f"{k} = {x}" for k, x in c["devices"].items())); self.pro = QPlainTextEdit("\n".join(f"{k} = {'; '.join(x)}" for k, x in c["protocols"].items())); self.bg = QCheckBox("Keep running in the background when I close the window"); self.bg.setChecked(c["background"]); self.auto = QCheckBox("Start with Windows, in the background"); self.auto.setChecked(E.autostart()); self.auto.setEnabled(E.WIN); self.err = label("", "bad")
        for t, hint, w in (("Your name", "", self.user), ("My name", "Also the word that wakes me up.", self.name), ("Thinking", "", self.speed), ("Hearing", "", self.ears), ("Special words", "Names I should recognise, separated by commas: Veilbloom, Byte", self.words), ("Devices", "One per line: lamp = http://192.168.1.50", self.dev), ("Protocols", "One per line: work mode = open spotify; volume up; tasks", self.pro)):
            v.addWidget(label(t, "head"))
            if hint: v.addWidget(label(hint, "small"))
            v.addWidget(w)
        v.addWidget(self.bg); v.addWidget(self.auto); v.addStretch(1); sc = QScrollArea(); sc.setWidget(box); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); top.addWidget(sc, 1); top.addWidget(self.err); top.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, "go")))
    def save(self):
        pairs = lambda w: {k.strip(): x.strip() for k, x in (l.split("=", 1) for l in w.toPlainText().split("\n") if "=" in l)}
        try: E.save_config({"user": self.user.text(), "name": self.name.text(), "speed": self.speed.currentData(), "background": self.bg.isChecked(), "hearing": self.ears.currentData(), "words": self.words.text().split(","), "devices": pairs(self.dev), "protocols": {k: x.split(";") for k, x in pairs(self.pro).items()}})
        except E.ToolError as e: return self.err.setText(f"Devices: {e}")
        if E.WIN and self.auto.isChecked() != E.autostart(): E.autostart(self.auto.isChecked())
        self.accept()

def start():
    sys.excepthook = lambda *a: traceback.print_exception(*a)
    if E.WIN: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Jarvis.Desktop")
    app = QApplication(sys.argv[:1]); app.setStyle("Fusion"); f = QFont(); f.setFamilies(["Bahnschrift", "Segoe UI", "DejaVu Sans"]); app.setFont(f); app.setStyleSheet(STYLE); app.setWindowIcon(QIcon(str(HERE / "jarvis.ico"))); app.setQuitOnLastWindowClosed(False)
    if E.WIN:                                                            # one copy at a time; Windows clears this by itself, even after a crash
        k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateMutexW.restype = ctypes.c_void_p; lock = k.CreateMutexW(None, False, "Jarvis.Desktop.Running")
        if ctypes.get_last_error() == 183:
            u = ctypes.windll.user32; u.AllowSetForegroundWindow(-1); u.PostMessageW(ctypes.c_void_p(0xFFFF), u.RegisterWindowMessageW("Jarvis.Show"), 0, 0); return
    else: lock = QLockFile(str(E.DATA / "jarvis.lock")); lock.tryLock(200)
    bg = "--background" in sys.argv and E.cfg()["setup_done"]; w = Main(bg); dark_title(w); app.commitDataRequest.connect(lambda *_: setattr(w, "quitting", True))
    if not bg: w.show()
    app.lock = lock; app.main = w; return app
if __name__ == "__main__":
    app = start()
    if app: sys.exit(app.exec())
