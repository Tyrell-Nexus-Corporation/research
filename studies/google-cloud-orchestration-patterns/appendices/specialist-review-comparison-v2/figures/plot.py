"""Known false blocks and unknown correct-case panels, from the frozen saved analysis."""

import json
from pathlib import Path
from typing import cast

from scripts.figure_svg import INK, PAPER, RULE, RUST, TRACK, Figure


def draw(study: Path) -> dict[str, Figure]:
    data = cast(dict[str, object], json.loads((study / 'results.json').read_text()))
    models: dict[str, dict[str, object]] = {}
    for row in cast(list[dict[str, object]], data['models']):
        key = row['model']
        assert isinstance(key, str)
        models[key] = row
    fig = Figure(390, 'Correct code still drew blocks',
                 'Each row covers twelve repaired-case panels. B means at least one raw block; '
                 'N means no raw block; a question mark means unknown, not clear. '
                 'Each segment is labeled by its meaning and count, not by color alone.')
    fig.text(16, 32, 'Correct code still drew blocks', size=24, bold=True)
    fig.text(16, 58, 'Four reviewers per panel; 12 correct twins per row', size=17)
    left, width = 146, 300
    for model, label, top in (('gemma', 'Gemma 4 31B', 92), ('nemotron', 'Nemotron 3 Super', 220)):
        record = models[model]
        blocks = cast(dict[str, object], record['repaired_false_blocks'])
        total = cast(dict[str, object], record['C'])['pairs']
        assert type(total) is int and total == 12
        fig.text(16, top, label, size=21, bold=True)
        for arm, y in (('generalist', top + 20), ('specialist', top + 62)):
            blocked = blocks[arm]
            unknown = blocks['unknown_' + arm]
            assert type(blocked) is int and type(unknown) is int
            no_block = total - blocked - unknown
            assert min(blocked, unknown, no_block) >= 0
            fig.text(16, y + 23, 'Generalists' if arm == 'generalist' else 'Specialists', size=19)
            offset = left
            for count, prefix, color, text_color in (
                    (blocked, 'B', RUST, PAPER), (no_block, 'N', TRACK, INK), (unknown, '?', PAPER, INK)):
                if not count:
                    continue
                span = width * count / total
                fig.box(offset, y, span, 32, color, stroke=RULE)
                fig.text(offset + span / 2, y + 22, prefix + str(count), size=18,
                         bold=True, anchor='middle', color=text_color)
                offset += span
            assert offset == left + width
    fig.line(16, 320, 464, 320)
    fig.text(16, 346, 'B = blocked   N = no raw block   ? = unknown', size=18)
    fig.text(16, 373, 'No raw block does not mean four valid approvals.', size=17)
    return {'correct-case-decisions.svg': fig}
