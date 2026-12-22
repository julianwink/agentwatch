from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
MAC = os.path.dirname(HERE)
sys.path.insert(0, MAC)
HOOK = os.path.join(MAC, "aw_hook.py")


class HookTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = os.path.join(self._tmp.name, "sessions")

    def run_hook(self, event, payload=None, raw=None):
        data = raw if raw is not None else json.dumps(payload).encode()
        env = dict(os.environ, AGENTWATCH_DIR=self.dir)
        return subprocess.run([sys.executable, HOOK, event], input=data,
                              env=env, capture_output=True)

    def load(self, sid="s1"):
        with open(os.path.join(self.dir, sid + ".json")) as f:
            return json.load(f)

    def exists(self, sid="s1"):
        return os.path.exists(os.path.join(self.dir, sid + ".json"))

    def base(self, event, **kw):
        p = {"session_id": "s1", "cwd": "/Users/x/Repositories/my_project",
             "hook_event_name": event}
        p.update(kw)
        return p

    def test_session_start_creates_working_file(self):
        r = self.run_hook("SessionStart", self.base("SessionStart"))
        self.assertEqual(r.returncode, 0)
        d = self.load()
        self.assertEqual(d["id"], "s1")
        self.assertEqual(d["name"], "my_project")
        self.assertEqual(d["state"], "work")
        self.assertIn("pid", d)

    def test_permission_detail_names_last_tool(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("PreToolUse", self.base(
            "PreToolUse", tool_name="Bash", tool_input={"command": "npm  run\nmigrate"}))
        self.run_hook("Notification", self.base(
            "Notification", notification_type="permission_prompt",
            message="Claude needs your permission"))
        d = self.load()
        self.assertEqual(d["state"], "perm")
        self.assertEqual(d["detail"], "Bash: npm run migrate")

    def test_ask_user_question_sets_ask_and_survives_notification(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("PreToolUse", self.base(
            "PreToolUse", tool_name="AskUserQuestion",
            tool_input={"questions": [{"question": "Run install.sh now?",
                                       "header": "Install"}]}))
        d = self.load()
        self.assertEqual(d["state"], "ask")
        self.assertEqual(d["detail"], "Run install.sh now?")
        self.run_hook("Notification", self.base(
            "Notification", notification_type="permission_prompt", message="x permission"))
        self.assertEqual(self.load()["state"], "ask")
        self.run_hook("PostToolUse", self.base("PostToolUse", tool_name="AskUserQuestion"))
        self.assertEqual(self.load()["state"], "work")

    def test_title_from_transcript_custom_beats_ai(self):
        tr = os.path.join(self._tmp.name, "t.jsonl")
        with open(tr, "w") as f:
            f.write(json.dumps({"type": "user", "message": "hi"}) + "\n")
            f.write(json.dumps({"type": "ai-title", "aiTitle": "First title"}) + "\n")
            f.write("not json\n")
            f.write(json.dumps({"type": "ai-title", "aiTitle": "Compare payment providers"}) + "\n")
        self.run_hook("SessionStart", self.base("SessionStart", transcript_path=tr))
        self.assertEqual(self.load()["title"], "Compare payment providers")
        with open(tr, "a") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Renamed"}) + "\n")
            f.write(json.dumps({"type": "ai-title", "aiTitle": "Later"}) + "\n")
        self.run_hook("Stop", self.base("Stop", transcript_path=tr))
        self.assertEqual(self.load()["title"], "Renamed")

    def test_title_kept_when_transcript_missing(self):
        import aw_hook
        self.assertIsNone(aw_hook.read_title("/nonexistent/x.jsonl"))
        self.assertIsNone(aw_hook.read_title(None))
        cur = {"id": "a", "name": "p", "state": "work", "detail": "", "since": 1.0,
               "updated": 1.0, "pid": 1, "title": "Alt"}
        d = aw_hook.apply_event("Stop", {"session_id": "a"}, cur, 5.0, None, None)
        self.assertEqual(d["title"], "Alt")

    def test_permission_notification_sets_perm_with_detail(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        msg = "Claude needs your permission to use Bash and more words here"
        self.run_hook("Notification", self.base(
            "Notification", notification_type="permission_prompt", message=msg))
        d = self.load()
        self.assertEqual(d["state"], "perm")
        self.assertEqual(d["detail"], "")  # generic message would repeat NEEDS APPROVAL

    def test_permission_detected_by_message_when_type_missing(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("Notification", self.base(
            "Notification", message="Claude needs your Permission to use Bash"))
        self.assertEqual(self.load()["state"], "perm")

    def test_idle_notification_is_ignored(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("Stop", self.base("Stop"))
        self.run_hook("Notification", self.base(
            "Notification", notification_type="idle_prompt",
            message="Claude is waiting for your input"))
        self.assertEqual(self.load()["state"], "done")

    def test_post_tool_use_clears_perm(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("Notification", self.base(
            "Notification", notification_type="permission_prompt", message="m"))
        since = self.load()["since"]
        time.sleep(0.02)
        self.run_hook("PostToolUse", self.base("PostToolUse"))
        d = self.load()
        self.assertEqual(d["state"], "work")
        self.assertGreater(d["since"], since)

    def test_tool_use_while_working_keeps_since(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        since = self.load()["since"]
        time.sleep(0.02)
        self.run_hook("PreToolUse", self.base("PreToolUse"))
        d = self.load()
        self.assertEqual(d["since"], since)
        self.assertGreater(d["updated"], since)

    def test_stop_sets_done_and_prompt_clears_it(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("Stop", self.base("Stop"))
        self.assertEqual(self.load()["state"], "done")
        self.run_hook("UserPromptSubmit", self.base("UserPromptSubmit"))
        self.assertEqual(self.load()["state"], "work")

    def test_stop_after_closing_question_sets_ask(self):
        tr = os.path.join(self._tmp.name, "t.jsonl")
        with open(tr, "w") as f:
            f.write(json.dumps({"type": "assistant", "isSidechain": False, "message": {
                "role": "assistant", "content": [{"type": "text", "text": "Done.\n\nShall I **push** it?"}]}}) + "\n")
            f.write(json.dumps({"type": "assistant", "isSidechain": True, "message": {
                "role": "assistant", "content": [{"type": "text", "text": "subagent says no."}]}}) + "\n")
            f.write(json.dumps({"type": "ai-title", "aiTitle": "X"}) + "\n")
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("Stop", self.base("Stop", transcript_path=tr))
        d = self.load()
        self.assertEqual(d["state"], "ask")
        self.assertEqual(d["detail"], "Shall I **push** it?")
        self.run_hook("UserPromptSubmit", self.base("UserPromptSubmit"))
        self.assertEqual(self.load()["state"], "work")

    def test_stop_payload_message_beats_transcript(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.run_hook("Stop", self.base("Stop", last_assistant_message="All tests pass."))
        self.assertEqual(self.load()["state"], "done")
        self.run_hook("Stop", self.base("Stop", last_assistant_message="Soll ich pushen?\n"))
        self.assertEqual(self.load()["state"], "ask")

    def test_closing_question(self):
        import aw_hook
        q = aw_hook.closing_question
        self.assertEqual(q("Fine.\n\n## Next\n- Push it now?"), "Push it now?")
        self.assertEqual(q('He asked "why?"'), 'He asked "why?')
        self.assertEqual(q("Why? Because it works."), "")
        self.assertEqual(q("Is it `done`?**  \n"), "Is it `done`?")
        self.assertEqual(q(""), "")
        self.assertEqual(q(None), "")

    def test_session_end_deletes_file(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        self.assertTrue(self.exists())
        self.run_hook("SessionEnd", self.base("SessionEnd"))
        self.assertFalse(self.exists())

    def test_unknown_event_leaves_state_unchanged(self):
        self.run_hook("SessionStart", self.base("SessionStart"))
        before = self.load()
        self.run_hook("Whatever", self.base("Whatever"))
        self.assertEqual(self.load(), before)

    def test_garbage_stdin_exits_zero(self):
        for raw in (b"", b"{not json"):
            r = self.run_hook("Stop", raw=raw)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout, b"")

    def test_unwritable_dir_exits_zero(self):
        os.makedirs(self.dir)
        os.chmod(self.dir, 0o500)
        self.addCleanup(os.chmod, self.dir, 0o700)
        r = self.run_hook("SessionStart", self.base("SessionStart"))
        self.assertEqual(r.returncode, 0)

    def test_runs_under_100ms(self):
        times = []
        for _ in range(5):
            t = time.perf_counter()
            self.run_hook("PreToolUse", self.base("PreToolUse"))
            times.append(time.perf_counter() - t)
        self.assertLess(statistics.median(times), 0.1)


class ApplyEventTest(unittest.TestCase):
    def test_session_end_returns_none(self):
        import aw_hook
        self.assertIsNone(aw_hook.apply_event("SessionEnd", {}, {"id": "a"}, 1.0, None))

    def test_non_start_event_without_current_creates_file_from_payload(self):
        import aw_hook
        d = aw_hook.apply_event(
            "UserPromptSubmit", {"session_id": "a", "cwd": "/p/foo"}, None, 5.0, None)
        self.assertEqual((d["id"], d["name"], d["state"], d["since"]),
                         ("a", "foo", "work", 5.0))


def _ps(table):
    """Fake subprocess.run answering `ps -o ppid=,comm= -p <pid>` from a table."""
    def run(cmd, **kw):
        out = table[int(cmd[-1])]
        if isinstance(out, Exception):
            raise out
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
    return run


class FindClaudePidTest(unittest.TestCase):
    def find(self, table, start=100, **kw):
        import aw_hook
        with mock.patch.object(aw_hook.subprocess, "run", _ps(table)):
            return aw_hook.find_claude_pid(start, **kw)

    def test_walks_up_to_claude_process(self):
        table = {100: "90 /bin/zsh\n", 90: "80 sh\n", 80: "1 /usr/local/bin/claude\n"}
        self.assertEqual(self.find(table), 80)

    def test_node_install_matches_on_args(self):
        table = {100: "90 /bin/zsh /bin/zsh", 90: "1 node node /opt/homebrew/lib/node_modules/@anthropic-ai/claude-code/cli.js --x"}
        self.assertEqual(self.find(table), 90)

    def test_hook_shell_with_claude_dirs_in_args_is_not_claude(self):
        table = {100: "90 sh sh -c python3 /Users/j/.claude/agentwatch/mac/aw_hook.py Stop",
                 90: "1 launchd launchd"}
        self.assertIsNone(self.find(table))

    def test_comm_and_args_form(self):
        self.assertEqual(self.find({100: "1 claude claude --resume"}), 100)

    def test_session_start_refreshes_existing_pid(self):
        import aw_hook
        d = aw_hook.apply_event("SessionStart", {"session_id": "a", "cwd": "/p"},
                                   {"id": "a", "name": "p", "state": "work", "detail": "",
                                    "since": 1.0, "updated": 1.0, "pid": 111}, 5.0, 222)
        self.assertEqual(d["pid"], 222)

    def test_missing_pid_backfilled_by_later_event(self):
        import aw_hook
        base = {"id": "a", "name": "p", "state": "work", "detail": "",
                "since": 1.0, "updated": 1.0, "pid": None}
        d = aw_hook.apply_event("PreToolUse", {"session_id": "a"}, base, 5.0, 333)
        self.assertEqual(d["pid"], 333)
        base["pid"] = 111
        d = aw_hook.apply_event("PreToolUse", {"session_id": "a"}, base, 5.0, 333)
        self.assertEqual(d["pid"], 111)

    def test_match_on_start_pid_itself(self):
        self.assertEqual(self.find({100: "1 claude"}), 100)

    def test_no_claude_in_chain_returns_none(self):
        table = {100: "90 zsh", 90: "80 sh", 80: "1 launchd"}
        self.assertIsNone(self.find(table))

    def test_respects_max_levels(self):
        table = {100: "90 a", 90: "80 b", 80: "70 claude", 70: "1 claude"}
        self.assertIsNone(self.find(table, max_levels=2))

    def test_failures_yield_none(self):
        for bad in (subprocess.TimeoutExpired("ps", 0.3), OSError("no ps"),
                    "garbage", "", "xx zsh"):
            self.assertIsNone(self.find({100: bad}), repr(bad))

    def test_session_file_written_when_pid_lookup_fails(self):
        import aw_hook
        with tempfile.TemporaryDirectory() as d:
            env = {"AGENTWATCH_DIR": d}
            payload = json.dumps({"session_id": "s9", "cwd": "/a/b"}).encode()
            fake_stdin = mock.Mock()
            fake_stdin.buffer.read.return_value = payload
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(sys, "argv", ["h", "SessionStart"]), \
                    mock.patch.object(sys, "stdin", fake_stdin), \
                    mock.patch.object(aw_hook.subprocess, "run",
                                      side_effect=OSError("boom")):
                with self.assertRaises(SystemExit) as cm:
                    aw_hook.main()
            self.assertEqual(cm.exception.code, 0)
            with open(os.path.join(d, "s9.json")) as f:
                data = json.load(f)
            self.assertEqual(data["state"], "work")
            self.assertIsNone(data["pid"])


if __name__ == "__main__":
    unittest.main()
