"""Render the study figures from saved results; --check compares without writing."""

import argparse
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='fail on a missing or stale SVG')
    args = parser.parse_args()
    stale = False
    for recipe in sorted((ROOT / 'studies').rglob('figures/plot.py')):
        folder = recipe.parent
        figures = run_path(str(recipe))['draw'](folder.parent)
        for filename, figure in figures.items():
            path = folder / filename
            expected = figure.svg().encode('utf-8')
            if args.check:
                matches = path.is_file() and path.read_bytes() == expected
                print('OK' if matches else 'STALE', path.relative_to(ROOT))
                stale |= not matches
            else:
                path.write_bytes(expected)
                print('Wrote', path.relative_to(ROOT))
    return int(stale)


if __name__ == '__main__':
    raise SystemExit(main())
