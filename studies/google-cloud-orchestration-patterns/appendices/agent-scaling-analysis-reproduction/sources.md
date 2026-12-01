# Source evidence

Sources were inspected on 2026-11-21. The links below identify fixed commits rather than a moving default branch.

## Target and acknowledged correction

The reproduction guide identifies the six-benchmark target as 260 configurations, training R² 0.463, and mean five-fold R² 0.373.[1]

The changelog states that the original release included configurations designated as out of sample and that the corrected release restores the intended analysis set.[2] This acknowledgement is why the correction is not presented as our discovery.

## Executed code

The original analysis asserts 270 rows.[3] The corrected analysis filters the additional model's rows before asserting 260.[4] Our independent input count and actual process outputs are in the [evidence summary](evidence/summary.json).

These sources support a claim about the released computation. They do not independently establish the accuracy of the underlying model outputs. No source is treated as verified merely because its authors state a result.

## Sources

[1] https://github.com/ybkim95/agent-scaling/blob/8673d6a8d5a764a07b08e4283492380d80257223/REPRODUCTION.md — Agent Scaling v2.2.3 reproduction guide

[2] https://github.com/ybkim95/agent-scaling/blob/8673d6a8d5a764a07b08e4283492380d80257223/CHANGELOG.md — Agent Scaling release corrections

[3] https://github.com/ybkim95/agent-scaling/blob/358d67e24c616073127ce1a8b78d4b632162848c/scripts/extended_mixed_effects_6benchmarks.py — Original v2.1.3 analysis script

[4] https://github.com/ybkim95/agent-scaling/blob/8673d6a8d5a764a07b08e4283492380d80257223/scripts/extended_mixed_effects_6benchmarks.py — Corrected v2.2.3 analysis script
