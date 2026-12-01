# Evidence access and reproducibility

This release contains the material needed to inspect the article’s calculations and replay its completed local experiments and stopped hosted pilot. It does not contain account credentials, private conversations, machine configuration, or every operational log.

## Available evidence

| Investigation | Available material | What replay establishes |
| --- | --- | --- |
| Published finance, planning, and coding comparisons | Versioned source URLs and hashes, numerical outputs, analysis scripts | The reported calculations from the specified inputs, not independent validation of the authors’ underlying scores |
| Fresh review and failing-example follow-up | Synthetic tasks, exact local observations, protocols, scorers, and separate cross-checks | Reconstructed patches, original witnesses, counts, and decisions within the declared input domains |
| SQLite candidate selection | Synthetic fixtures, exact visible and hidden records, locked choices, code, and separate tally | Selection and qualification from saved timings; correctness can be re-executed without pretending new timings are identical |
| Hosted specialist review | All scheduled positions, original report text and finish reasons, missingness, scalar identity/usage observations, exact judge packets and final responses, code, and tables | The published privacy-projected analysis, without new inference or subjective reassessment |

The [methods](methods.md) give the commands and limitations for each investigation. Third-party papers, model weights, and complete upstream datasets are linked rather than redistributed. The earlier agent-scaling release check includes its upstream license notice.

Our original fixtures and analysis code use MIT; our writing, annotations, and figures use CC BY 4.0, subject to the [license](../../LICENSE.md). Saved model responses are labeled as model-generated evidence, not human-authored text. We assert no exclusive copyright in purely machine-generated output or rights in third-party material; applicable provider and source terms are not overridden by this repository’s licenses.

## Hosted evidence projection

The [hosted public-data directory](appendices/specialist-review-comparison-v2/public-data/) preserves every scheduled position. No invalid report or missing position is dropped. Original report text and judge responses are not repaired. Provider generation identifiers become labeled SHA-256 fingerprints, preserving distinctness without publishing the raw identifiers. The formula is `SHA256(b"review-export-generation\0" + identifier.encode("utf-8"))`, with no secret key. This is pseudonymization, not anonymity: a provider or anyone holding an original identifier can calculate the link. Native usage attribution maps are omitted; numeric usage counters and scientific result fields are unchanged.

The [manifest](appendices/specialist-review-comparison-v2/public-data/manifest.json) links exported files to their source-byte hashes and documents transformations. It checks consistency with this version, not independent authenticity of the supplier. Git commit/version references identify the public snapshot.

Raw API error bodies, account metadata, native event streams, private authorization records, local configuration, working notes, and operational review transcripts are withheld. Original captures and judgments remain preserved privately. The public copy cannot independently re-attest provider transport, native response identifiers, billed charges, or directory-sync history. Those limits apply even when numerical replay passes.

The [public protocol](appendices/specialist-review-comparison-v2/protocol.md) is an editorial excerpt of the pre-execution record. It retains the scientific design, outcome definitions, stopping rule, and interpretation limits, while omitting private coordination and account details. Its source hash is recorded. The original is unchanged; this is not an independently timestamped preregistration.

## Development history

The hosted pilot used new cases after earlier exploratory runs and interface-validation failures. Those earlier runs encountered transport and attribution problems, output-format incompatibilities, false blocks, and disagreements between judge output and parser expectations. They informed prospective capture and scoring changes before the new trial; they are not pooled into its results or regraded under its rules.

A single revised-contract calibration matched six authored outcome labels. This demonstrated narrow interface compatibility, not general judge accuracy. The final pre-launch apparatus also received an automated independent review. Its disposition was `no_unresolved_blockers`; earlier blocking verdicts remain historical facts. None of that is human editorial approval or formal peer review of the results.

The current pilot stopped at its declared eight-failure limit. Its incomplete comparison is reported as such. Publishing the record neither fills missing positions nor authorizes resampling, and no financial hold is treated as settled by this release.
