import json
import os
import unittest

from salience import chats as C

FILLER = "We chatted about recipes, weather and some films we liked this week. " * 4


def _chatgpt():
    turns = [("user", "Our NAS is a Synology DS923+ at 192.168.1.40 and the share is vault-backups."),
             ("assistant", "Noted, give it a static address.")]
    for k in range(6):
        turns += [("user", FILLER + f" round {k}"), ("assistant", FILLER + " sure")]
    turns += [("user", "What IP is my NAS on?"), ("assistant", "Your Synology DS923+ is at 192.168.1.40 with vault-backups.")]
    mapping, parent = {}, None
    for i, (r, t) in enumerate(turns):
        nid = f"n{i}"
        mapping[nid] = {"parent": parent, "children": [], "message": {"author": {"role": r}, "create_time": 1000 + i,
                                                                      "content": {"parts": [t]}}}
        if parent:
            mapping[parent]["children"].append(nid)
        parent = nid
    return json.dumps([{"title": "NAS", "id": "c1", "mapping": mapping, "current_node": parent}])


class ChatTests(unittest.TestCase):
    def test_malformed_jsonl_lines_and_bad_bytes(self):
        import tempfile
        good = {"type": "user", "sessionId": "s1", "timestamp": "2026-01-01T00:00:00Z",
                "message": {"role": "user", "content": "What port does the api-gateway use?"}}
        reply = {"type": "assistant", "sessionId": "s1", "timestamp": "2026-01-01T00:00:05Z",
                 "message": {"role": "assistant", "content": [{"type": "text", "text": "It uses port 8443."}]}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.jsonl")
            with open(p, "wb") as fh:
                fh.write((json.dumps(good) + "\n[1, 2]\n\"text\"\n42\n").encode() + b"\xff\xfe bad bytes\n"
                         + (json.dumps(reply) + "\n").encode())
            convs = C.load_path(p)
            self.assertEqual(len(convs), 1)
            self.assertTrue(any("8443" in t for _, t, _ in convs[0]["messages"]))
            p2 = os.path.join(d, "m.jsonl")
            with open(p2, "wb") as fh:
                fh.write(b'{"messages": [{"role": "user", "content": "hi \xff there"}]}\n[1, 2]\n{"messages": 5}\n')
            self.assertIsInstance(C.load_path(p2), list)
        self.assertIsInstance(C.parse_any('{"a": 1}\n[1, 2]\n{"request": 3, "messages": [1]}'), list)

    def test_chatgpt_export_and_analysis(self):
        convs = C.parse_any(_chatgpt())
        self.assertEqual(len(convs), 1)
        self.assertEqual(len(convs[0]["messages"]), 16)
        rep = C.analyze(convs, budget=60)
        last = [r for r in rep["results"] if r["task"].startswith("What IP")][0]
        self.assertIn("192.168.1.40", last["evidence"])
        self.assertEqual(last["evidence_recall"]["full"], 1.0)
        self.assertTrue(all("_text" in d for d in last["kept"] + last["dropped"]))
        self.assertIn("bm25", rep["summary"]["evidence_recall"])

    def test_claude_export(self):
        raw = json.dumps([{"uuid": "u1", "name": "Trip", "chat_messages": [
            {"sender": "human", "text": "We land at 09:40 on TP1351.", "created_at": "2024-05-01T10:00:00Z"},
            {"sender": "assistant", "text": "Noted.", "created_at": "2024-05-01T10:00:05Z"}]}])
        convs = C.parse_any(raw)
        self.assertEqual(convs[0]["title"], "Trip")
        self.assertEqual([m[0] for m in convs[0]["messages"]], ["user", "assistant"])

    def test_claude_code_transcript(self):
        lines = [
            {"type": "user", "sessionId": "s", "message": {"role": "user", "content": "<system-reminder>x</system-reminder>Fix the build"}},
            {"type": "assistant", "sessionId": "s", "message": {"role": "assistant", "content": [
                {"type": "thinking", "thinking": "hidden"}, {"type": "tool_use", "name": "Bash", "input": {"command": "make"}}]}},
            {"type": "user", "sessionId": "s", "message": {"role": "user", "content": [{"type": "tool_result", "content": "error: missing foo.h"}]}},
            {"type": "assistant", "sessionId": "s", "message": {"role": "assistant", "content": [{"type": "text", "text": "Added foo.h."}]}},
            {"type": "user", "sessionId": "s", "message": {"role": "user", "content": "<task-notification>done</task-notification>"}},
        ]
        convs = C.parse_any("\n".join(json.dumps(l) for l in lines))
        roles = [m[0] for m in convs[0]["messages"]]
        self.assertEqual(roles, ["user", "assistant", "tool", "tool"])
        self.assertEqual(convs[0]["messages"][0][1], "Fix the build")
        self.assertNotIn("hidden", json.dumps(convs))

    def test_plain_text(self):
        convs = C.parse_any("User: hi there\nmore text\nAssistant: hello\nUser: bye")
        self.assertEqual([m[0] for m in convs[0]["messages"]], ["user", "assistant", "user"])

    def test_support_terms_specific_and_deterministic(self):
        hist = ["We land at 09:40 on TP1351 and stay at Casa Alfama Azul.", FILLER, FILLER, FILLER, FILLER, "Next week I start."]
        reply = "Next, your flight TP1351 lands at 09:40; then go to Casa Alfama Azul."
        t1 = C.support_terms(reply, "When do we land?", hist)
        self.assertIn("tp1351", t1)
        self.assertNotIn("next", t1)                     # capitalised only because it starts the sentence
        self.assertEqual(t1, C.support_terms(reply, "When do we land?", hist))

    def test_term_recall_whole_words(self):
        self.assertEqual(C.term_recall(["14"], ["in 2014 we"]), 0.0)
        self.assertEqual(C.term_recall(["14"], ["keep 14 copies"]), 1.0)


if __name__ == "__main__":
    unittest.main()
