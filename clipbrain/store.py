"""Clip history in SQLite. Clip text is DPAPI-encrypted; nothing is stored in plain text.

All clips are decrypted into memory at start (a few thousand short clips is a few MB), so
search never touches the disk.
"""
import sqlite3
import threading
import time

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS clips (
    id       INTEGER PRIMARY KEY,
    fp       TEXT UNIQUE NOT NULL,   -- keyed fingerprint, for de-duplication
    body     BLOB NOT NULL,          -- DPAPI-encrypted UTF-8 text
    app      TEXT NOT NULL DEFAULT '',
    created  REAL NOT NULL,
    pinned   INTEGER NOT NULL DEFAULT 0,
    vec      BLOB                    -- float32 embedding, NULL until computed
);
"""


class Store:
    def __init__(self, path, vault, embedder=None, max_clips=2000, max_age_days=30):
        self.vault, self.embedder = vault, embedder
        self.max_clips, self.max_age_days = max_clips, max_age_days
        self._lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.clips = []    # dicts: id, text, app, created, pinned
        self._vecs = {}    # id -> np.ndarray
        self._load()
        self.prune()

    def _load(self):
        with self._lock:
            for cid, body, app, created, pinned, vec in self.db.execute(
                    "SELECT id, body, app, created, pinned, vec FROM clips ORDER BY created DESC"):
                try:
                    text = self.vault.open(body)
                except OSError:
                    continue  # written by another Windows user; unreadable by design
                self.clips.append({"id": cid, "text": text, "app": app, "created": created,
                                   "pinned": bool(pinned)})
                if vec is not None:
                    self._vecs[cid] = np.frombuffer(vec, dtype=np.float32)

    def close(self):
        self.db.close()

    # -- writes --------------------------------------------------------------
    def add(self, text, app="", now=None):
        """Store a clip (or bump an identical one to the top). Returns the clip dict."""
        now = now or time.time()
        fp = self.vault.fingerprint(text)
        with self._lock:
            row = self.db.execute("SELECT id FROM clips WHERE fp = ?", (fp,)).fetchone()
            if row:
                self.db.execute("UPDATE clips SET created = ?, app = ? WHERE id = ?", (now, app, row[0]))
                self.db.commit()
                clip = next(c for c in self.clips if c["id"] == row[0])
                self.clips.remove(clip)
                clip.update(created=now, app=app)
                self.clips.insert(0, clip)
            else:
                cur = self.db.execute("INSERT INTO clips (fp, body, app, created) VALUES (?, ?, ?, ?)",
                                      (fp, self.vault.seal(text), app, now))
                self.db.commit()
                clip = {"id": cur.lastrowid, "text": text, "app": app, "created": now, "pinned": False}
                self.clips.insert(0, clip)
            self.prune(now)
        self.embed_missing()
        return clip

    def set_pinned(self, cid, pinned):
        with self._lock:
            self.db.execute("UPDATE clips SET pinned = ? WHERE id = ?", (int(pinned), cid))
            self.db.commit()
            for c in self.clips:
                if c["id"] == cid:
                    c["pinned"] = bool(pinned)

    def delete(self, cid):
        with self._lock:
            self.db.execute("DELETE FROM clips WHERE id = ?", (cid,))
            self.db.commit()
            self.clips = [c for c in self.clips if c["id"] != cid]
            self._vecs.pop(cid, None)

    def clear(self, keep_pinned=True):
        with self._lock:
            self.db.execute("DELETE FROM clips" + (" WHERE pinned = 0" if keep_pinned else ""))
            self.db.commit()
            self.db.execute("VACUUM")
            self.clips = [c for c in self.clips if keep_pinned and c["pinned"]]
            self._vecs = {k: v for k, v in self._vecs.items() if any(c["id"] == k for c in self.clips)}

    def prune(self, now=None):
        """Drop unpinned clips past the age limit or the count limit."""
        now = now or time.time()
        with self._lock:
            drop = []
            if self.max_age_days:
                cutoff = now - self.max_age_days * 86400
                drop += [c["id"] for c in self.clips if not c["pinned"] and c["created"] < cutoff]
            unpinned = [c for c in self.clips if not c["pinned"] and c["id"] not in drop]
            if len(self.clips) - len(drop) > self.max_clips:
                excess = len(self.clips) - len(drop) - self.max_clips
                drop += [c["id"] for c in sorted(unpinned, key=lambda c: c["created"])[:excess]]
            if drop:
                self.db.executemany("DELETE FROM clips WHERE id = ?", [(i,) for i in drop])
                self.db.commit()
                gone = set(drop)
                self.clips = [c for c in self.clips if c["id"] not in gone]
                for i in gone:
                    self._vecs.pop(i, None)

    # -- embeddings ----------------------------------------------------------
    def embed_missing(self):
        e = self.embedder
        if e is None or not e.ready.is_set():
            return
        with self._lock:
            todo = [c for c in self.clips if c["id"] not in self._vecs]
        if not todo:
            return
        vecs = e.encode([c["text"] for c in todo])
        with self._lock:
            for c, v in zip(todo, vecs):
                self._vecs[c["id"]] = v
                self.db.execute("UPDATE clips SET vec = ? WHERE id = ?", (v.tobytes(), c["id"]))
            self.db.commit()

    def snapshot(self):
        """(clips, vectors or None) for search; vectors align with clips."""
        with self._lock:
            clips = list(self.clips)
            if not clips or not self._vecs:
                return clips, None
            dim = len(next(iter(self._vecs.values())))
            zero = np.zeros(dim, np.float32)  # not embedded yet: keyword match only
            return clips, np.vstack([self._vecs.get(c["id"], zero) for c in clips])
