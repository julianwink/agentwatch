from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import aw_state as bs  # noqa: E402

NOW = 1_000_000.0


def sess(i, state="work", since=NOW - 10, updated=NOW - 5, pid=None, name=None, detail=""):
    return {"id": str(i), "name": name or "p%s" % i, "state": state,
            "detail": detail, "since": since, "updated": updated, "pid": pid}


class StateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, s):
        (self.dir / ("%s.json" % s["id"])).write_text(json.dumps(s))

    def test_skips_corrupt_file(self):
        self.write(sess(1))
        (self.dir / "bad.json").write_text("{")
        self.assertEqual(len(bs.load_sessions(self.dir)), 1)

    def test_ignores_tmp_files_and_missing_dir(self):
        self.write(sess(1))
        (self.dir / "x.tmp").write_text(json.dumps(sess(2)))
        self.assertEqual(len(bs.load_sessions(self.dir)), 1)
        self.assertEqual(bs.load_sessions(self.dir / "nope"), [])

    def test_prunes_dead_pid(self):
        s = sess(1, pid=42)
        self.write(s)
        out = bs.prune(self.dir, [s], NOW, lambda p: False)
        self.assertEqual(out, [])
        self.assertFalse((self.dir / "1.json").exists())

    def test_keeps_alive_pid(self):
        s = sess(1, pid=42)
        self.write(s)
        self.assertEqual(bs.prune(self.dir, [s], NOW, lambda p: True), [s])
        self.assertTrue((self.dir / "1.json").exists())

    def test_keeps_none_pid_until_12h(self):
        s = sess(1, pid=None, updated=NOW - 12 * 3600)
        self.write(s)
        self.assertEqual(bs.prune(self.dir, [s], NOW, lambda p: False), [s])

    def test_prunes_stale_after_12h(self):
        s = sess(1, pid=42, updated=NOW - 12 * 3600 - 1)
        self.write(s)
        self.assertEqual(bs.prune(self.dir, [s], NOW, lambda p: True), [])
        self.assertFalse((self.dir / "1.json").exists())

    def test_snapshot_order_and_limits(self):
        ss = [sess(i, state="work", since=NOW - i) for i in range(8)]
        ss.append(sess(8, state="done"))
        ss.append(sess(9, state="perm", name="x" * 50))
        snap = bs.snapshot(ss, NOW)
        self.assertEqual(len(snap["s"]), 8)
        self.assertEqual(snap["s"][0]["st"], "perm")
        self.assertEqual(snap["s"][0]["n"], "x" * 24)
        self.assertEqual(snap["s"][1]["st"], "done")
        work = [e for e in snap["s"] if e["st"] == "work"]
        self.assertEqual([e["t"] for e in work], sorted((e["t"] for e in work), reverse=True))
        self.assertTrue(all(isinstance(e["t"], int) for e in snap["s"]))

    def test_snapshot_omits_empty_detail_and_cuts_long(self):
        snap = bs.snapshot([sess(1), sess(2, detail="d" * 60)], NOW)
        by = {e["n"]: e for e in snap["s"]}
        self.assertNotIn("d", by["p1"])
        self.assertEqual(by["p2"]["d"], "d" * 40)

    def test_snapshot_strips_control_chars(self):
        snap = bs.snapshot([sess(1, name="a\nb\r\tc", detail="x\ny\x00z")], NOW)
        e = snap["s"][0]
        self.assertEqual(e["n"], "a b  c")
        self.assertEqual(e["d"], "x y z")
        self.assertEqual(bs.encode(snap).count(b"\n"), 1)

    def test_encode_fits_8_full_sessions_with_titles(self):
        ss = [dict(sess(i, name="n" * 24, detail="d" * 40, state="perm"), title="t" * 60)
              for i in range(8)]
        data = bs.encode(bs.snapshot(ss, NOW))
        self.assertLessEqual(len(data), bs.MAX_BYTES)
        self.assertEqual(len(json.loads(data)["s"]), 8)
        self.assertEqual(json.loads(data)["s"][0]["ti"], "t" * 49 + "...")
        short = bs.snapshot([dict(sess(1), title="Downloads-Ordner pruefen fuer Monatsbericht")], NOW)
        self.assertEqual(short["s"][0]["ti"], "Downloads-Ordner pruefen fuer Monatsbericht")
        self.assertTrue(data.endswith(b"\n"))
        self.assertNotIn(b" ", data)

    def test_encode_passes_off_flag(self):
        self.assertEqual(json.loads(bs.encode({"s": [], "off": 1})), {"s": [], "off": 1})
        self.assertEqual(json.loads(bs.encode({"s": [], "off": None})), {"s": []})

    def test_encode_passes_lock_flag(self):
        self.assertEqual(json.loads(bs.encode({"s": [], "lock": 1})), {"s": [], "lock": 1})
        self.assertEqual(json.loads(bs.encode({"s": [], "lock": 1, "off": 1})),
                         {"s": [], "off": 1, "lock": 1})

    def test_encode_worst_case_never_raises(self):
        nasty = '"\\\u00e4\u00f6\u00fc' * 20
        ss = [dict(sess(i, name=nasty, detail=nasty, state="perm"), title=nasty) for i in range(8)]
        data = bs.encode(bs.snapshot(ss, NOW))
        self.assertLessEqual(len(data), bs.MAX_BYTES)
        self.assertEqual(data.count(b"\n"), 1)
        self.assertTrue(data.endswith(b"\n"))
        json.loads(data)

    def test_ask_ranks_with_perm_and_title_omitted_when_empty(self):
        snap = bs.snapshot([sess(1, state="work"), sess(2, state="ask"), sess(3, state="done")], NOW)
        self.assertEqual([e["st"] for e in snap["s"]], ["ask", "done", "work"])
        self.assertNotIn("ti", snap["s"][0])

    def test_non_ascii_cleaned(self):
        snap = bs.snapshot([sess(1, name="\u00c4\u00f6\u00dfx\u20ac", detail="\u00fc\U0001f600")], NOW)
        e = snap["s"][0]
        self.assertEqual(e["n"], "AeoessxEUR")
        self.assertEqual(e["d"], "ue?")
        snap = bs.snapshot([sess(1, name="\u00e4" * 30)], NOW)
        self.assertEqual(snap["s"][0]["n"], "ae" * 12)

    def test_load_skips_malformed_fields(self):
        self.write(sess(1))
        for i, bad in enumerate([dict(updated="x"), dict(since="x"), dict(state=["w"]),
                                 dict(state="bogus"), dict(pid="7"), dict(id=5),
                                 dict(updated=True)], start=10):
            s = sess(i)
            s.update(bad)
            (self.dir / ("%d.json" % i)).write_text(json.dumps(s))
        (self.dir / "list.json").write_text("[1]")
        self.assertEqual([s["id"] for s in bs.load_sessions(self.dir)], ["1"])

    def test_load_skips_nonfinite_and_bad_ids(self):
        self.write(sess(1))
        n = 0
        for key in ("since", "updated"):
            for lit in ("NaN", "Infinity", "-Infinity"):
                n += 1
                s = json.dumps(sess(100 + n))
                s = s.replace('"%s": %s' % (key, json.dumps(sess(100 + n)[key])),
                              '"%s": %s' % (key, lit))
                self.assertIn(lit, s)
                (self.dir / ("%d.json" % (100 + n))).write_text(s)
        for i, bad in enumerate(["", ".", "..", "../x", "a/b", "a\\b"]):
            (self.dir / ("bad%d.json" % i)).write_text(json.dumps(dict(sess(1), id=bad)))
        self.assertEqual([s["id"] for s in bs.load_sessions(self.dir)], ["1"])

    def test_load_huge_ints_and_id_charset(self):
        self.write(sess(1))
        for key in ("since", "updated"):
            s = json.dumps(sess(2)).replace(
                '"%s": %s' % (key, json.dumps(sess(2)[key])),
                '"%s": %s' % (key, "1" + "0" * 400))
            self.assertIn("0" * 400, s)
            (self.dir / ("huge_%s.json" % key)).write_text(s)
        bad = ["a\x00b", "a b", "\u00e4bc", "x" * 129, "a.b"]
        for i, b in enumerate(bad):
            (self.dir / ("bad%d.json" % i)).write_text(json.dumps(dict(sess(1), id=b)))
        uuid = "123e4567-e89b-12d3-a456-426614174000"
        self.write(sess(uuid))
        ids = sorted(s["id"] for s in bs.load_sessions(self.dir))
        self.assertEqual(ids, sorted(["1", uuid]))

    def test_prune_nul_id_does_not_raise(self):
        s = sess("a\x00b", updated=NOW - 13 * 3600)
        self.assertEqual(bs.prune(self.dir, [s], NOW, lambda p: True), [])

    def test_pid_alive_invalid(self):
        for p in (0, -1, "5", None, 1.5, True):
            self.assertFalse(bs.pid_alive(p))

    def test_pid_alive(self):
        self.assertTrue(bs.pid_alive(os.getpid()))
        self.assertFalse(bs.pid_alive(2 ** 22 + 12345))


if __name__ == "__main__":
    unittest.main()
