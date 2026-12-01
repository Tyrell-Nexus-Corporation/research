# Source notes for the five orchestration patterns

The original source checks date from 2026-11-22. References 2 through 12 are the eleven research works linked in Google Cloud’s post. The remaining references are data, an author manuscript, and two human replication studies. Two copies of one table count as one body of evidence. Our later hosted pilot is dated separately below.

## What Google Cloud claimed

YK Sugi, a Google Cloud developer relations engineer, published the article on the Google Cloud account on 2026-11-19. The five patterns and the example prompts are the author’s recommendations.[1] The author describes them as “building blocks” rather than strict rules. We checked the full article rather than inferring its contents from the preview. The [same-author cross-post](https://medium.com/google-cloud/5-agent-orchestration-patterns-backed-by-research-54be9f79171d) explicitly identifies the X post as the original. This is vendor guidance, not an experiment comparing the five prompts.

## Separate the builder and the verifier

- **Huang et al., v2, abstract and intrinsic self-correction experiments.** The intervention was revising a reasoning answer without external feedback. A model could change an initially correct answer to an incorrect one.[2] The comparison is not a code reviewer with access to tests versus the same reviewer in a fresh thread.
- **Panickssery et al., v1, abstract and experiments on recognition and preference.** An evaluator could recognize its own model’s writing and rate it favorably relative to human comparisons.[3] The proposed mechanism need not disappear when conversation history is removed; a new thread can still use the same model.

## Split work into lanes

- **Khatua et al., CooperBench v2, sections 2–4 and [Appendix C](https://arxiv.org/pdf/2601.13295v2).** Feature pairs were deliberately constructed to present coordination problems. The abstract says “on average 30% lower success rates.” Table 5 in the PDF gives five model counts, a pooled row, and a separate measure of retention across difficulty levels.[4] We used the PDF’s table label because experimental HTML and PDF figure numbering can differ. The [calculation](evidence/cooper-results.json) preserves the printed pooled row as well as the sum of the displayed model rows.
- **CooperBench project, Detailed Results.** The benchmark’s [public leaderboard](https://cooperbench.com/leaderboard) defines success as both features passing after merging. We used the displayed success percentages for the paper’s five models, all using OpenHands, from the [pinned site source](https://github.com/cooperbench/website/blob/97dbb0aba7dd9eedf3edc92e834a9906ef474256/src/pages/leaderboard.astro).[17] Its column labeled “Gap” subtracts percentages. We computed proportional losses ourselves rather than treating that column as a relative percent. We did not verify individual patches, evaluate later models, or assume this website revision was identical to the authors’ original analysis.
- **Kim et al., Nature Machine Intelligence, Results, “MAS exhibits domain-dependence with architectural variation,” Figures 1–2, and Data availability.** The journal compares four team architectures with a single-agent baseline under matched compute ceilings. It reports centralized finance means of 0.631 versus 0.349, and losses for all four PlanCraft architecture means.[5] The [fixed repository data](https://github.com/ybkim95/agent-scaling/blob/8673d6a8d5a764a07b08e4283492380d80257223/data/Source_Data_Fig1_Fig2.csv) contain configuration scores, not per-instance evidence for these two benchmarks.[13] The publisher labels its download “Source Data Figs. 1 and 2.”[16] The two files have identical bytes. Neither shows that task separability alone caused the difference.
- **Han Li et al., v1, section 4.1 and Table 3.** In the 100-task bounded SWE-bench Verified comparison, concurrent versus sequential task pass rates were 71% versus 71% for Codex, 59% versus 83% for Claude Code, and 59% versus 77% for Kimi Code. The study also reports gains on some long-horizon work.[6] It tested a policy that allowed dynamic delegation, not mandatory parallelism or the article’s fixed folder assignment. These are the paper’s numbers; we did not rerun its agents.

## Try several candidates and test them

- **Yujia Li et al., AlphaCode v1, sections 4.4–5.1.** AlphaCode sampled many contest programs, filtered them by behavior, and clustered candidates before submission.[7] This is evidence for search and selection in a contest setting. It does not measure the effect of five independent coding agents on a repository change.
- **Brown et al., v3, abstract, sections 2–4, and Appendix B.** The SWE-bench Lite figure is *coverage*: at least one of the sampled solutions passed. The authors report 15.9% with one sample and 56% with 250 for DeepSeek-Coder-V2-Instruct. They also checked flaky test suites. For tasks without an automatic verifier, their main text discusses a selection plateau around 100 samples; the abstract uses the broader “several hundred samples.”[8] Neither figure is a universal selection limit. No verifier means no automatic way to turn all observed coverage into chosen solutions.

## Use a council of models

- **Wang et al., v1, Mixture-of-Agents method and benchmark results.** Models in later layers see and synthesize earlier answers. The authors report a higher AlpacaEval 2.0 score than GPT-4 Omni in that setting.[9] Synthesis of answers is not anonymous voting on designs.
- **Verga et al., v2, panel evaluation across three judge settings.** The authors used judges from different model families to score outputs and compared them with single judges on six datasets.[10] This tests a judging method, not the design proposals, final merge, or usefulness of a logo to its audience. Together the two papers motivate parts of the council workflow; neither tests the whole sequence.

## Give reviewers different jobs

- **Porter, Votta and Basili, IEEE Transactions on Software Engineering, June 1995.** The original outcome was human detection of faults in requirements specifications.[11] In the authors’ [archived report](https://drum.lib.umd.edu/bitstreams/332d6328-bdce-4726-9102-e00bac748f9a/download), 48 graduate students worked in 16 teams of three. Table III reports scenario, checklist, and ad hoc results separately for two specifications. The conclusion describes an improvement of “roughly 35%” over ad hoc or checklist methods.[15] This is neither 35 percentage points nor a measured improvement for AI code reviewers.
- **Two follow-ups with different populations.** Porter and Votta’s replication with 18 professional developers also found a scenario advantage.[18] Sandahl and colleagues’ extended replication with 24 undergraduates used a broader definition of a defect; it did not find significant support for scenario superiority.[14] A positive result and an inconclusive replication on human requirements inspection do not settle a question about AI patch review.
- **Chan et al., ChatEval v1, section 4.1 and Table 3.** Two agents took turns over two discussion rounds in the role ablation. Accuracy was 53.8% for a single judge, 53.8% for two identically prompted judges, and 60% for two differently prompted judges. Agreement measured by kappa was 0.27, 0.25, and 0.33, respectively.[12] Thus identical roles were worse than diverse roles on both measures; compared with one judge, they tied on accuracy. The reviewers rated text responses. They did not inspect patches for faults or test a repeat-until-approval rule.

Our [November 28 hosted pilot](appendices/specialist-review-comparison-v2/README.md) tests a narrower transfer of the role idea: distinct functional focus assignments versus four generalists on synthetic code, with the complete checklist held constant. Its incomplete primary comparison and observed false blocks do not establish a useful specialist advantage. This is new evidence under those conditions, not a replication or refutation of the human inspection estimate, ChatEval, or the full repair-until-approval workflow. The [hosted methods](methods.md#hosted-review-role-pilot) explain these distinctions.

## Rights and availability

The original studies, post, website, and raw files remain at their sources under their own terms. This article includes our writing and scripts, a small number of attributed excerpts, and the numerical comparisons necessary to check the claims. We do not redistribute the cited teams’ manuscripts, patches, or task traces. Our local and hosted experiments use synthetic tasks; their appendices include model outputs and scoring records. Raw hosted errors and account identifiers are excluded from the [public evidence projection](evidence-access.md). See [methods](methods.md) for the exact inputs and replay commands.

## Sources

[1] https://x.com/googlecloud/status/2123428849262248255 — YK Sugi, Google Cloud: 5 agent orchestration patterns backed by research

[2] https://arxiv.org/abs/2310.01798v2 — Huang et al.: Large Language Models Cannot Self-Correct Reasoning Yet, v2

[3] https://arxiv.org/abs/2404.13076v1 — Panickssery et al.: LLM Evaluators Recognize and Favor Their Own Generations, v1

[4] https://arxiv.org/html/2601.13295v2 — Khatua et al.: CooperBench, v2, Appendix C

[5] https://doi.org/10.1038/s42256-026-01268-y — Kim et al.: Capable language models can outgrow the benefits of collaboration

[6] https://arxiv.org/html/2610.10263v1 — Han Li et al.: When Sub-Agents Work in Parallel, v1

[7] https://arxiv.org/abs/2203.07814v1 — Yujia Li et al.: Competition-Level Code Generation with AlphaCode, v1

[8] https://arxiv.org/html/2407.21787v3 — Brown et al.: Large Language Monkeys, v3

[9] https://arxiv.org/abs/2406.04692v1 — Wang et al.: Mixture-of-Agents Enhances Large Language Model Capabilities, v1

[10] https://arxiv.org/abs/2404.18796v2 — Verga et al.: Replacing Judges with Juries, v2

[11] https://doi.org/10.1109/32.391380 — Porter, Votta and Basili: Comparing detection methods for software requirements inspections

[12] https://arxiv.org/abs/2308.07201v1 — Chan et al.: ChatEval, v1

[13] https://github.com/ybkim95/agent-scaling/blob/8673d6a8d5a764a07b08e4283492380d80257223/data/Source_Data_Fig1_Fig2.csv — Kim et al.: Figure 1 and 2 source data at release v2.2.3

[14] https://link.springer.com/article/10.1023/A:1009724120285 — Sandahl et al.: An Extended Replication of an Experiment for Assessing Methods for Software Requirements Inspections

[15] https://drum.lib.umd.edu/items/96204769-6905-4196-b903-709ad81148ee — Porter, Votta and Basili: University of Maryland technical report, Table III and conclusions

[16] https://static-content.springer.com/esm/art%3A10.1038%2Fs42256-026-01268-y/MediaObjects/42256_2026_1268_MOESM2_ESM.csv — Kim et al.: journal source data for Figures 1 and 2

[17] https://github.com/cooperbench/website/blob/97dbb0aba7dd9eedf3edc92e834a9906ef474256/src/pages/leaderboard.astro — CooperBench project: source of the Detailed Results leaderboard at a fixed revision

[18] https://link.springer.com/article/10.1023/A:1009776104355 — Porter and Votta: A Replication Using Professional Subjects
