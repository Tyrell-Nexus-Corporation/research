"""Keep the leaderboard loss and the change in benchmark means on their own scales."""

from pathlib import Path

from scripts.figure_svg import INK, MUTED, RUST, TEAL, TRACK, Figure, result


def coding(study: Path) -> Figure:
    rates = result(study, 'evidence/cooper-results.json')['leaderboard_percent_solo_then_coop']
    fig = Figure(292, 'Fewer successes with two coders',
                 'Each bar is the relative drop from that model’s own solo success rate on '
                 'CooperBench, using the five original leaderboard entries.')
    fig.text(16, 32, 'Fewer successes in pairs', size=25, bold=True)
    fig.text(16, 61, 'Relative drop from each model’s solo success rate', size=18, color=MUTED)
    left, width = 202, 250
    for i, (model, (solo, pair)) in enumerate(rates.items()):
        loss = (solo - pair) / solo
        if not 0 <= loss <= 1:
            raise ValueError(f'{model}: this drop-only scale cannot show {loss}')
        y = 91 + i * 36
        end = left + width * loss
        fig.text(16, y + 7, model, size=19)
        fig.box(left, y - 4, width, 8, TRACK)
        fig.box(left, y - 4, round(end - left, 3), 8, RUST)
        fig.text(round(end + 7, 3), y - 7, f'{loss:.1%}', size=18, bold=True)
    for x, text in ((left, '0%'), (left + width / 2, '50%'), (left + width, '100%')):
        fig.line(x, 258, x, 264, MUTED)
        fig.text(x, 284, text, size=17, anchor='middle', color=MUTED)
    fig.line(left, 258, left + width, 258, MUTED)
    return fig


def finance_planning(study: Path) -> Figure:
    cells = {(r['team'], r['dataset']): r['relative_percent'] for r in result(study)['comparisons']}
    fig = Figure(311, 'The same team design on two benchmarks',
                 'Left of zero is a loss on PlanCraft; right of zero is a gain on finance. '
                 'Both halves use the same percentage scale. Each value compares the team and solo means.')
    fig.text(16, 32, 'Finance gains, planning losses', size=25, bold=True)
    fig.text(16, 61, 'Relative change from the single-agent mean', size=18, color=MUTED)
    center, scale = 307, 1.48
    fig.text(16, 96, 'Team design', size=18, bold=True)
    for x, label in ((229, 'PlanCraft'), (385, 'Finance')):
        fig.text(x, 96, label, size=18, bold=True, anchor='middle')
    fig.line(16, 106, 464, 106)
    fig.line(center, 113, center, 279, INK, 1.5)
    for i, team in enumerate(('centralized', 'decentralized', 'hybrid', 'independent')):
        y = 130 + 42 * i
        fig.text(16, y + 8, team.capitalize(), size=19)
        for dataset, x, color in (('plancraft-test', 229, RUST), ('finance-agent', 385, TEAL)):
            value = cells[team, dataset]
            if not -100 <= value <= 100:
                raise ValueError(f'{team}/{dataset}: value outside plotted range')
            width = round(abs(value) * scale, 3)
            fig.text(x, y, f'{value:+.1f}%'.replace('-', '−'), size=18, anchor='middle', color=color, bold=True)
            fig.box(center - width if value < 0 else center, y + 6, width, 8, color)
    fig.line(center - 100 * scale, 279, center + 100 * scale, 279, MUTED)
    for x, label, anchor in ((center - 100 * scale, '−100%', 'middle'), (center, '0', 'middle'),
                             (center + 100 * scale, '+100%', 'end')):
        fig.line(x, 279, x, 284, MUTED)
        fig.text(x, 302, label, size=17, anchor=anchor, color=MUTED)
    return fig


def draw(study: Path) -> dict[str, Figure]:
    return {'cooperbench-pairs.svg': coding(study), 'finance-and-planning.svg': finance_planning(study)}
