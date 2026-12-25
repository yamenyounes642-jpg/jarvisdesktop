"""The 3D projection in the middle of the window. Drawn with plain Qt, so it needs no special graphics card."""
import math, time
import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget
import shapes

TAU = math.tau; GLOW, WARN, INK = QColor("#c9f266"), QColor("#ff8a5c"), QColor("#e6efec")

def ring(r, y, n, axis=1):
    a = np.arange(n) / n * TAU; c, s, z = np.cos(a) * r, np.sin(a) * r, np.full(n, float(y))
    return np.stack([c, z, s] if axis == 1 else [c, s, z], 1)
def loop(n, o=0): i = np.arange(n); return np.stack([o + i, o + (i + 1) % n], 1)
def tube(r1, r2, y1, y2, n): i = np.arange(n); return np.vstack([ring(r1, y1, n), ring(r2, y2, n)]), np.vstack([loop(n), loop(n, n), np.stack([i, i + n], 1)])
def box(w, h, d):
    v = np.array([[x * w / 2, y * h / 2, z * d / 2] for y in (-1, 1) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    return v, np.vstack([loop(4), loop(4, 4), [[0, 4], [1, 5], [2, 6], [3, 7]]])
def at(p, *d): return p[0] + np.array(d), p[1]
arr = lambda v, e: (np.array(v, float), np.array(e))

def core():
    n = 620; i = np.arange(n); y = 1 - 2 * (i + .5) / n; r = np.sqrt(1 - y * y); a = i * 2.399963
    e = np.vstack([np.stack([i[:-k], i[k:]], 1)[::s] for k, s in ((21, 1), (34, 2), (55, 4))])
    return [(np.stack([np.cos(a) * r, y, np.sin(a) * r], 1), e)]
def drone():
    p = [box(.55, .1, .55), at(box(.42, .1, .42), 0, .1, 0), at(tube(.16, .1, -.1, .1, 18), 0, -.16, 0), at(tube(.07, .07, -.03, .03, 14), 0, -.29, 0)]
    for x in (1, -1):
        for z in (1, -1):
            p += [arr([[x * .27, .04, z * .27], [x * .8, .04, z * .8], [x * .27, -.05, z * .27], [x * .8, -.03, z * .8], [x * .53, .04, z * .53], [x * .53, -.04, z * .53]], [[0, 1], [2, 3], [0, 2], [1, 3], [2, 4], [4, 3], [0, 5], [5, 1]]),
                  at(tube(.1, .1, -.08, .1, 16), x * .8, 0, z * .8), at(tube(.45, .45, -.03, .03, 40), x * .8, .14, z * .8)]
            v, e = [], []
            for b in range(3):
                a = b / 3 * TAU; k = len(v)
                v += [[0, 0, 0], [math.cos(a) * .2, .02, math.sin(a) * .2], [math.cos(a + .1) * .42, .01, math.sin(a + .1) * .42], [math.cos(a - .12) * .4, -.01, math.sin(a - .12) * .4]]; e += [[k, k + 1], [k + 1, k + 2], [k + 2, k + 3], [k + 3, k]]
            p += [at(arr(v, e), x * .8, .14, z * .8), arr([[x * .2, -.08, z * .2], [x * .34, -.4, z * .34], [x * .34, -.4, z * .05]], [[0, 1], [1, 2]])]
    return p
def city():
    g = np.random.default_rng(7); p = []
    for x in range(-5, 6):
        for z in range(-5, 6):
            if x == 0 or z == 1: continue
            h = .1 + g.random() * max(.1, 1.6 - math.hypot(x, z) * .25); w = .13 + g.random() * .05; p.append(at(box(w, h, w), x * .22, h / 2 - .6, z * .22))
            if h > .7: p.append(at(box(w * .5, .14, w * .5), x * .22, h - .53, z * .22))
    return p
def turbine():
    p = [tube(.95, .95, .7, 1.1, 48), tube(.95, .6, .3, .7, 48), tube(.5, .7, -1.1, -.5, 48), tube(.02, .2, 1.05, .75, 24), tube(.12, .12, -.9, .75, 16)]
    for y, r, n in ((.85, .88, 26), (.45, .68, 24), (.2, .58, 22), (-.05, .52, 22), (-.3, .52, 20), (-.6, .6, 24)):
        a = np.arange(n) / n * TAU; i = np.arange(n) * 2; v = np.empty((n * 2, 3))
        v[::2] = np.stack([np.cos(a) * .15, np.full(n, y - .04), np.sin(a) * .15], 1); v[1::2] = np.stack([np.cos(a + .18) * r, np.full(n, y + .05), np.sin(a + .18) * r], 1)
        p.append((v, np.vstack([np.stack([i, i + 1], 1), np.stack([i + 1, (i + 3) % (n * 2)], 1)])))
    return p
def dna():
    P = lambda t, h: [math.cos(t) * .45, h * 1.25, math.sin(t) * .45]; p = []
    for i in range(36):
        a, y, Y = i * .36, i / 17.5 - 1, (i + 1) / 17.5 - 1; p.append(arr([P(a, y), P(a + math.pi, y), P(a + .36, Y), P(a + .36 + math.pi, Y)], [[0, 1], [0, 2], [1, 3]]))
    return p
SHAPES = {f.__name__: f for f in (core, drone, city, turbine, dna)}
HAND = [n for n in SHAPES if n != "core"]

def load_stl(path, limit=5000):
    """Read an STL and keep only the edges that show its shape. Returns (parts, triangle count)."""
    raw = open(path, "rb").read(); n = int.from_bytes(raw[80:84], "little") if len(raw) >= 84 else 0
    if len(raw) >= 84 and len(raw) == 84 + n * 50:
        T = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)["v"].astype(float)
    else:
        import re
        f = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", raw)
        try: T = np.array(f[:len(f) // 3 * 3], dtype="S").astype(float).reshape(-1, 3, 3)
        except ValueError: T = np.empty((0, 3, 3))
    if not len(T) or not np.isfinite(T).all(): raise ValueError("That doesn't look like a valid STL file.")
    size = np.ptp(T.reshape(-1, 3), 0).max() or 1; V, ix = np.unique(np.round(T.reshape(-1, 3) / size, 5), axis=0, return_inverse=True); F = ix.reshape(-1, 3)
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); L = np.linalg.norm(N, axis=1); ok = L > 0; F, N = F[ok], N[ok] / L[ok, None]
    if not len(F): raise ValueError("That STL has no visible shape.")
    E = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); face = np.tile(np.arange(len(F)), 3)
    o = np.lexsort((E[:, 1], E[:, 0])); E, face = E[o], face[o]; new = np.r_[True, (E[1:] != E[:-1]).any(1)]; start = np.flatnonzero(new); count = np.diff(np.r_[start, len(E)])
    hard = np.full(len(start), 2.); two = count == 2; NA, NB = np.zeros((len(start), 3)), np.zeros((len(start), 3)); NA[two], NB[two] = N[face[start[two]]], N[face[start[two] + 1]]; hard[two] = 1 - (NA[two] * NB[two]).sum(1); E = E[start]; NA, NB = (np.stack([n[:, 0], n[:, 2], -n[:, 1]], 1) for n in (NA, NB))
    lab = np.arange(len(V))                                            # group touching triangles into parts
    while True:
        old = lab.copy(); m = np.minimum(lab[E[:, 0]], lab[E[:, 1]]); np.minimum.at(lab, E[:, 0], m); np.minimum.at(lab, E[:, 1], m); lab = lab[lab]
        if (lab == old).all(): break
    keep = np.flatnonzero(hard > .005)
    if len(keep) > limit: keep = keep[np.argsort(-hard[keep])[:limit]]
    E, NA, NB = E[keep], NA[keep], NB[keep]; V = np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1); ids = lab[E[:, 0]] if len(E) else np.empty(0, int); parts = []
    if not len(E): raise ValueError("That model is perfectly smooth, so there are no edges to draw.")
    for g in np.unique(ids):
        e = E[ids == g]; u, j = np.unique(e, return_inverse=True); parts.append((V[u], j.reshape(-1, 2), NA[ids == g], NB[ids == g], ""))
    return parts, len(T)

class Stage(QWidget):
    dropped = Signal(str)
    def __init__(self):
        super().__init__(); self.setAcceptDrops(True); self.setMinimumSize(320, 240); self.setCursor(Qt.OpenHandCursor)
        self.mode, self.level, self.energy, self.yaw, self.pitch, self.zoom, self.explode = "ready", 0., 0., .4, -.3, 1., 0.
        self.hist = np.zeros(48); self.drag = None; self.marker = None; self.last = time.perf_counter(); self.beat = 0; self.cost = 0.
        self.project("core"); self.timer = QTimer(self); self.timer.setTimerType(Qt.PreciseTimer); self.timer.timeout.connect(self.tick); self.timer.start(16)
    # ---- models
    def show_parts(self, name, parts, marker=None):
        parts = [p if len(p) == 5 else shapes.lines(p[0], p[1]) for p in parts]; self.shape, self.marker = name, marker; off, V, E, part = 0, [], [], []
        for k, p in enumerate(parts): V.append(p[0]); E.append(p[1] + off); part.append(np.full(len(p[0]), k)); off += len(p[0])
        V, self.E, self.part = np.vstack(V), np.vstack(E), np.concatenate(part); self.NA, self.NB = np.vstack([p[2] for p in parts]), np.vstack([p[3] for p in parts]); self.solid = (self.NA != 0).any(1)
        V = V - (V.min(0) + V.max(0)) / 2 if name != "globe" else V; V = V / (np.linalg.norm(V, axis=1).max() or 1)
        self.V, self.count = V, len(parts); self.C = np.stack([V[self.part == k].mean(0) for k in range(len(parts))]); self.born = time.perf_counter(); self.zoom, self.explode = 1., 0.
        self.names = {}                                                    # one label for each differently named part
        for k, p in enumerate(parts):
            if p[4] and p[4] not in self.names and len(self.names) < 14: self.names[p[4]] = k
        if name not in ("core", "globe"): self.yaw = .6; h = np.ptp(V, 0); self.pitch = .5 if h[1] < .35 * max(h[0], h[2]) else .28
    def project(self, name): self.show_parts(name, SHAPES[name]() if name in SHAPES else shapes.make(name))
    def pin(self, p):
        a, o = math.radians(p["lat"]), math.radians(p["lon"]); u = np.array([math.cos(a) * math.cos(o), math.sin(a), -math.cos(a) * math.sin(o)])
        self.show_parts("globe", shapes.globe() + [shapes.lines(np.stack([u, u * 1.22]), [[0, 1]])], p["name"]); self.yaw, self.pitch = math.atan2(-u[0], u[2]) - .35, .15
    # ---- input
    def mousePressEvent(self, e): self.drag = e.position(); self.setCursor(Qt.ClosedHandCursor)
    def mouseMoveEvent(self, e):
        if self.drag is None: return
        d = e.position() - self.drag; self.yaw += d.x() * .008; self.pitch = max(-1.5, min(1.5, self.pitch - d.y() * .008)); self.drag = e.position()
    def mouseReleaseEvent(self, e): self.drag = None; self.setCursor(Qt.OpenHandCursor)
    def wheelEvent(self, e): self.zoom = max(.4, min(5, self.zoom * math.exp(e.angleDelta().y() * .001)))
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self, e): self.dropped.emit(e.mimeData().urls()[0].toLocalFile())
    # ---- drawing
    def tick(self):
        self.beat += 1; busy = self.mode in ("thinking", "speaking") or self.drag is not None or time.perf_counter() - self.born < 1 or self.level > .05
        if not self.isVisible() or self.window().isMinimized() or (not busy and self.beat % 2) or (self.cost > .014 and self.beat % 3): return
        now = time.perf_counter(); dt = min(.05, now - self.last); self.last = now
        want = {"speaking": .35 + self.level, "thinking": .45, "listening": .12 + self.level}.get(self.mode, .05); self.energy += (want - self.energy) * min(1, dt * 9)
        self.hist = np.roll(self.hist, 1); self.hist[0] = self.level if self.mode in ("speaking", "listening") else (.25 + .25 * math.sin(now * 9)) * (self.mode == "thinking")
        if self.drag is None: self.yaw += dt * (1.1 if self.mode == "thinking" else .2)
        self.update()
    def paintEvent(self, _):
        t0 = time.perf_counter(); W, H = self.width(), self.height(); p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        core_on = self.shape == "core"; grow = 1 - (1 - min(1, (t0 - self.born) / .9)) ** 3; R = min(W, H) * (.34 if core_on else .4) * self.zoom * grow / (1 + self.explode * .75)
        v = self.V + self.C[self.part] * (self.explode * 1.3) if self.explode else self.V
        if core_on: v = v * (1 + self.energy * .1 * np.sin(t0 * 7 + v[:, 1] * 9 + np.sin(v[:, 0] * 6 + t0 * 3) * 1.5))[:, None]
        cy, sy, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(self.pitch), math.sin(self.pitch)
        a = v[:, 0] * cy + v[:, 2] * sy; b = v[:, 2] * cy - v[:, 0] * sy; c = v[:, 1] * cp - b * sp; d = v[:, 1] * sp + b * cp
        s = 3.2 / (3.2 - np.minimum(2.6, d)); X, Y = W / 2 + a * s * R, H / 2 - c * s * R
        i, j = self.E[:, 0], self.E[:, 1]; near = np.array([-sy * cp, sp, cy * cp])        # hide edges whose surfaces both face away
        show = ~self.solid | (np.maximum(self.NA @ near, self.NB @ near) > -.02); i, j = i[show], j[show]
        seg = np.stack([X[i], Y[i], X[j], Y[j]], 1); bins = np.clip(((d[i] + d[j]) / 2 + 1) * 2, 0, 3).astype(int)
        soft = 1. if core_on else min(1, max(.4, (2200 / max(1, len(seg))) ** .5)); tint = WARN if self.mode == "asking" else GLOW; lines = [[QLineF(*q) for q in seg[bins == k].tolist()] for k in range(4)]
        k = 5; g = QImage(max(1, W // k), max(1, H // k), QImage.Format_ARGB32_Premultiplied); g.fill(0); q = QPainter(g); q.scale(1 / k, 1 / k)   # soft glow: draw small, enlarge smoothly
        for n, al in ((2, .22), (3, .42)): col = QColor(tint); col.setAlphaF(al * (.55 if core_on else .8 * soft)); q.setPen(QPen(col, k)); q.drawLines(lines[n])
        q.end(); 
        for z in (12, 24, 12, 5): g = g.scaled(max(1, W // z), max(1, H // z), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.setRenderHint(QPainter.SmoothPixmapTransform); p.setCompositionMode(QPainter.CompositionMode_Plus); p.drawImage(QRectF(0, 0, W, H), g); p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        for n, al in enumerate((.06, .13, .26, .44) if core_on else (.16, .3, .52, .9)):
            col = QColor(tint); col.setAlphaF(al * soft); p.setPen(QPen(col, 1)); p.drawLines(lines[n])
        if core_on:
            for lo, hi, al, w in ((-2, 0, .22, 1.6), (0, .6, .5, 2.2), (.6, 2, .95, 3)):
                m = (d >= lo) & (d < hi); col = QColor(tint); col.setAlphaF(al); p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap)); p.drawPoints([QPointF(x, y) for x, y in zip(X[m].tolist(), Y[m].tolist())])
            n = 96; u = np.arange(n); an = u / n * TAU - TAU / 4; h = self.hist[np.minimum(u, n - u) % 48]; r1 = R * 1.24; r2 = r1 + 3 + h * R * .3      # voice ring: the last second of sound
            col = QColor(tint); col.setAlphaF(.75); p.setPen(QPen(col, 1.8, Qt.SolidLine, Qt.RoundCap)); ca, sa = np.cos(an), np.sin(an)
            p.drawLines([QLineF(*q) for q in np.stack([W / 2 + ca * r1, H / 2 + sa * r1, W / 2 + ca * r2, H / 2 + sa * r2], 1).tolist()])
        if self.explode > .12 and self.names:
            f = QFont(self.font()); f.setPixelSize(14); p.setFont(f); q = QColor(INK); q.setAlphaF(min(1, (self.explode - .12) * 6)); p.setPen(q)
            used = []
            for n, k in self.names.items():
                m = self.part == k; w = p.fontMetrics().horizontalAdvance(n); x, y = float(X[m].mean()) - w / 2, max(16., float(Y[m].min()) - 8)
                while any(abs(y - v) < 17 and x < u + z + 8 and u < x + w + 8 for u, v, z in used): y += 17
                used.append((x, y, w)); p.drawText(QPointF(x, y), n)
        if self.marker:
            p.setOpacity(.35 if d[-1] < 0 else 1); p.setPen(Qt.NoPen); p.setBrush(INK); p.drawEllipse(QPointF(X[-1], Y[-1]), 5, 5); f = QFont(self.font()); f.setPixelSize(18); p.setFont(f); p.setPen(INK); p.drawText(QPointF(X[-1] + 12, Y[-1] + 6), self.marker)
        p.end(); self.cost = self.cost * .9 + (time.perf_counter() - t0) * .1
