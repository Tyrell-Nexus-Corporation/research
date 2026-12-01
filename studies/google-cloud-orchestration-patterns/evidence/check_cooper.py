"""Check CooperBench Table 5 counts against the project's displayed success rates."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from statistics import mean

MODELS = ("gpt-5", "claude", "minimax", "qwen coder", "qwen")
LABELS = ("GPT-5", "Claude Sonnet 4.5", "MiniMax M2", "Qwen3-Coder-30B", "Qwen3-30B")


def leaderboard_rates(raw: bytes) -> dict[str, tuple[float, float]]:
    rates: dict[str, tuple[float, float]] = {}
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr\s*>", raw.decode(), flags=re.DOTALL):
        cells = [v.strip() for v in re.findall(r"<td\b[^>]*>([^<>]*)</td\s*>", tr)]
        if len(cells) != 4 or not cells[0].endswith(" (OpenHands)"):
            continue
        label = cells[0].removesuffix(" (OpenHands)")
        if label not in LABELS:
            continue
        if label in rates or not all(re.fullmatch(r"\d+(\.\d+)?%", v) for v in cells[1:3]):
            raise ValueError(f"Duplicate or malformed leaderboard row: {label}")
        solo, coop = (float(v[:-1]) for v in cells[1:3])
        if not (0 < solo <= 100 and 0 <= coop <= 100):
            raise ValueError(f"Invalid success rates: {label}")
        rates[label] = (solo, coop)
    if set(rates) != set(LABELS):
        raise ValueError("Missing one or more of the five original OpenHands rows")
    return rates


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("leaderboard", type=Path)
    args = parser.parse_args()
    data = args.pdf.read_bytes()
    board = args.leaderboard.read_bytes()
    rates = leaderboard_rates(board)
    text = subprocess.run(
        ["pdftotext", "-layout", "-", "-"], input=data, capture_output=True, check=True
    ).stdout.decode()
    table = text.split("Table 5 | Coordination retention by model.", 1)[1].split(
        "D. Prompt Optimization:", 1
    )[0]
    pattern = r"^\s*(gpt-5|claude|minimax|qwen coder|qwen|pooled)\s+(\d+)\s+(\d+)(?:\s+\d+\.\d+){3}\s+(\d+\.\d+)\s*$"
    rows = re.findall(pattern, table, flags=re.MULTILINE)
    if tuple(r[0] for r in rows) != (*MODELS, "pooled"):
        raise ValueError("Expected five model rows and one pooled row in Table 5")
    counts = {name: (int(solo), int(coop)) for name, solo, coop, _ in rows}
    s, c = (sum(counts[m][i] for m in MODELS) for i in (0, 1))
    ps, pc = counts["pooled"]
    drops = {m: 100 * (1 - counts[m][1] / counts[m][0]) for m in MODELS}
    print(json.dumps({
        "pdf_sha256": hashlib.sha256(data).hexdigest(),
        "counts_solo_then_coop": counts,
        "sum_of_model_rows_solo_then_coop": [s, c],
        "relative_drop_percent_by_model_from_counts": drops,
        "equal_model_mean_relative_drop_percent": mean(drops.values()),
        "relative_drop_percent_from_summed_counts": 100 * (1 - c / s),
        "relative_drop_percent_from_printed_pooled_counts": 100 * (1 - pc / ps),
        "printed_pooled_auc_retention": float(rows[-1][3]),
        "leaderboard_sha256": hashlib.sha256(board).hexdigest(),
        "leaderboard_percent_solo_then_coop": rates,
        "leaderboard_mean_drop_percentage_points": mean(a - b for a, b in rates.values()),
        "leaderboard_mean_relative_drop_percent": mean(100 * (1 - b / a) for a, b in rates.values()),
        "leaderboard_relative_drop_percent_from_means": 100 * (
            1 - sum(b for a, b in rates.values()) / sum(a for a, b in rates.values())
        ),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
