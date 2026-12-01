# Pre-execution analysis check

Scope: test the release maintainers' claim that the corrected analysis reproduces the documented N=260 regression while release v2.1.3 does not. This is computational reproduction from released observations, not independent collection of LLM outputs. The expected discrepancy and correction were known from the authors' changelog before this check; no blind or preregistered claim is made.

Fixed versions: v2.1.3 (358d67e24c616073127ce1a8b78d4b632162848c) and v2.2.3 (8673d6a8d5a764a07b08e4283492380d80257223). Use unchanged released analysis scripts and data. Do not install or run the LLM experiment framework.

Primary checks: the corrected reconstruction has 260 configurations; the older default has 270. The corrected six-benchmark training R2 rounds to 0.463 and its seeded five-fold mean cross-validation R2 to 0.373. A mismatch in row count or rounded metrics contradicts the corresponding reproduction claim. Preserve failures rather than changing targets. A discrepancy is not automatically evidence that the underlying paper is false.

Use the analysis package versions in the released uv.lock with Python 3.12. Run scripts with no inherited credentials and no network. Preserve stdout, stderr, exit status, input hashes, dependency versions, and timestamps. Compare default releases; do not attribute every numerical difference solely to row selection because the older release also has a different score for the excluded model.

Boundary: use of released outcomes and upstream analysis code does not independently establish measurement accuracy, causality, generalization, or which architecture works best. Configuration-level cross-validation is not a test of choosing among complete unseen architecture groups. Do not infer that a matching number establishes the broader claims.
