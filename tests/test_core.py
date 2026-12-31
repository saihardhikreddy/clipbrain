"""Unit tests with made-up clips only. Run: python tests/test_core.py

Set CLIPBRAIN_TEST_MODEL=1 to also test meaning search with the real MiniLM model
(downloads ~22 MB once).
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from clipbrain import privacy, search  # noqa: E402
from clipbrain.store import Store  # noqa: E402
from clipbrain.vault import Vault  # noqa: E402

FAKE_CLIPS = [
    "Guest wifi: CoffeeLab-5G, ask the counter for the code",
    "Team sync moved to 221B Baker Street, 3pm Thursday",
    "def fib(n): return n if n < 2 else fib(n - 1) + fib(n - 2)",
    "Order #4471 shipped via BlueDart, tracking BD99812",
    "Dinner reservation at Olive Garden, Friday 7:30 pm, table for 4",
    "https://github.com/example/repo/pull/42",
    "SELECT name, email FROM users WHERE active = 1;",
    "Flight AI 302 departs Hyderabad 06:45, gate 12",
]


class PrivacyTests(unittest.TestCase):
    def assertSkipped(self, text, app=""):
        self.assertIsNotNone(privacy.sensitive_reason(text, app), text)

    def assertKept(self, text, app=""):
        self.assertIsNone(privacy.sensitive_reason(text, app), text)

    def test_ordinary_clips_are_kept(self):
        for t in FAKE_CLIPS + ["hello world", "getUserName2", "Report_2024.pdf", "priya@example.com",
                               "+91 98765 43210", "500032", "#throwback", "C:\\Users\\Public\\notes.txt"]:
            self.assertKept(t)

    def test_tokens_and_keys_are_skipped(self):
        for t in [
            "AKIAABCDEFGHIJKLMNOP",
            "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
            "sk-" + "proj-abcdefghijklmnopqrstuvwxyz123456",
            "xoxb-123456789012-abcdefghijkl",
            "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
            "postgres://admin:hunter2pass@db.example.com/app",
            "Server=db;User Id=sa;Password=Pa55word!;",
        ]:
            self.assertSkipped(t)

    def test_cloud_connection_strings_and_bearer_tokens_are_skipped(self):
        for t in [
            "DefaultEndpointsProtocol=https;AccountName=acme;AccountKey="
            + "Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MGFiY2RlZmdo" + "==;EndpointSuffix=core.windows.net",
            "Endpoint=sb://acme.servicebus.windows.net/;SharedAccessKeyName=Root;SharedAccessKey="
            + "abcDEF123456ghiJKL789mnoPQR012stu=",
            "https://acme.blob.core.windows.net/c/a.txt?sv=2024-01-01&sr=b&sig=" + "aBcD1234eFgH5678iJkL%2Bmn%3D",
            "Authorization: Bearer " + "abcdefghijklmnop1234567890",
        ]:
            self.assertSkipped(t)
        # Developer tokens from GitLab, npm, Hugging Face and SendGrid.
        for t in [
            "glpat-" + "Ab12Cd34Ef56Gh78Ij90",
            "npm_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
            "hf_" + "AbCdEfGhIjKlMnOpQrStUvWxYz123456",
            "SG." + "abcdefghijklmnopqrstuv" + "." + "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopq",
        ]:
            self.assertSkipped(t)
        # Talking about these things is fine.
        for t in ["Rotate the AccountKey every 90 days", "the bearer of this letter",
                  "https://example.com/search?q=sig",
                  "npm_modules", "hf_hub_download", "SG.Mall road"]:
            self.assertKept(t)

    def test_card_numbers_need_a_valid_checksum(self):
        self.assertSkipped("4111 1111 1111 1111")      # well-known test Visa number
        self.assertKept("Order 1234 5678 9012 3456")   # fails Luhn

    def test_password_like_tokens(self):
        self.assertSkipped("Tr0ub4dor&3xQ")
        self.assertSkipped("q8#Lm2!vZr9@")
        self.assertKept("Sunflower")
        self.assertKept("password reset link sent")

    def test_password_manager_apps_are_ignored(self):
        self.assertSkipped("just a note", "KeePassXC.exe")
        self.assertKept("just a note", "notepad.exe")


class SearchTests(unittest.TestCase):
    def clips(self, now):
        return [{"id": i, "text": t, "created": now - i * 3600, "pinned": False}
                for i, t in enumerate(FAKE_CLIPS)]

    def test_keyword_search(self):
        now = time.time()
        top = search.rank("tracking", self.clips(now), now=now)
        self.assertIn("BlueDart", top[0]["text"])
        top = search.rank("trac", self.clips(now), now=now)  # prefix while typing
        self.assertIn("BlueDart", top[0]["text"])
        self.assertEqual(search.rank("zebra", self.clips(now), now=now), [])

    def test_empty_query_lists_pinned_then_recent(self):
        now = time.time()
        clips = self.clips(now)
        clips[5]["pinned"] = True
        order = search.rank("", clips, now=now)
        self.assertEqual(order[0]["id"], 5)
        self.assertEqual([c["id"] for c in order[1:3]], [0, 1])

    def test_semantic_scores_win_with_vectors(self):
        now = time.time()
        clips = self.clips(now)
        vecs = np.eye(len(clips), dtype=np.float32)
        q = np.zeros(len(clips), np.float32)
        q[3] = 1.0  # pretend the query means "where is my package"
        top = search.rank("where is my package", clips, vecs, q, now=now)
        self.assertEqual(top[0]["id"], 3)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.vault = Vault(os.path.join(self.dir.name, "key.bin"))
        self.stores = []

    def tearDown(self):
        for s in self.stores:
            s.close()
        self.dir.cleanup()

    def open(self, **kw):
        s = Store(os.path.join(self.dir.name, "clips.db"), self.vault, None, **kw)
        self.stores.append(s)
        return s

    def test_text_is_encrypted_on_disk(self):
        s = self.open()
        s.add("Dinner reservation at Olive Garden")
        s.close()
        self.stores.remove(s)
        with open(os.path.join(self.dir.name, "clips.db"), "rb") as f:
            raw = f.read()
        self.assertNotIn(b"Olive Garden", raw)
        self.assertNotIn("Olive Garden".encode("utf-16-le"), raw)
        s2 = self.open()  # and readable again by the same user
        self.assertEqual(s2.clips[0]["text"], "Dinner reservation at Olive Garden")

    def test_duplicates_move_to_top(self):
        s = self.open()
        now = time.time()
        s.add("first", now=now - 10)
        s.add("second", now=now - 5)
        s.add("first", now=now)
        self.assertEqual([c["text"] for c in s.clips], ["first", "second"])

    def test_limits_keep_pinned(self):
        s = self.open(max_clips=3, max_age_days=1)
        now = time.time()
        old = s.add("old but pinned", now=now - 5 * 86400)
        s.set_pinned(old["id"], True)
        s.add("old", now=now - 3 * 86400)
        for i in range(5):
            s.add(f"clip {i}", now=now + i)
        texts = [c["text"] for c in s.clips]
        self.assertIn("old but pinned", texts)
        self.assertNotIn("old", texts)
        self.assertEqual(len(texts), 3)

    def test_clear_keeps_pinned(self):
        s = self.open()
        a = s.add("keep me")
        s.set_pinned(a["id"], True)
        s.add("drop me")
        s.clear(keep_pinned=True)
        self.assertEqual([c["text"] for c in s.clips], ["keep me"])


@unittest.skipUnless(os.environ.get("CLIPBRAIN_TEST_MODEL"), "set CLIPBRAIN_TEST_MODEL=1")
class ConfigTests(unittest.TestCase):
    def test_wrong_kinds_fall_back_to_defaults(self):
        from clipbrain.config import DEFAULTS, merge
        cfg = merge({"max_clips": "2000", "paste_on_enter": "no", "max_age_days": True,
                     "max_clip_chars": -5, "ignored_apps": "keepass.exe", "hotkey": 7})
        for key in ("max_clips", "paste_on_enter", "max_age_days", "max_clip_chars", "ignored_apps", "hotkey"):
            self.assertEqual(cfg[key], DEFAULTS[key], key)

    def test_good_values_and_unknown_keys_are_kept(self):
        from clipbrain.config import merge
        cfg = merge({"max_clips": 500, "max_age_days": 0, "paste_on_enter": False,
                     "ignored_apps": ["a.exe"], "fallback_hotkey": None, "extra": 1})
        self.assertEqual((cfg["max_clips"], cfg["max_age_days"], cfg["paste_on_enter"]), (500, 0, False))
        self.assertEqual(cfg["ignored_apps"], ["a.exe"])
        self.assertIsNone(cfg["fallback_hotkey"])
        self.assertEqual(cfg["extra"], 1)

    def test_a_file_that_is_not_an_object_gives_the_defaults(self):
        from clipbrain.config import DEFAULTS, merge
        self.assertEqual(merge([1, 2]), DEFAULTS)
        self.assertEqual(merge("x"), DEFAULTS)


class MeaningSearchTests(unittest.TestCase):
    def test_finds_clips_by_meaning(self):
        from clipbrain.config import DEFAULTS, data_dir
        from clipbrain.embed import Embedder
        e = Embedder(DEFAULTS["model_repo"], DEFAULTS["model_files"], data_dir() / "models")
        self.assertTrue(e.load(), e.status)
        now = time.time()
        clips = [{"id": i, "text": t, "created": now, "pinned": False} for i, t in enumerate(FAKE_CLIPS)]
        vecs = e.encode(FAKE_CLIPS)
        cases = {"internet password at the cafe": 0, "meeting location": 1, "recursive function": 2,
                 "where is my package": 3, "restaurant booking": 4, "pr link": 5,
                 "database query": 6, "plane ticket": 7}
        for q, want in cases.items():
            top = search.rank(q, clips, vecs, e.encode([q])[0], now=now)
            self.assertEqual(top[0]["id"], want, f"{q!r} -> {top[0]['text']!r}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
