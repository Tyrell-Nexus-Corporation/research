"""Hand-calculated fixtures and selector controls; no model or hidden candidate scoring."""

import unittest
from collections import Counter

from fixtures import BY_KEY, EDGE, TASKS, fixtures, oracle
from measure import Check, check, pick


class Controls(unittest.TestCase):
    def test_boundaries(self) -> None:
        expected = {
            'distinct':[(-3,2),(1,0),(4,0),(9,1)], 'unflagged':[(1,),(4,),(9,)],
            'latest':[(-3,18),(1,20),(4,None),(9,21)], 'max-ties':[(-3,18),(-3,11),(9,21)],
            'band':[(4,10)], 'earlier':[(18,1),(11,1),(30,0),(9,0),(20,1),(21,0)]}
        for key, wanted in expected.items():
            self.assertEqual(Counter(oracle(BY_KEY[key], EDGE)), Counter(wanted))

    def test_all_starting_queries(self) -> None:
        for task in TASKS:
            for d in (*fixtures(False),*fixtures(True)):
                with self.subTest(task=task.key,fixture=d.name):
                    c = check(task,d,task.baseline,0,timing=False)
                    self.assertIsNone(c.error)

    def test_visible_controls(self) -> None:
        d = fixtures(False)[0]
        for sql in ('SELECT 2,999','SELECT 2,12.0','SELECT 2,12 UNION ALL SELECT 2,12',
                    'SELECT random()', 'SELECT * FROM sqlite_master', 'DELETE FROM entry', 'SELECT 2,12; SELECT 3,4'):
            with self.subTest(sql=sql):
                self.assertIsNotNone(check(BY_KEY['band'],d,sql,0).error)
        self.assertIsNone(check(BY_KEY['band'],d,'SELECT 2,12',0).error)

    def test_speed_and_selection(self) -> None:
        c = Check('fixture',1,'test',baseline_batch=2,candidate_batch=3,baseline_ns=(20,)*7,candidate_ns=(20,)*7)
        self.assertEqual(c.ratio(),1.5)
        self.assertEqual(pick([('a',None),('b',1.95),('c',2.0)]),'b')
        self.assertEqual(pick([('a',1.90),('b',2.0)]),'b')
        self.assertIsNone(pick([('a',None)]))


if __name__ == '__main__':
    unittest.main()
