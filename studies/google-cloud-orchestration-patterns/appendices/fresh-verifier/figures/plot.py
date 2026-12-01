"""Show which defective patches each reviewer demonstrated, rather than pooled counts."""

from pathlib import Path

from scripts.figure_svg import MUTED, TEAL, Figure, result


def draw(study: Path) -> dict[str, Figure]:
    rows = [p for p in result(study)['patches'] if p['defective']]
    labels = {'peak': 'First maximum', 'rises': 'Strictly rising run', 'drop': 'Drop one maximum'}
    fig = Figure(264, 'Who showed a failing input?',
                 'The same defective patches appear in both runs. A filled dot is a rejection with a '
                 'demonstrated failure. A dash is a rejection without one.')
    fig.text(16, 32, 'Who showed a failing input?', size=25, bold=True)
    for x, label in ((260, 'First run'), (402, 'Second run')):
        fig.text(x, 68, label, bold=True, anchor='middle')
        fig.line(x - 62, 78, x + 62, 78)
    columns = (225, 295, 367, 437)
    fig.text(16, 102, 'Defective patch', size=18, bold=True)
    for col, x in enumerate(columns):
        fig.text(x, 102, ('Fresh', 'Self')[col % 2], size=18, anchor='middle')
    for row, patch in enumerate(rows):
        y = 129 + 34 * row
        fig.text(16, y + 6, labels[patch['family']])
        for col, x in enumerate(columns):
            outcome = patch['outcomes'][col // 2][('fresh', 'self')[col % 2]]
            if outcome == 'reject_proved':
                fig.dot(x, y, 8, TEAL)
            elif outcome == 'reject_unproved':
                fig.line(x - 7, y, x + 7, y, MUTED, 2.5)
            else:
                raise ValueError(f'new review outcome needs its own symbol: {outcome}')
    fig.line(16, 218, 464, 218)
    fig.dot(26, 241, 7, TEAL)
    fig.text(43, 247, 'Failure shown', size=18)
    fig.line(209, 241, 223, 241, MUTED, 2.5)
    fig.text(235, 247, 'Rejected without proof', size=18)
    return {'demonstrated-defects.svg': fig}
