# Source and evidence notes

## The claim we tested

YK Sugi's November 19, 2026 Google Cloud article recommends giving the verifier a fresh thread. It says that “Self-review can still be fine for small changes, or when tests give feedback.”[1] The [same-author cross-post](https://medium.com/google-cloud/5-agent-orchestration-patterns-backed-by-research-54be9f79171d) labels the X post as the original. These are two copies of one recommendation, not two independent sources. Google Cloud is the interested publisher. Its article supplies the question, not the outcome of our test. We tested its first pattern only, using deliberately small changes with test feedback; we did not evaluate Antigravity or Claude Code. The [main article](../../README.md#1-give-the-reviewer-a-fresh-conversation) describes the cited reasoning and self-preference papers.

## What identifies the model and engine

The file manifest for `lmstudio-community/gemma-4-E4B-it-GGUF` at revision `99210a71094c6aa8559f764e0cadedd7d89de94d` lists `gemma-4-E4B-it-Q4_K_M.gguf` with SHA-256 `0ffb122c8b6921f13cbc34186e052524d0b5803b17f4867b7197a561400b3770`.[2] We hashed the local file that the inference server reported loading. It matched. The server reported `b12110-cd959bae99`; the upstream source revision resolves to `cd959bae99ff4bed22bef2604f45241c09bbb8c8`.[3] A matching revision does not prove a binary was built reproducibly. The native server response identified the same model alias on every study completion. All external materials were checked November 22, 2026.

## Primary experimental evidence

- [Protocol](evidence/protocol.md), [fixtures and independent reference functions](evidence/tasks.py), and [public prompts, schema, and settings](evidence/trial.py): what we specified before generating patches.
- [Run record](evidence/run.jsonl): chronological builds and reviews, actual visible model replies, prompt hashes, UTC timestamps, per-call token counts, and exhaustive patch classifications. The builder's short handoff is part of the experimental treatment. It is not a reconstruction of a personal conversation.
- [Executable scoring rules](evidence/oracle.py), [control tests](evidence/test_pilot.py), and [replay program](evidence/analyze.py): how a reader can check a claimed defect without trusting a second language model.
- [Computed results](evidence/results.json): item-level scores, paired disagreements, false alarms, exclusions, sensitivity to task family, and resource use. These come from our run, not the article or the model distributor.
- [Follow-up responses](witness-followup/run.jsonl) and [decision-level evidence](witness-followup/results.json): 38 new model calls continuing the original reviews. The [follow-up protocol](witness-followup/protocol.md) records the two retry conditions. The [example checker](evidence/witnesses.py) distinguishes a claim that passes its test from a real failure with a misstated expected value.

## Rights and review

The prompts, fixtures, and reference implementations were written for this experiment. There is no participant, customer, or production code. Original study code is MIT; original text and the study-authored evidence compilation are CC BY 4.0 to the extent the contributors hold rights. Model responses are identified as model-generated. No model weights, upstream templates, or article bodies are redistributed. Third-party materials retain their own terms. No human approval, outside review, or peer-review status is implied by the automated checks.

## Sources

[1] https://x.com/googlecloud/status/2123428849262248255 — YK Sugi, Google Cloud: 5 agent orchestration patterns backed by research

[2] https://huggingface.co/api/models/lmstudio-community/gemma-4-E4B-it-GGUF/revision/99210a71094c6aa8559f764e0cadedd7d89de94d?blobs=true — LM Studio Community: pinned Gemma GGUF file manifest

[3] https://api.github.com/repos/ggml-org/llama.cpp/commits/cd959bae99ff4bed22bef2604f45241c09bbb8c8 — ggml-org: llama.cpp source revision
