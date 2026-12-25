"""Builds 3D line models. A model is a list of parts; each part is (vertices, edges, normal A, normal B, name).
The two normals are the directions of the surfaces on each side of an edge, used to hide the far side so shapes look solid."""
import json, math
from pathlib import Path
import numpy as np

DATA = Path(__file__).resolve().parent / "data"; TAU = math.tau

def part(V, F, name="", crease=0.):
    """Part from vertices and faces (triangles or quads)."""
    V = np.asarray(V, float); F = [tuple(dict.fromkeys(f)) for f in F]; F = [f for f in F if len(f) > 2]
    Q = np.array([V[list(f)].mean(0) for f in F]); N = np.array([np.cross(V[list(f)], np.roll(V[list(f)], -1, 0)).sum(0) for f in F]); flip = (N * (Q - V.mean(0))).sum() < 0; L = np.linalg.norm(N, axis=1); N = N / np.where(L > 0, L, 1)[:, None]
    if flip: N = -N
    E = np.array([sorted((f[i], f[(i + 1) % len(f)])) for f in F for i in range(len(f))]); face = np.array([k for k, f in enumerate(F) for _ in f])
    return join(V, E, face, N, name, crease)
def join(V, E, face, N, name="", crease=0.):
    o = np.lexsort((E[:, 1], E[:, 0])); E, face = E[o], face[o]; new = np.r_[True, (E[1:] != E[:-1]).any(1)]; s = np.flatnonzero(new); two = np.diff(np.r_[s, len(E)]) == 2
    A = N[face[s]].copy(); B = np.zeros_like(A); B[two] = N[face[s[two] + 1]]; A[~two] = 0          # open edges are always drawn
    keep = ~two | ((A * B).sum(1) < 1 - crease) if crease else np.ones(len(s), bool)
    return V, E[s][keep], A[keep], B[keep], name
def lines(V, E, name=""): return np.asarray(V, float), np.asarray(E, int), np.zeros((len(E), 3)), np.zeros((len(E), 3)), name

def grid(rows, n, closed_ends=True, wrap=True):
    F = []; m = n if wrap else n - 1
    for r in range(rows - 1):
        for i in range(m): j = (i + 1) % n; F.append((r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i))
    if closed_ends: F += [tuple(range(n))[::-1], tuple((rows - 1) * n + i for i in range(n))]
    return F
def catmull(P, k):
    P = np.asarray(P, float)
    if len(P) < 3: return P
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); out = []
    for i in range(1, len(Q) - 2):
        for t in np.arange(k) / k: a, b, c, d = Q[i - 1:i + 3]; out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.vstack(out + [P[-1]])
def rot(deg):
    x, y, z = (math.radians(d) for d in deg); cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])

class Bad(ValueError): pass
def num(x, lo=-1000., hi=1000.):
    x = float(x)
    if not math.isfinite(x): raise Bad("bad number")
    return max(lo, min(hi, x))
def vec(x, n=3, lo=-1000., hi=1000.):
    if isinstance(x, (int, float)): x = [x] * n
    if len(x) != n: raise Bad("wrong length")
    return np.array([num(i, lo, hi) for i in x])

def shape(p, q):
    """One primitive as (vertices, faces). q is the level of detail."""
    k = str(p.get("shape", "")).lower(); r = lambda n, least=6: max(least, int(n * q))
    if k == "box": w, h, d = vec(p["size"], 3, .001) / 2; return np.array([[x * w, y * h, z * d] for y in (-1, 1) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]), grid(2, 4)
    if k == "ball":
        s = vec(p["size"], 3, .001) / 2; n, m = r(18, 8), r(11, 5); cut = num(p.get("cut", 1), .1, 1); a = np.arange(n) / n * TAU; V = []
        for t in np.linspace(.04, cut * (math.pi - .08) + .04, m): V.append(np.stack([np.cos(a) * math.sin(t) * s[0], np.full(n, math.cos(t) * s[1]), np.sin(a) * math.sin(t) * s[2]], 1))
        return np.vstack(V), grid(m, n)
    if k == "tube":
        a, b = num(p.get("bottom", p.get("radius", 1)), .001), num(p.get("top", p.get("radius", 1)), .001); h = num(p["height"], .001) / 2; n = int(num(p.get("sides", 0), 0, 48)) or r(24, 8); t = np.arange(n) / n * TAU + (math.pi / n if n < 7 else 0); m = 2 if h * 2 < 3 * max(a, b) else 4
        return np.vstack([np.stack([np.cos(t) * u, np.full(n, y), np.sin(t) * u], 1) for u, y in zip(np.linspace(a, b, m), np.linspace(-h, h, m))]), grid(m, n)
    if k == "ring":
        R, w = num(p["radius"], .001), num(p.get("thick", .1), .001) / 2; n, m = r(36, 12), r(8, 5); a, b = np.meshgrid(np.arange(n) / n * TAU, np.arange(m) / m * TAU, indexing="ij")
        V = np.stack([np.cos(a) * (R + w * np.cos(b)), w * np.sin(b), np.sin(a) * (R + w * np.cos(b))], 2).reshape(-1, 3); F = [(i * m + j, i * m + (j + 1) % m, (i + 1) % n * m + (j + 1) % m, (i + 1) % n * m + j) for i in range(n) for j in range(m)]; return V, F
    if k == "lathe":
        P = np.array([vec(x, 2) for x in p["profile"][:60]]); P[:, 0] = np.maximum(np.abs(P[:, 0]), .002)
        if len(P) < 2: raise Bad("short profile")
        if p.get("smooth", True): P = catmull(P, max(2, int(3 * q)))
        P[:, 0] = np.maximum(P[:, 0], .002); n = r(24, 8); t = np.arange(n) / n * TAU; return np.vstack([np.stack([np.cos(t) * x, np.full(n, y), np.sin(t) * x], 1) for x, y in P]), grid(len(P), n)
    if k == "slab":
        P = np.array([vec(x, 2) for x in p["outline"][:80]]); d = num(p.get("depth", .1), .001) / 2
        if len(P) < 3: raise Bad("short outline")
        if p.get("smooth", False): P = catmull(np.vstack([P, P[:1]]), max(2, int(4 * q)))[:-1]
        n = len(P); return np.vstack([np.c_[P, np.full(n, -d)], np.c_[P, np.full(n, d)]]), grid(2, n)
    if k == "pipe":
        P = catmull([vec(x) for x in p["path"][:40]], max(2, int(5 * q)))
        if len(P) < 2: raise Bad("short path")
        w = p.get("thick", .1); w = [w, w] if isinstance(w, (int, float)) else w[:40]; w = np.interp(np.linspace(0, 1, len(P)), np.linspace(0, 1, len(w)), [num(x, .001) / 2 for x in w]); n = r(9, 5); T = np.gradient(P, axis=0); T /= np.maximum(np.linalg.norm(T, axis=1), 1e-9)[:, None]
        u = np.cross(T[0], [0, 1, 0] if abs(T[0][1]) < .9 else [1, 0, 0]); u /= np.linalg.norm(u); V = []; a = np.arange(n) / n * TAU
        for c, t, s in zip(P, T, w): u = u - t * (u @ t); u /= max(np.linalg.norm(u), 1e-9); v = np.cross(t, u); V.append(c + s * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v))
        return np.vstack(V), grid(len(P), n)
    raise Bad("unknown shape")

def bumpy(V, amount):
    """Gentle organic unevenness, the same every time."""
    c = V.mean(0); size = np.ptp(V, 0).max() or 1; U = (V - c) / size * 9; g = np.random.default_rng(5); n = np.zeros(len(V))
    for f in (1, 2.1): n += sum(np.sin(U @ (g.normal(size=3) * f) + g.random() * 6) for _ in range(4)) / 4 / f
    return c + (V - c) * (1 + amount * .35 * n)[:, None]

def build(spec, limit=6500):
    """Turn a description into parts. Anything invalid is skipped; nothing in it is ever run as code."""
    if not isinstance(spec, dict) or not isinstance(spec.get("parts"), list): raise Bad("no parts")
    for q in (1., .75, .55, .4):
        out, total = [], 0
        for p in spec["parts"][:80]:
            try:
                V, F = shape(p, q); V = V * vec(p.get("stretch", 1), 3, .01, 100)
                if p.get("bumps"): V = bumpy(V, num(p["bumps"], 0, 1))
                V = V @ rot(vec(p.get("turn", 0), 3)).T + vec(p.get("at", 0), 3); g = part(V, F, str(p.get("name", ""))[:28], 1e-6); copies = [(g[0], g[2], g[3])]; rep = p.get("repeat")
                if isinstance(rep, dict):
                    c = int(num(rep.get("count", 1), 1, 48)); ax = "xyz".find(str(rep.get("axis", "y")).lower()[:1])
                    if "step" in rep: s = vec(rep["step"]); copies = [(g[0] + s * i, g[2], g[3]) for i in range(c)]
                    else: about = vec(rep.get("around", 0)); turns = [rot(np.eye(3)[max(0, ax)] * 360 * i / c).T for i in range(c)]; copies = [((g[0] - about) @ m + about, g[2] @ m, g[3] @ m) for m in turns]
                m = str(p.get("mirror", "") or "").lower()
                for a in "xyz":
                    if a in m: f = np.ones(3); f["xyz".index(a)] = -1; copies += [tuple(x * f for x in c) for c in copies]
                for v, na, nb in copies[:96]: out.append((v, g[1], na, nb, g[4])); total += len(g[1])
                if total > limit * 1.3: break                             # too detailed: try again with simpler shapes
            except (Bad, KeyError, TypeError, ValueError, IndexError, AttributeError): continue
        if not out: raise Bad("nothing to draw")
        if total <= limit: return out
    out.sort(key=lambda g: -np.ptp(g[0], 0).max()); keep, total = [], 0
    for g in out:
        if total + len(g[1]) <= limit * 1.3: keep.append(g); total += len(g[1])
    return keep

def load_mesh(name):
    d = np.load(DATA / f"{name}.npz", allow_pickle=False)
    return [(d[f"v{k}"].astype(float), d[f"e{k}"].astype(int), d[f"a{k}"].astype(float), d[f"b{k}"].astype(float), title) for k, title in enumerate(d["names"].tolist())]
def brain():
    under = build({"parts": [{"name": "Cerebellum", "shape": "ball", "size": [50, 34, 42], "at": [23, -33, 60], "turn": [0, 0, -8], "bumps": .12, "mirror": "x"},
        {"name": "Brain stem", "shape": "pipe", "path": [[0, -8, 18], [0, -24, 24], [0, -44, 34], [0, -72, 44]], "thick": [26, 32, 24, 15]}]})
    return load_mesh("brain") + under
def globe():
    d = np.load(DATA / "globe.npz"); P = d["points"].astype(float); at = np.stack([np.cos(P[:, 1]) * np.cos(P[:, 0]), np.sin(P[:, 1]), -np.cos(P[:, 1]) * np.sin(P[:, 0])], 1); E = d["edges"].astype(int); mid = (at[E[:, 0]] + at[E[:, 1]]) / 2
    net = shape({"shape": "ball", "size": 1.996}, 1.35); g = part(*net, "Grid"); return [(at, E, mid, mid, "Land"), g]
MODELS = {"brain": brain, "globe": globe}
SPECS = json.loads((DATA / "objects.json").read_text("utf-8"))
NAMES = {"earth": "globe", "world": "globe", "planet earth": "globe", "human brain": "brain", "plane": "airplane", "aeroplane": "airplane", "jet": "airplane", "automobile": "car", "human heart": "heart", "eyeball": "eye", "home": "house", "spaceship": "rocket", "planets": "solar system", "droid": "robot", "quadcopter": "drone", "jet engine": "turbine"}
def built_in(name):
    n = NAMES.get(name, name); return n if n in MODELS or n in SPECS else None
def make(name): return MODELS[name]() if name in MODELS else build(SPECS[name])
