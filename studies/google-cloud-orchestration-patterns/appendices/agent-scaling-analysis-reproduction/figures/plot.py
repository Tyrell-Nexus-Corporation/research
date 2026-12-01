"""Trace the old and corrected analysis populations without implying new model runs."""

from pathlib import Path

from scripts.figure_svg import INK, MUTED, TEAL, TRACK, Figure, result


def draw(study: Path) -> dict[str, Figure]:
    summary = result(study, 'evidence/summary.json')
    counts = summary['independent_row_count']
    a, b = counts['embedded_configurations'], counts['csv_configuration_groups']
    old, new, excluded = counts['old_default'], counts['corrected_default'], counts['excluded_configuration_groups']
    runs = {r['condition']: r['n'] for r in summary['runs']}
    if (a + b != old or old - excluded != new or old != runs['v2.1.3-default']
            or new != runs['v2.2.3-default'] or new != runs['v2.2.3-reproduction']):
        raise ValueError('input counts do not match the analysis populations')
    fig = Figure(301, 'Which configurations went into the fit?',
                 f'{a} embedded configurations plus {b} groups from the CSV made {old} in v2.1.3. '
                 f'The corrected v2.2.3 scripts excluded {excluded} and used {new}.')
    fig.text(16, 32, 'Which configurations counted?', size=24, bold=True)
    for x, n, label in ((126, a, 'Embedded in code'), (354, b, 'Groups from CSV')):
        fig.box(x - 100, 54, 200, 65, TRACK, radius=5)
        fig.text(x, 82, str(n), size=24, bold=True, anchor='middle')
        fig.text(x, 106, label, size=18, anchor='middle')
        fig.line(x, 119, x, 136, MUTED, 2)
    fig.line(126, 136, 354, 136, MUTED, 2)
    fig.line(240, 136, 240, 153, MUTED, 2)
    fig.box(42, 153, 396, 39, 'none', stroke=INK, weight=1.5, radius=5)
    fig.text(240, 179, f'v2.1.3 default: {old} configurations', bold=True, anchor='middle')
    fig.line(105, 193, 105, 246, MUTED, 2)
    fig.line(99, 239, 105, 246, MUTED, 2)
    fig.line(111, 239, 105, 246, MUTED, 2)
    fig.text(124, 225, f'Exclude {excluded} configuration groups', size=18, color=MUTED)
    fig.box(42, 248, 396, 39, TEAL, radius=5)
    fig.text(240, 274, f'v2.2.3: {new} in both entry points', bold=True, anchor='middle', color='#ffffff')
    return {'configuration-counts.svg': fig}
