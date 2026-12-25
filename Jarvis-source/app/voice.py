"""Ears and mouth. Everything here runs on this computer: no audio is sent anywhere."""
import difflib, hashlib, os, queue, re, shutil, tarfile, threading, time, urllib.request
from pathlib import Path
import numpy as np
import sherpa_onnx as so
import sounddevice as sd
from PySide6.QtCore import QObject, Signal

MODELS = Path(__file__).resolve().parent.parent / "models"
RATE = 16000
BEST = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2", 488140825, "0c4fb936b934732112af7ad6f4721f618235af155a590e9beba34eabd5cdd568")
FILES = ("encoder.int8.onnx", "encoder.int8.weights", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "bpe.vocab")
BEST_URL = os.environ.get("JARVIS_HEARING_URL", BEST[0])
# How "Jarvis" often comes out when it is misheard: Javis, Jodis, Darvis, Chavez, Jabas
SOUNDS = re.compile(r"(?:j|g|ch|sh|d|dr|dj|z|y)[ao]u?[rl]?(?:[vbpfwd]|th)+[iaeou]+(?:s|ss|se|ce|z|st|sh|x)")
# Ending on one of these means you're probably still thinking, not finished
OPEN_ENDED = set("the a an to and or of in for with my your is are was from on at how what who where when why which show open set me than into that because if about by it's i can could would tell add project build make remind then but so also um uh er like".split())

def split_wake(text, name):
    """Return the words after the wake word, or None if it wasn't said near the start (or at the very end)."""
    words = text.split(); clean = [re.sub(r"[^\w]", "", w).lower() for w in words]; n = re.sub(r"\W", "", name).lower()
    like = lambda w: w and (w == n or difflib.SequenceMatcher(None, w.removesuffix("s") if not n.endswith("s") else w, n).ratio() >= .76)
    if n == "jarvis":
        k = 1 if clean and clean[0] in ("hey", "ok", "okay", "hi", "yo") else 0; a, b = (clean[k:k + 2] + ["", ""])[:2]
        if SOUNDS.fullmatch(a): return " ".join(words[k + 1:]).strip(" ,.")
        if a in ("jar", "jaw", "draw", "job", "java", "dar") and b in ("this", "vis", "with", "is", "vice", "fish"): return " ".join(words[k + 2:]).strip(" ,.")
    for i, w in enumerate(clean[:4]):
        if like(w): return " ".join(words[i + 1:]).strip(" ,.")
        if i + 1 < len(clean) and like(w + clean[i + 1]): return " ".join(words[i + 2:]).strip(" ,.")
    if clean and like(clean[-1]): return " ".join(words[:-1]).strip(" ,.")
    return None

def speakable(t):
    t = re.sub(r"https?://\S+", "a link", t); t = re.sub(r"[*_`#>|]+", "", t)
    return re.sub(r"\s+", " ", t.replace("&", " and ").replace("%", " percent")).strip()

class Ear:
    """Finds speech in the microphone stream. Lifts quiet voices first, and looks back a little so the first word isn't clipped."""
    def __init__(self):
        c = so.VadModelConfig(); c.silero_vad.model = str(MODELS / "listen" / "silero_vad.onnx"); c.sample_rate = RATE; c.silero_vad.threshold = .5
        c.silero_vad.min_silence_duration = .4; c.silero_vad.min_speech_duration = .15; c.silero_vad.max_speech_duration = 18
        self.vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=40); self.peak, self.gain = .05, 4.; self.reset()
    def reset(self): self.vad.reset(); self.ring = np.zeros(0, np.float32); self.first = self.total = self.used = 0
    def feed(self, x):
        self.peak = max(self.peak * .996, float(np.abs(x).max())); want = min(20., .5 / max(self.peak, .012))
        self.gain = want if want < self.gain else self.gain + (want - self.gain) * .15; x = np.clip(x * self.gain, -1, 1).astype(np.float32)
        self.ring = np.concatenate([self.ring, x]); self.total += len(x); cut = len(self.ring) - RATE * 25
        if cut > RATE: self.ring = self.ring[cut:]; self.first += cut
        self.vad.accept_waveform(x); out = []
        while not self.vad.empty():
            s = self.vad.front; a, b = max(self.used, s.start - int(RATE * .45)), s.start + len(s.samples); self.vad.pop(); out.append(self.ring[max(0, a - self.first):max(0, b - self.first)]); self.used = b
        return out
    def active(self): return self.vad.is_speech_detected()

class Voice(QObject):
    audio_clock = 0.; store = Path.home() / ".jarvis"
    heard = Signal(str); level = Signal(float); speaking = Signal(bool); problem = Signal(str); ready = Signal(); talking = Signal(); progress = Signal(int)
    def __init__(self):
        super().__init__()
        self.audio, self.lines = queue.Queue(maxsize=400), queue.Queue()
        self.mic = None; self.on = False; self.device = ""; self.run = 0; self.busy = False; self.deaf_until = 0; self.closing = False; self.making = False; self.best = None; self.words = []; self.want = "light"
        self.asr = self.ear = self.tts = None
        for f in (self._load, self._mouth): threading.Thread(target=f, daemon=True).start()
    # ---- loading
    def _load(self):
        try:
            m = MODELS / "listen"
            self.asr = so.OfflineRecognizer.from_nemo_ctc(str(m / "model.int8.onnx"), str(m / "tokens.txt"), num_threads=2)
            self.ear = Ear()
        except Exception as e: print("Listening models:", repr(e)); self.problem.emit("I couldn't load my listening files. Reinstall me to fix it."); return
        self.ready.emit(); self.improve(); self._ears()
    # ---- the better listening model: fetched once, then used from this computer
    def improve(self):
        if self.want == "best" and not self.best and not getattr(self, "fetching", False): self.fetching = True; threading.Thread(target=self._improve, daemon=True).start()
    def _improve(self):
        try:
            self.store.mkdir(parents=True, exist_ok=True)
            d = self.store / "hearing"
            if not (d / "done").exists(): self._fetch(d)
            if self.want != "best" or self.closing: return
            trying = self.store / "hearing.trying"                          # still here from last time? Then loading it crashed me, so don't repeat that
            if trying.exists(): trying.unlink(); print("The better hearing crashed last time. Using the light one."); self.want = "light"; self.progress.emit(-2); return
            trying.write_text("1")
            import psutil
            n = max(2, min(4, psutil.cpu_count(logical=False) or 2)); (self.store / "hotwords.txt").write_text("Jarvis :3.5\nGitHub :1.5\nYouTube :1.5\nArduino :1.5\n", "utf-8")
            r = so.OfflineRecognizer.from_transducer(*(str(d / f) for f in ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt")), model_type="nemo_transducer", num_threads=n, decoding_method="modified_beam_search",
                max_active_paths=8, hotwords_file=str(self.store / "hotwords.txt"), hotwords_score=2.0, modeling_unit="bpe", bpe_vocab=str(d / "bpe.vocab"))
            s = r.create_stream(); s.accept_waveform(RATE, np.zeros(RATE, np.float32)); r.decode_stream(s); trying.unlink(); self.best = r; self.progress.emit(101)
        except Exception as e: (self.store / "hearing.trying").unlink(missing_ok=True); print("Better hearing:", repr(e)); self.progress.emit(-1)
        finally: self.fetching = False
    def _fetch(self, d):
        part = self.store / "hearing.part"; size = BEST[1]
        if shutil.disk_usage(self.store).free < 1_800_000_000: raise OSError("not enough free disk space")
        for attempt in range(40):                                            # picks up where it stopped if the internet drops
            if self.closing or self.want != "best": raise OSError("stopped")
            have = part.stat().st_size if part.exists() else 0
            if have >= size: break
            try:
                q = urllib.request.Request(BEST_URL, headers={"Range": f"bytes={have}-", "User-Agent": "Jarvis-desktop/2.2"})
                with urllib.request.urlopen(q, timeout=30) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                    have = have if r.status == 206 else 0
                    while (b := r.read(262144)) and not self.closing and self.want == "best": f.write(b); have += len(b); self.progress.emit(min(94, have * 94 // size))
            except OSError as e: print("Download paused:", repr(e)); time.sleep(min(60, 3 + attempt * 4))
        h = hashlib.sha256()
        with open(part, "rb") as f:
            while b := f.read(1 << 20): h.update(b)
        if h.hexdigest() != BEST[2]: part.unlink(); raise OSError("the download was damaged")
        self.progress.emit(96); shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
        with tarfile.open(part, "r|bz2") as t:                               # only the expected files, written under fixed names
            for m in t:
                n = os.path.basename(m.name)
                if m.isfile() and n in FILES and os.path.basename(os.path.dirname(m.name)) != "test_wavs":
                    with open(d / n, "wb") as f: shutil.copyfileobj(t.extractfile(m), f, 1 << 20)
        if any(not (d / n).exists() for n in FILES): raise OSError("files are missing")
        (d / "done").write_text("ok"); part.unlink()
    def choose(self, kind, words):
        """Which listening model to use, and extra words to listen for."""
        self.want = kind; self.words = [w for w in dict.fromkeys(re.sub(r"[^A-Za-z' -]", "", x).strip() for x in words) if 2 < len(w) < 30][:60]
        if kind != "best": self.best = None
        elif self.ear: self.improve()
    # ---- ears
    @staticmethod
    def devices():
        try:
            api = sd.default.hostapi if sd.default.hostapi >= 0 else 0
            return [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0 and d["hostapi"] == api]
        except Exception: return []
    def listen(self, on, device=None):
        if device is not None: self.device = device
        if self.mic:
            try: self.mic.close()
            except Exception: pass
            self.mic = None
        self.on = False
        if not on: return True
        def feed(data, frames, t, status):
            if not self.audio.full(): self.audio.put_nowait(data[:, 0].copy())
        for name in dict.fromkeys((self.device or None, None)):
            try:
                self.mic = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=512, device=name, callback=feed); self.mic.start(); self.on = True; return True
            except Exception as e: print("Microphone:", repr(e))
        self.problem.emit("I can't open a microphone. Check Windows Settings, Privacy, Microphone."); return False
    def _ears(self):
        was = False; held, until = None, 0
        while not self.closing:
            x = self.audio.get()
            if x is None: return
            if self.busy or time.time() < self.deaf_until:                  # never listen to my own voice
                self.ear.reset(); was = False; held = None; continue
            self.level.emit(float(min(1, np.sqrt(np.mean(x * x)) * 9))); segs = self.ear.feed(x); now = self.ear.active()
            if now and not was: self.talking.emit()
            was = now
            for seg in segs:
                if held: seg = np.concatenate([held[0], np.zeros(1600, np.float32), seg]); held = None      # you paused, then went on: hear it as one sentence
                t = self.transcribe(seg)
                if not t: continue
                if len(seg) < RATE * 14 and re.sub(r"[^\w']", "", t.split()[-1]).lower() in OPEN_ENDED: held, until = (seg, t), self.audio_clock + 1.5
                else: self.heard.emit(t)
            self.audio_clock += len(x) / RATE
            if held and now: until = self.audio_clock + 1.5
            elif held and self.audio_clock > until: self.heard.emit(held[1]); held = None
    def transcribe(self, x):
        peak = float(np.abs(x).max()) if len(x) else 0
        if peak < .004: return ""
        x = np.concatenate([np.zeros(2400, np.float32), x * min(12, .6 / peak), np.zeros(4000, np.float32)])
        r = self.best or self.asr
        try: s = r.create_stream(hotwords="/".join(self.words)) if self.best and self.words else r.create_stream()
        except Exception: s = r.create_stream()
        s.accept_waveform(RATE, x); r.decode_stream(s); return s.result.text.strip()
    # ---- mouth: one thread makes speech, another plays it, so sentences follow without gaps
    def say(self, text, run=None):
        run = self.run if run is None else run
        for part in re.split(r"(?<=[.!?])\s+", speakable(text)):
            if re.search(r"\w", part): self.lines.put((run, part.strip()))
    def hush(self): self.run += 1; return self.run
    def tone(self, *notes):
        t = np.arange(int(22050 * .16)) / 22050; w = [np.sin(2 * np.pi * f * t) * np.exp(-t * 16) * .16 for f in notes]
        self.lines.put((self.run, np.concatenate(w).astype(np.float32)))
    def make(self, text):
        a = self.tts.generate(text, sid=0, speed=1.06); return np.array(a.samples, dtype=np.float32)
    def _mouth(self):
        try:
            p = MODELS / "speak"
            self.tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=2, vits=so.OfflineTtsVitsModelConfig(
                model=str(p / "voice.onnx"), tokens=str(p / "tokens.txt"), data_dir=str(p / "espeak-ng-data")))))
            self.make("Ready.")                                             # the first run is slow, so do it now
        except Exception as e: print("Speaking model:", repr(e)); self.problem.emit("I couldn't load my voice. Reinstall me to fix it."); return
        ready = queue.Queue(maxsize=3); threading.Thread(target=self._play, args=(ready,), daemon=True).start()
        while not self.closing:
            run, item = self.lines.get()
            if run != self.run: continue
            self.making = True
            try: ready.put((run, self.make(item) if isinstance(item, str) else item))
            except Exception as e: print("Speech:", repr(e))
            self.making = False
    def _play(self, ready):
        rate = 22050
        while not self.closing:
            run, wave = ready.get()
            if run != self.run: continue
            self.busy = True; self.speaking.emit(True)
            try:
                with sd.OutputStream(samplerate=rate, channels=1, dtype="float32", blocksize=1024) as out:
                    while True:
                        for i in range(0, len(wave), 1024):
                            if run != self.run: break
                            b = wave[i:i + 1024]; self.level.emit(float(min(1, np.sqrt(np.mean(b * b)) * 5))); out.write(b.reshape(-1, 1))
                        if run != self.run: out.abort(); break
                        out.write(np.zeros((1600, 1), np.float32))
                        try: nxt, wave = ready.get(timeout=1.5 if self.making or not self.lines.empty() else .05)
                        except queue.Empty: break
                        if nxt != self.run: break
                        run = nxt
            except Exception as e:
                print("Speaker:", repr(e)); time.sleep(.2)
            self.deaf_until = time.time() + .3; self.busy = False; self.level.emit(0.); self.speaking.emit(False)
    def close(self):
        self.closing = True; self.hush(); self.listen(False)
