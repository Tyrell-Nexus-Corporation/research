# Sources and evidence for the selection experiment

## Where the question comes from

YK Sugi's [Google Cloud post](https://x.com/googlecloud/status/2123428849262248255), published November 19, 2026, recommends running the same task several times and letting a test or evaluation pick the winner. Under “3. Best of N,” the example specifies five subagents optimizing in separate worktrees. The [public article representation](https://api.fxtwitter.com/status/2123428849262248255) and [the author's cross-post](https://medium.com/google-cloud/5-agent-orchestration-patterns-backed-by-research-54be9f79171d) carry the full passage. They are copies of one vendor recommendation, not two studies. The post is the source of the question, not of our measurements.

Brown and colleagues' [Large Language Monkeys, version 3](https://arxiv.org/html/2407.21787v3) defines coverage in its abstract as “the fraction of problems that are solved by any generated sample.” Its SWE-bench Lite result concerns that measure for DeepSeek-Coder-V2-Instruct. The paper separately discusses selecting samples. We did not reproduce its benchmark, test its model, or infer a five-attempt success rate from its 250-attempt result. We checked these sources on November 22, 2026.

## What identifies the subject

The [pinned file manifest](https://huggingface.co/api/models/lmstudio-community/gemma-4-E4B-it-GGUF/revision/99210a71094c6aa8559f764e0cadedd7d89de94d?blobs=true) supplies the digest for `gemma-4-E4B-it-Q4_K_M.gguf`. Before the first study call the harness hashed the file actually reported by the server and checked the alias, context size, and single slot. The [public log](evidence/visible.jsonl) records the digest, server build and chat-template fingerprints, actual reported model, and token counts. The local server cannot route to another model. The [metadata](metadata.json) distinguishes the subject, research lead, and editorial roles.

## What permits a replay

- The [protocol](evidence/protocol.md), [fixtures and Python reference](evidence/fixtures.py), and [public runner](evidence/trial.py) define the task, prompts, budget, and available information. No inference on an earlier study was repeated here.
- The [public observations](evidence/visible.jsonl), [sealed choices](evidence/lock.json), and [hidden observations](evidence/hidden.jsonl) connect each selected ID to the exact response and timing rounds. A hidden duplicate refers to the first measurement of that exact SQL for that task.
- The [per-task results](evidence/results.json) report both availability and selection success for all three strategies. The [replay commands](methods.md#replay-the-recorded-run) use the archived timing observations, not new samples or a model acting as judge.

## Rights and interests

The schemas, fixtures, prompts, and measurements were made for this study. There are no participant, customer, or production records. Original code is MIT; original writing and the study-authored evidence compilation are CC BY 4.0 to the extent the contributors hold rights. SQL responses are labeled model-generated. We do not redistribute model weights, external article bodies, or private conversations. No complete human declaration of funding or material interests has been collected. See the [licensing policy](../../../../LICENSE.md).
