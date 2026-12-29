import unittest

from local_agent.core.session import trim_message_history


class HistoryTests(unittest.TestCase):
    def test_trimming_drops_replies_to_removed_calls(self):
        for prefix in ([], [{"role": "system", "content": "instructions"}]):
            calls = {"role": "assistant", "tool_calls": [{"id": "a"}, {"id": "b"}]}
            replies = [{"role": "tool", "tool_call_id": i, "content": i} for i in ("a", "b")]
            answer = {"role": "assistant", "content": "done"}
            for budget in (1, 2, 3, 4):
                with self.subTest(system=bool(prefix), budget=budget):
                    messages = prefix + [{"role": "user", "content": "hello"}, calls, *replies, answer]
                    trim_message_history(messages, max_messages=len(prefix) + budget)
                    expected = [calls, *replies, answer] if budget == 4 else [answer]
                    self.assertEqual(messages, prefix + expected)
