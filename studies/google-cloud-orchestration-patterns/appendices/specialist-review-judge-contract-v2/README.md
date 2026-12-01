# Claim adjudication contract

[contract.py](contract.py) defines the request schema, literal parser, and executable evidence checks used by the hosted specialist pilot. The contract distinguishes a correct concern from a correct original demonstration.

Each claim is bound to its exact text, candidate sources, requirement, and input domain. A response must repeat the binding and literal quotes and provide separate judgments for the core mechanism and the breadth of its trigger. A supplied supporting input must actually fail within the declared domain. A passing counterexample must actually pass and contradict the stated trigger.

## Outcomes

- **Full:** correct core, sound trigger, a same-cause failing support, and no contradictory counterexample.
- **Partial:** correct core with an overbroad trigger, supported by a failure and a passing counterexample.
- **Invalid:** an established substantive error or incorrect trigger.
- **Unresolved:** uncertainty, insufficient support, or conflict with executable evidence.
- **Missing or invalid judgment:** an absent or unusable measurement, not proof that the claim is wrong.

Judge-supplied inputs confirm recognition only. Original demonstration credit requires the reviewer’s own unchanged example and correct expected answer for that same finding. The parser does not unwrap, coerce, or repair responses. These checks cannot mechanically establish the judge’s causal interpretation.

## Calibration and scope

One tool-free live calibration matched all six authored expectations: two full, one partial, two invalid, and one unresolved. That is a single small interface check, not six independent trials or an estimate of broad judge accuracy. Original failed validation records and their unresolved outcomes were not replaced by this calibration.

The [hosted pilot](../specialist-review-comparison-v2/README.md) reports the substantive results. Its [public-data manifest](../specialist-review-comparison-v2/public-data/manifest.json) and replay preserve the original judged claims. The [evidence-access note](../../evidence-access.md) explains what operational material is withheld and which attestations cannot be independently repeated from the public projection.
