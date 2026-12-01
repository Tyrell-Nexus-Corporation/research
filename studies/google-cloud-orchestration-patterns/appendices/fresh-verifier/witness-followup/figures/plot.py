"""Compare decisions to block, not unique patches or the accuracy of model replies."""

from pathlib import Path

from scripts.figure_svg import MUTED, RUST, TEAL, TRACK, Figure, result


def draw(study: Path) -> dict[str, Figure]:
    policies = result(study, 'results.json')['cumulative_block_decisions']
    rows = (
        ('verdict_only', 'Verdict alone'),
        ('verify_first_including_independent_corrections', 'First example'),
        ('status_only_including_independent_corrections', 'Retry: status only'),
        ('execution_detail_including_independent_corrections', 'Retry: actual output'),
    )
    fig = Figure(301, 'Which objections would block a patch?',
                 'Each bar shows blocked review decisions divided by all decisions on that kind of '
                 'patch. The retry rules are alternatives applied to the same reviews.')
    fig.text(16, 32, 'When would a review block?', size=24, bold=True)
    fig.text(16, 72, 'Rule', size=19, bold=True)
    for x, label in ((270, 'Defective'), (402, 'Clean')):
        fig.text(x, 72, label, size=19, bold=True, anchor='middle')
    fig.line(16, 82, 464, 82)
    for i, (key, label) in enumerate(rows):
        y = 109 + i * 46
        fig.text(16, y + 2, label, size=19)
        for group, x, color in (('defective', 218, TEAL), ('clean', 350, RUST)):
            counts = policies[key][group]
            n, d = counts['blocked_decisions'], counts['decisions']
            fig.text(x + 52, y, f'{n}/{d}', size=18, bold=True, anchor='middle')
            fig.box(x, y + 8, 104, 7, TRACK)
            if n:
                fig.box(x, y + 8, round(104 * n / d, 3), 7, color)
    fig.text(16, 285, 'Unit: review decisions, not distinct patches.', size=18, color=MUTED)
    return {'blocking-decisions.svg': fig}
