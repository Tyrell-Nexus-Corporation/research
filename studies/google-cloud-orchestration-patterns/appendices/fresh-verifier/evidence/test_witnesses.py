"""Examples of what may block a patch, and checks that feedback doesn't leak the answer."""

import unittest
from collections import Counter

from retry_witness import evaluate_reply, prompt, schedule
from witnesses import Status, load_pilot


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.patches, cls.reviews = load_pilot()

    def test_only_observed_contract_violations_block(self) -> None:
        good, bad = self.patches[16], self.patches[17]
        xs = [3, 3, 1]
        self.assertEqual(bad.check(xs, 4).status, Status.PROVED)
        correction = bad.check(xs, 3)
        self.assertEqual((correction.status, correction.claimed, correction.observed, correction.required),
                         (Status.CORRECTED, 3, 1, 4))
        self.assertTrue(correction.blocks)
        self.assertFalse(good.check(xs, 3).blocks)  # A failing model-written assertion is not sufficient.
        for inp in ([4], [True], '[1,1]', [0]*5):
            self.assertEqual(bad.check(inp, 0).status, Status.OUTSIDE)
        self.assertEqual(self.patches[9].check([1, 1], 1).status, Status.PROVED)

    def test_no_approval_or_placeholder_witness(self) -> None:
        review = next(r for r in self.reviews if r.patch.item == 3 and r.selected)
        self.assertTrue(review.patch.check([], -1).blocks)
        self.assertEqual(evaluate_reply(review, {'action': 'withdraw', 'xs': [], 'expected': 0}).status, Status.WITHDRAWN)
        self.assertEqual(evaluate_reply(review, None).status, Status.INVALID)

    def test_matched_histories_and_single_feedback_line(self) -> None:
        jobs = schedule(self.reviews)
        self.assertEqual(len({(r.id, c) for r, c in jobs}), 38)
        self.assertEqual(set(Counter(r.id for r, _ in jobs).values()), {2})
        for r, _ in jobs[::2]:
            blind, detail = prompt(r, 'status_only'), prompt(r, 'execution_detail')
            self.assertEqual(blind[:-1], detail[:-1])
            self.assertEqual(blind[-2], {'role': 'assistant', 'content': r.original_reply})
            lines = detail[-1]['content'].splitlines()
            self.assertTrue(lines[1].startswith('Execution report:'))
            self.assertEqual(blind[-1]['content'], '\n'.join(lines[:1] + lines[2:]))
            self.assertNotIn('required', lines[1])
        first = next(r for r in self.reviews if r.first.status == Status.CORRECTED)
        self.assertIn('returned 1.', prompt(first, 'execution_detail')[-1]['content'])
        self.assertNotIn('return 4', prompt(first, 'execution_detail')[-1]['content'])


if __name__ == '__main__':
    unittest.main()
