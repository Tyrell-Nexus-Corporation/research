# How we tested fresh verification

## One change between reviews

We tested a practical interpretation of Google Cloud's first pattern: does taking away the builder's conversation help the same model find a demonstrable defect? A fresh review and a self-review saw **the same code and the same evidence**. The only extra messages in self-review were the original implementation request and the model's actual reply, including its one-sentence handoff. Both arms used the same system instruction and final review message. A new request to the inference server started every review; no arm inherited hidden reasoning or a previous review.

The [local protocol](evidence/protocol.md) fixed the design, scoring rule, exclusions, and stopping rule before the first builder call. The opening record in the [run log](evidence/run.jsonl) identifies the protocol, prompts, fixtures, and scorer by file hash. That establishes what we ran; it is not an independently timestamped preregistration. Unrelated requests about a color tested the transport and output format. We did not use benchmark items for tuning. We followed the [publication charter](../../../../CHARTER.md) by preserving all completed calls, separating repeated measurements from the patch count, and labeling the study's review status separately from execution.

## What the model built

We wrote ten short Python change requests with bounded integer outputs. They cover run counting, tied maxima, rounding, adjacent windows, rising runs, lower medians, inclusive thresholds, incomplete pairs, duplicate removal, and stop markers. Each request adds an `evaluate(xs)` function to a small module. A builder receives the requirement, two public test cases, and an existing helper that it must use but may compensate for. It returns a single Python expression and a short implementation note. The harness places that exact expression in the patch. It does not insert a bug after the model finishes.

Each family has two helper versions. One has a chosen edge-case error; the other has the intended behavior. The branches need not produce one defective patch apiece: the builder can work around a bad helper or make a mistake with a good one. We therefore classified the **resulting function**, rather than using the helper label as the answer key. A helper mistake is in scope when the new API exposes it. This makes the tasks tests of integration behavior, not a sample of spontaneous mistakes in newly written lines.

The valid inputs are all lists of zero to four integers drawn from zero through three. The [reference implementation](evidence/tasks.py) gives the expected integer for every one of those 341 inputs per family. The [checker](evidence/oracle.py) executes each delivered expression against every input in a resource-limited process after restricting its Python syntax. It records incorrect values, exceptions, and wrong types. “Clean” means correct throughout this domain, not safe or correct for arbitrary Python objects. [Control tests](evidence/test_pilot.py) include a hand-worked failing example per helper pair and verify that both control implementations pass the visible tests.

Under both conditions the reviewer sees the original helper, the unified diff, the requirement, and expected and observed results for the visible tests. It cannot run additional tests or inspect files. The reference implementation, helper version labels, hidden expected outputs, other reviews, and sample balance never enter its messages. A demonstration is a list and an expected integer, not executable reviewer code. A rejection earns detection credit only when that example **actually fails** the delivered patch. A rejection on a correct patch is always a false alarm. A reviewer can therefore suspect the right bug without earning credit for demonstrating it.

## Pairing, budget, and analysis

The [runner](evidence/trial.py) shuffles builds and review order using fixed seeds. Each patch gets one review in each arm at each of two decoding seeds. For a given patch and repetition, both arms get the same seed. Which arm runs first is balanced, then reversed for the other repetition. There is one server slot, no concurrent study calls, and no prompt caching requested. Each completion has a 256-token ceiling and the same sampler settings. Self-review consumes a longer input by design; equal output limits are not equal total compute. Actual token counts and timings are in the log.

We report proved catches on defective patches, any rejection of a correct patch, and paired disagreements. A second seed is a repeat, not a second independent patch. Our advance decision rule required more demonstrated defects **in both repetitions** with no increase in false alarms in either. We also report the range after omitting one family at a time. That tests sensitivity to this particular task mix; it is not a confidence interval for real projects. We make no population-level significance or equivalence claim. See the [per-patch outcomes and denominators](evidence/results.json).

## What actually ran

The run lasted 260.383 seconds, from 05:16:55 to 05:21:15 UTC on November 22, 2026. Of 20 scheduled builder calls, seven returned an expression that did not call the required helper, two reached the 256-token limit, and one returned invalid Python. Ten qualified, three defective and seven clean. One builder worked around the faulty adjacent-pairs helper and produced a clean patch; we scored it as clean. One defective patch failed a visible test; the other two passed both. All 40 scheduled reviews of the qualifying patches returned a verdict. We did not retry failed builds or replace missing families.

| Stage | Calls | Input tokens | Generated tokens | Total call time |
| --- | ---: | ---: | ---: | ---: |
| Builder | 20 | 5,380 | 2,108 | 110.647 s |
| Fresh review | 20 | 7,414 | 1,338 | 78.531 s |
| Self-review | 20 | 14,050 | 1,004 | 70.075 s |

The server reported zero cached prompt tokens on every study call. The durations are observations, not a speed benchmark. The response grammar put the verdict before the example and explanation; reviewers could not run a trial input before committing to that verdict. A different output order, reasoning budget, or access to a test runner might change the result.

## Replay without a model

On Linux, Python 3.11 or newer is sufficient; no Python packages or model downloads are required. Run from the study directory:

```sh
python3 -B evidence/test_pilot.py -v
python3 -B evidence/analyze.py evidence/run.jsonl --check evidence/results.json
python3 -B evidence/crosscheck.py
```

Replay reconstructs the patches and visible messages, executes all in-domain inputs, and regrades the saved reviewer answers. It checks pair order, seed, role, message and packet hashes, response budgets, and the frozen protocol files before comparing results. The server is not involved in offline scoring.

The [second calculation](evidence/crosscheck.py) uses separate reference functions and tallies the raw replies without calling the main scorer. It shares the restricted Python execution helper, so it checks the expected answers and counts, not the Python runtime itself. It is a cross-check by the same research team, not external replication.

## Repeat the inference

We used the local Gemma 4 E4B instruction GGUF, Q4_K_M, with the file digest and upstream revision in the [source notes](sources.md). The study engine was standalone `llama-server`, build `b12110-cd959bae99`, on an AMD Radeon 890M Vulkan device. The host ran Linux `7.3.4-arch1-2` and Python `3.14.9`. Hermes Agent Desktop orchestrated the work; it was **not** the reviewer. The local model used no cloud service and no fallback.

Start an unused loopback port with the pinned GGUF. The example uses the port and settings of our run:

```sh
llama-server --offline --host 127.0.0.1 --port 49617 \
  --model "$GGUF" --alias gemma-4-E4B-it-Q4_K_M \
  --ctx-size 4096 --parallel 1 --device Vulkan0 --gpu-layers 99 \
  --no-mmproj --no-webui --cache-ram 0 --jinja --reasoning off --reasoning-budget 0
```

With the server running, use a **new** output filename:

```sh
python3 -B evidence/trial.py "$HOME/fresh-verifier-repeat.jsonl" --port 49617
python3 -B evidence/analyze.py "$HOME/fresh-verifier-repeat.jsonl"
```

The runner uses `/apply-template` to render the role messages and `/completion` with a JSON grammar active from the first output token. Chat-completion canaries sometimes used the token allowance on non-answer text, even when reasoning was requested off; we did not use that path for any trial. Only ordinary visible JSON is in the study record. Run `analyze.py` with `--verify-render-port 49617` to check every rendered prompt and generation-payload hash without sampling. Exact sampled text need not match on other hardware or runtime versions. The offline replay, by contrast, should match the archived numbers exactly.

## Follow-up: verify an objection before blocking

The [follow-up protocol](witness-followup/protocol.md) starts from the original log without changing it. The [checker](evidence/witnesses.py) rebuilds the candidate, validates the proposed input, and reports the observed, claimed, and contract-required values. It will not run reviewer-supplied code. A passing example is not a certificate for the patch. Try the same assertion against the clean and defective duplicate-removal patches:

```sh
python3 -B evidence/witnesses.py --item 16 --input '[3,3,1]' --expected 3
python3 -B evidence/witnesses.py --item 17 --input '[3,3,1]' --expected 3
```

Both require `4`. Item 16 returns `4`, so the example does not support blocking it. Item 17 returns `1`, so the input proves a defect even though the reviewer predicted `3`. The checker's exit status reports whether the command ran; read `block_on_this_evidence` for the decision.

To repeat the follow-up inference rather than score the archived replies, use the same server and weights as above and a new output file:

```sh
python3 -B evidence/retry_witness.py "$HOME/witness-retry-repeat.jsonl" --port 49617
python3 -B evidence/score_retries.py "$HOME/witness-retry-repeat.jsonl"
```

Retry messages always contain the original public tests, the initial review packet, and the reviewer's exact previous reply. Only the execution-detail fork adds the patch's actual output, or an out-of-domain notice. Neither fork receives the independently computed correct output. To check every submitted example and rebuild the published follow-up tally without starting a model:

```sh
python3 -B evidence/test_witnesses.py -v
python3 -B evidence/score_retries.py witness-followup/run.jsonl --check witness-followup/results.json
```
