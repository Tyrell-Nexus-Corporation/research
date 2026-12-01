"""An independent tally from raw observations. No study runner or scorer imports."""

import json
from fractions import Fraction
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
ARMS = {'one': ['I1'], 'five': ['I1', 'I2', 'I3', 'I4', 'I5'], 'revision': ['I1', 'R2', 'R3', 'R4', 'R5']}


def readlog(name: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / name).read_text().splitlines()][1:-1]


def speed(row: dict) -> Fraction:
    base, cand = row['baseline_ns'], row['candidate_ns']
    assert len(base) == len(cand) == 7
    return median(Fraction(b * row['candidate_batch'], c * row['baseline_batch']) for b, c in zip(base, cand, strict=True))


def main() -> None:
    public = {(r['task'], r['key']): r for r in readlog('visible.jsonl')}
    hidden = {(r['task'], r['key']): r for r in readlog('hidden.jsonl')}
    locked = json.loads((ROOT / 'lock.json').read_text())['picks']
    reported = json.loads((ROOT / 'results.json').read_text())
    assert set(public) == set(hidden) and len(public) == 54 and len(locked) == 6
    for arm, keys in ARMS.items():
        available = selected = inputs = outputs = elapsed = 0
        for t, decisions in locked.items():
            scores: dict[str, Fraction] = {}
            qualified: list[str] = []
            for k in keys:
                r = public[t, k]
                inputs += r['call']['input_tokens']
                outputs += r['call']['output_tokens']
                elapsed += r['gen_ns'] + r['eval_ns']
                visible = r['checks']
                if len(visible) != 2 or any(c['error'] for c in visible):
                    continue
                scores[k] = speed(visible[-1])
                h = hidden[t, k]
                tests = hidden[t, h['duplicate_of']]['checks'] if h['duplicate_of'] else h['checks']
                assert len(tests) == 13
                if not any(c['error'] for c in tests) and all(speed(c) >= Fraction(3, 2) for c in tests[-2:]):
                    qualified.append(k)
            win = next((k for k, s in scores.items() if 103*s >= 100*max(scores.values())), None)
            assert win == decisions[arm]
            assert qualified == reported['tasks'][t]['arms'][arm]['good_keys']
            available += bool(qualified)
            selected += win in qualified
        total = reported['totals'][arm]
        decision_ns = json.loads((ROOT / 'lock.json').read_text())['decision_ns']
        assert [available, selected, inputs, outputs] == [total[k] for k in ('available', 'selected', 'input_tokens', 'output_tokens')]
        assert total['total_ns'] == elapsed + sum(row[arm] for row in decision_ns.values())
        print(f'{arm}: available {available}/{len(locked)}, selected {selected}/{len(locked)}, {inputs} input, {outputs} output tokens')


if __name__ == '__main__':
    main()
