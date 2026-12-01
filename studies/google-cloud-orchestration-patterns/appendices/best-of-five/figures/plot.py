"""Draw every independent candidate, using the pre-holdout lock for the selection marks."""

from pathlib import Path

from scripts.figure_svg import INK, MUTED, PAPER, RUST, TEAL, Figure, result

TASKS = {
    'distinct': 'Distinct values', 'unflagged': 'No flagged entries', 'latest': 'Latest entry',
    'max-ties': 'Tied for highest', 'band': 'Time range', 'earlier': 'Earlier entries',
}


def draw(study: Path) -> dict[str, Figure]:
    tasks = result(study)['tasks']
    locked = result(study, 'evidence/lock.json')['picks']
    if tasks.keys() != TASKS.keys() or locked.keys() != tasks.keys():
        raise ValueError('task labels, results and selection lock must cover the same tasks')
    fig = Figure(440, 'Five independent attempts per task',
                 'Each row is a SQL task and each column an attempt. Filled dots qualified, open dots '
                 'passed only the visible checks, and dashes failed those checks. A box marks the locked choice.')
    fig.text(16, 32, 'Five independent SQL attempts', size=25, bold=True)
    fig.text(16, 70, 'Task', bold=True)
    xs = (235, 287, 339, 391, 443)
    for i, x in enumerate(xs, start=1):
        fig.text(x, 70, f'#{i}', anchor='middle', bold=True)
    fig.line(16, 80, 464, 80)
    available = chosen = 0
    for row, (key, label) in enumerate(TASKS.items()):
        y = 102 + 34 * row
        proposals = tasks[key]['proposals']
        pick = locked[key]['five']
        if pick != tasks[key]['picks']['five']:
            raise ValueError(f'{key}: recorded choice differs from the pre-holdout lock')
        fig.text(16, y + 6, label)
        row_good = False
        for i, x in enumerate(xs, start=1):
            slot = f'I{i}'
            patch = proposals[slot]
            if patch['qualified']:
                fig.dot(x, y, 7, TEAL)
                row_good = True
            elif patch['visible_score'] is not None:
                fig.dot(x, y, 7, PAPER, RUST)
            else:
                fig.line(x - 6, y, x + 6, y, MUTED, 2.5)
            if slot == pick:
                fig.box(x - 14, y - 14, 28, 28, 'none', stroke=INK, weight=2.5, radius=4)
                chosen += int(patch['qualified'])
        available += row_good
    fig.line(16, 295, 464, 295)
    fig.dot(30, 319, 7, TEAL)
    fig.text(49, 325, 'Qualified', size=18)
    fig.dot(242, 319, 7, PAPER, RUST)
    fig.text(261, 325, 'Visible checks only', size=18)
    fig.line(24, 350, 36, 350, MUTED, 2.5)
    fig.text(49, 356, 'Failed visible checks', size=18)
    fig.box(231, 339, 22, 22, 'none', stroke=INK, weight=2.5, radius=3)
    fig.text(261, 356, 'Chosen by visible tests', size=18)
    n = len(tasks)
    fig.text(16, 396, f'At least one patch qualified: {available} of {n} tasks', bold=True)
    fig.text(16, 424, f'Chosen patch qualified: {chosen} of {n} tasks', bold=True)
    return {'independent-attempts.svg': fig}
