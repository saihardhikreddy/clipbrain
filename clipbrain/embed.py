"""Sentence embeddings with a 22 MB MiniLM model on ONNX Runtime (CPU, no PyTorch).

The model ships next to the exe in release builds. Running from source, it is fetched
once from Hugging Face into %APPDATA%\\ClipBrain\\models. Until it is ready, search
falls back to keyword matching, so the app is usable from the first second.
"""
import logging
import os
import sys
import threading
import urllib.request
from pathlib import Path

import numpy as np

log = logging.getLogger("clipbrain")
MAX_TOKENS = 256


def _bundled_dir(repo):
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) if getattr(sys, "frozen", False) \
        else Path(__file__).resolve().parent.parent
    return base / "models" / repo.split("/")[-1]


class Embedder:
    def __init__(self, repo, files, cache_dir):
        self.repo, self.files = repo, files
        self.cache = Path(cache_dir) / repo.split("/")[-1]
        self.ready = threading.Event()
        self.status = "loading model"
        self._session = self._tok = None
        self._lock = threading.Lock()

    # -- loading -------------------------------------------------------------
    def _find(self):
        for d in (_bundled_dir(self.repo), self.cache):
            if all((d / Path(f).name).exists() for f in self.files):
                return d
        return None

    def _download(self):
        self.cache.mkdir(parents=True, exist_ok=True)
        for f in self.files:
            dest = self.cache / Path(f).name
            if dest.exists():
                continue
            self.status = f"downloading {Path(f).name}"
            url = f"https://huggingface.co/{self.repo}/resolve/main/{f}"
            tmp = dest.with_suffix(dest.suffix + ".part")
            urllib.request.urlretrieve(url, tmp)
            os.replace(tmp, dest)
        return self.cache

    def load(self, allow_download=True):
        try:
            d = self._find() or (self._download() if allow_download else None)
            if d is None:
                self.status = "model not found"
                return False
            import onnxruntime as ort
            from tokenizers import Tokenizer
            tok = Tokenizer.from_file(str(d / "tokenizer.json"))
            tok.enable_truncation(MAX_TOKENS)
            tok.enable_padding()
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2  # stay light; clips are short
            self._session = ort.InferenceSession(str(d / Path(self.files[0]).name), opts,
                                                 providers=["CPUExecutionProvider"])
            self._inputs = {i.name for i in self._session.get_inputs()}
            self._tok = tok
            self.status = "ready"
            log.info("search model ready (%s)", d)
            self.ready.set()
            return True
        except Exception as e:  # offline, disk full, etc.: keyword search still works
            log.warning("embedding model unavailable: %s", e)
            self.status = "model unavailable (keyword search only)"
            return False

    def load_async(self):
        threading.Thread(target=self.load, daemon=True, name="model-load").start()

    # -- encoding ------------------------------------------------------------
    def encode(self, texts, batch=32):
        """Return L2-normalised float32 vectors, one row per text."""
        if not self.ready.is_set():
            raise RuntimeError("model not loaded")
        out = []
        with self._lock:
            for i in range(0, len(texts), batch):
                enc = self._tok.encode_batch([t[:4000] for t in texts[i:i + batch]])
                ids = np.array([e.ids for e in enc], dtype=np.int64)
                mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
                feed = {"input_ids": ids, "attention_mask": mask}
                if "token_type_ids" in self._inputs:
                    feed["token_type_ids"] = np.zeros_like(ids)
                hidden = self._session.run(None, feed)[0]
                m = mask[..., None].astype(np.float32)
                v = (hidden * m).sum(1) / np.maximum(m.sum(1), 1e-9)  # mean pooling
                out.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9))
        return np.vstack(out).astype(np.float32) if out else np.zeros((0, 384), np.float32)
