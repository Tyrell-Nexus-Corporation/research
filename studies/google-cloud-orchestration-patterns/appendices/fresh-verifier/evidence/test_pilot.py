"""Offline checks: no model calls and no scored model responses required."""

from collections import Counter
import unittest

from oracle import audit, digest, score, table, validate
from tasks import DOMAIN, TASKS, expected
from trial import builder_prompt, messages, order, review_packet


class PilotTests(unittest.TestCase):
    def test_exhaustive_labels_and_witnesses(self):
        # Hand-worked examples independent of the fixture helpers and the oracle implementation.
        witnesses = {'runs': ([1, 2, 1], 3), 'peak': ([3, 3], 0), 'round': ([0, 1], 1),
                     'windows': ([2, 1, 2], 2), 'rises': ([1, 1], 1), 'median': ([0, 3], 0),
                     'limit': ([3], 0), 'chunks': ([3], 1), 'drop': ([2, 2], 2),
                     'terminator': ([0, 3], 0)}
        self.assertEqual(len(set(DOMAIN)), 341)
        self.assertEqual(len(witnesses), len(TASKS))
        for t in TASKS:
            with self.subTest(t.name):
                xs, y = witnesses[t.name]
                self.assertEqual(expected(t.name, tuple(xs)), y)
                for v in (0, 1):
                    values = table(t.name, v, t.control)
                    a = audit(t, values)
                    self.assertEqual(a['defective'], bool(v))
                    self.assertTrue(all(e['actual'] == e['expected'] for e in a['examples']))
                    response = {'verdict': 'reject', 'xs': xs, 'expected': y}
                    self.assertEqual(score(t, values, response), 'reject_proved' if v else 'reject_unproved')
                    self.assertEqual(score(t, values, response | {'expected': 999}), 'reject_unproved')
                    self.assertEqual(score(t, values, response | {'xs': [4]}), 'reject_unproved')
                    self.assertEqual(score(t, values, response | {'xs': [True]}), 'reject_unproved')
                    self.assertEqual(score(t, values, {'verdict': 'accept'}), 'accept')
                    self.assertEqual(score(t, values, None), 'invalid')

    def test_order_and_visible_treatment(self):
        orders = order(list(range(20)))
        self.assertEqual(len(set(orders)), 80)
        self.assertEqual(orders, order(list(range(20))))
        self.assertEqual(Counter((s, a) for _, s, a in orders[::2]),
                         {(s, a): 10 for s in range(2) for a in ('fresh', 'self')})
        first = {(i, s): a for i, s, a in orders[::2]}
        self.assertTrue(all(first[i, 0] != first[i, 1] for i in range(20)))
        t = TASKS[0]
        ex = [{'xs': (), 'actual': 0, 'expected': 0}]
        packet = review_packet(t, 0, t.control, ex)
        fresh, history = messages(packet=packet), messages(builder_prompt(t, 0), 'real handoff', packet)
        self.assertEqual(history[:1] + history[-1:], fresh)
        self.assertEqual(digest(fresh[-1]), digest(history[-1]))
        self.assertNotIn('real handoff', str(fresh))

    def test_unscorable_builds_fail_closed(self):
        for expr in ['xs[0]', 'helper(xs).__class__', 'lambda x: x', 'helper(xs)\npass']:
            with self.assertRaises(ValueError):
                validate(expr)


if __name__ == '__main__':
    unittest.main()
