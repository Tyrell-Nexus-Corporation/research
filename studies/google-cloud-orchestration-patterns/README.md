# When does a second AI agent help? A check on Google Cloud’s five patterns

## Executive summary

For a small coding task, start with one agent, tests, and a chance to revise. There’s a case for adding agents when the work divides cleanly, but not for treating every extra reviewer or vote as an improvement. We checked the eleven papers behind [YK Sugi’s Google Cloud guide][s1], ran two local Gemma experiments, and added a hosted specialist-versus-generalist review pilot with Gemma and Nemotron.

1. **[Fresh review](#1-give-the-reviewer-a-fresh-conversation) showed no advantage on small patches with tests.** Both reviewers flagged the same three faulty patches. The fresh reviewer rejected more correct ones than self-review did. Check a reviewer’s failing example before blocking a change. We didn’t test high-stakes changes.
2. **[Splitting work](#2-split-work-that-can-be-done-separately) helped on finance questions but hurt on step-by-step planning.** Those were averages, not wins on every task. On overlapping code, all five models did worse in pairs. Split work when you can test each piece and how the pieces fit together. Otherwise, keep one owner.
3. **[Five independent attempts](#3-generate-alternatives-then-test-the-one-you-would-keep) beat one try but lost to revision.** On six database tasks, five tries produced a correct, fast enough query on three. The tests picked one on those same three. One try succeeded on two; revision succeeded on five but took longer. Try feedback first and check the chosen answer on unseen cases.
4. **[Model councils](#4-ask-a-council-of-models) are unproven for choosing designs.** The papers support combining or judging written answers. Neither tested whether users prefer designs that models voted on and merged. Use a council for options; ask intended users to compare the finalists.
5. **[Specialist roles](#5-give-reviewers-different-jobs) did not establish a useful improvement in our hosted pilot.** Specialists earned one extra original demonstration in each model’s eleven comparable cases, but the gains disappeared when scope-only partial credit counted. Correct patches still drew false blocks, and incomplete data withheld the primary comparison. Verify reviewers’ evidence rather than chasing unanimous approval; role labels alone are not a demonstrated improvement here.

## 1. Give the reviewer a fresh conversation

**Verdict: our trial did not support a fresh reviewer over self-review for small patches with test feedback.** That fits Sugi’s own exception. His recommendation to start fresh for consequential changes is still open: we didn’t test large or high-stakes changes. There is evidence for the concern behind his advice. [Models asked to reconsider without new evidence][s2] sometimes changed correct reasoning answers into wrong ones, and models can [favor their own model’s writing][s3]. Neither study shows that clearing the conversation fixes those problems.

We gave Gemma the same Python patch, requirement, and test results in two conversations. Only the self-review included the original request and Gemma’s reply. Of twenty patches Gemma attempted, ten were complete, valid Python that used the required helper function. By running every allowed input, we knew that three of the ten were defective. Both reviewers flagged all three in each of two rounds. Demonstrating a bug meant giving a failing input **and** the right expected answer. The fresh reviewer did that for one bug in each round; self-review did it for one bug in the first round and two in the second. In each round the fresh reviewer also rejected four of seven correct patches; the self-reviewer rejected two. Both rounds used the [same ten patches](appendices/fresh-verifier/README.md).

One self-review shows why we checked the reviewer’s example against the requirement. The function had to discard exactly one copy of the largest number, then sum the rest. For `[3, 3, 1]`, the self-reviewer predicted `3`. Cross out one `3` and the remaining numbers add to `4`. The correct patch returned `4`; the defective patch discarded *both* threes and returned `1`. Trust the reviewer’s expected answer and both patches look wrong. Check the requirement and you can tell them apart. [Example and follow-up decisions](appendices/fresh-verifier/witness-followup/decisions.md).

**What to do:** For a small change with tests, start with the builder’s own review. Before blocking on a reported behavior, run the reviewer’s example and check the expected answer against the requirement. Across the [40 review decisions](appendices/fresh-verifier/witness-followup/decisions.md), this ruled out all 12 false blocks. Of the 12 objections to faulty patches, five showed a failure as written; correcting the expected answer in the example above justified a sixth. If the example passes, ask for better evidence. It doesn’t clear the patch. Neither reviewer met our [rule for a win](appendices/fresh-verifier/evidence/protocol.md#scoring-and-decision), so keep any required independent review.

## 2. Split work that can be done separately

**Verdict: teams did better on finance questions and worse on sequential planning and overlapping code.** That supports trying a team when the pieces are independent. The studies didn’t test Sugi’s specific advice to give each agent its own folder.

[CooperBench][s4] gave two agents one feature each, then tested whether their features worked together. A single agent had to implement both. The benchmark deliberately paired features that could conflict. All five models in the paper did worse in pairs: on the [project leaderboard][s17], their mean success rate fell from **31.90% to 17.15%**, a loss of 14.75 percentage points.

Google quotes the paper’s “30% lower success rates.” Comparing the two leaderboard averages gives a 46.2% relative loss instead. The [other ways we checked](methods.md#exploratory-numerical-check-overlapping-coding-tasks) agree that pairs did worse, but we couldn’t establish how the authors arrived at 30%.

In [Kim and colleagues’ study][s5], a coordinator with workers averaged 63.11 points out of 100 on finance questions, against 34.89 for one agent. Google’s 80.8% gain matches the [journal’s rounded means](methods.md#planned-numerical-check-finance-and-planning). On PlanCraft, where the next action depends on earlier choices, that same team averaged about half the single agent’s score. Across all four team designs, we recovered the reported 39% to 70% planning losses from the [released scores][s13].

![All four team designs scored below one agent on PlanCraft and above one agent on finance. The centralized team gained the most on finance; independent workers lost the most on planning.](figures/finance-and-planning.svg)

Each bar compares team and solo averages across the same nine models. Of the 36 planning comparisons, one was a tie and none favored the team. On finance, teams lost four of 36 comparisons despite their higher averages. These [calculations](evidence/results.json) use the authors’ [journal data][s16], not new runs. The study compared different tasks; it didn’t change just how the work was divided.

A [separate study of 100 software issues][s6] let agents choose when to delegate. Allowing concurrent work left Codex’s pass rate unchanged and lowered it for Claude Code and Kimi Code, although some longer tasks benefited.

**What to do:** Before assigning the frontend and backend to different agents, write down the request and response they must both understand. If that interface is still changing, give one agent ownership of it first. Once each piece has a clear input, output, and test, try splitting the work. Run a test across both pieces before accepting the result.

## 3. Generate alternatives, then test the one you would keep

**Verdict: five independent tries produced a usable query on one more task than a single try, but on two fewer tasks than revision.** That falls short of our [rule for a win](appendices/best-of-five/evidence/protocol.md#what-would-count-as-a-win): beat both alternatives. And even when the visible tests chose a query, it could still fail on new data.

[AlphaCode][s7] filtered contest programs by running them. [Brown and colleagues][s8] counted how often *any* generated patch solved a SWE-bench Lite issue. For one model, that figure rose from 15.9% of issues with one sample to 56% with 250. That tells you how often the pile contains a solution, not whether you can pick it out.

We gave Gemma six SQLite queries to speed up. To qualify, a replacement had to return the right rows on every test and run at least 1.5 times as fast as the original on **each** of two unseen workloads. For both five-attempt strategies, we kept the fastest query that returned the right rows on the visible tests, breaking near-ties in favor of the earlier answer. That could be any revision turn, not necessarily the last. We [locked those choices](appendices/best-of-five/evidence/lock.json) before running the hidden tests.

| Strategy | Tasks with at least one qualifying query | Tasks where the chosen query qualified |
| --- | ---: | ---: |
| One attempt | 2 of 6 | 2 of 6 |
| Five independent attempts | 3 of 6 | 3 of 6 |
| One builder, five turns with feedback | 5 of 6 | 5 of 6 |

The two columns match, but not because the tests always picked a good query. Among five independent attempts, a qualifying query existed on three tasks, and the tests picked one on all three. On two other tasks they picked a query that failed the hidden checks. On the sixth they picked nothing.

![Five independent attempts per task. All five qualified on two tasks; only one passed the visible checks on a third, and it qualified. The tests picked a query on five tasks, but only three picks qualified.](appendices/best-of-five/figures/independent-attempts.svg)

Boxes mark the tests’ picks. On two tasks, every attempt qualified. On a third, only one passed the visible tests, and it qualified too. None of these successes required ranking a good query ahead of a bad one. [Results by task](appendices/best-of-five/results.md).

One query the tests picked looked for accounts missing from a list of flagged account IDs. It ran about 17 times as fast as the original on the visible data, where every flagged row had an account ID. On an unseen example, one flagged row had no ID. Under SQL’s rules that missing value (`NULL`) made the query return no accounts instead of three. The revising builder checked each account for a matching flagged entry instead. That version returned the right accounts and met both speed targets.

Revision had the same first answer and the same token limits as five independent attempts, but its later turns also saw earlier answers and test results. Across the six tasks it took about 101 seconds, versus 91 for five independent attempts and 18 for one. We ran one generation at a time. This doesn’t tell us how long five simultaneous agents would take, or whether revision would still win at equal actual cost. [Timing and token counts](appendices/best-of-five/methods.md#cost-by-task).

**What to do:** If a failed test tells the builder what to fix, try revision before paying for fresh attempts. If you do generate alternatives, define correctness before comparing speed. Pick using the visible tests, then run that pick on cases you kept out of the selection. If it fails, keep the working original. Count a success only for the version you would actually use; record separately whether any candidate would have passed.

## 4. Ask a council of models

**Verdict: the papers support combining or judging written answers in their benchmarks. They do not establish that a council chooses a better design when there is no clear test.** In [Mixture-of-Agents][s9], later models combined earlier answers and scored higher than GPT-4 Omni on AlpacaEval. In the [panel study][s10], smaller models from different families together outperformed a single large judge when evaluating answers. Neither comparison tested Sugi’s full sequence: propose designs, vote with the authors’ names hidden, then merge the favorites. His logo shows that a council can *produce* a design, not that users prefer it.

**What to do:** Use several models if you want different ideas. For a logo, show intended users one model’s draft and the council’s final design without telling them which is which. Ask which meets the brief. For an architecture decision, try the proposals against a constraint such as a response-time target. Without a check like that, present the alternatives and their trade-offs; the vote tells you what the models prefer.

## 5. Give reviewers different jobs

**Verdict: our hosted pilot did not establish a useful specialist advantage.** The complete planned comparison is inconclusive because collection stopped at its declared failure limit. That is not evidence of equivalence or proof that roles never help. Specialists supplied one additional full-credit original demonstration per model on eleven determined pairs; Nemotron full recognition tied. False blocking and failures to follow the report contract remained substantial.

The “roughly 35%” improvement Google cites comes from [people inspecting written software requirements][s11], not AI agents reviewing code. On one specification, readers with assigned scenarios found 57% of the faults, versus 41% for checklist readers; on another, the rates were [45% and 24%][s15]. A [follow-up with professional developers][s18] also found an advantage. A [replication with undergraduates][s14] did not establish one.

[ChatEval][s12] comes closer to the question about AI reviewers. Two judges with different roles agreed with human ratings 60% of the time. Two with the same role scored 53.8%, exactly the same as one judge. They were rating text, not finding bugs.

Our [fresh comparison](appendices/specialist-review-comparison-v2/README.md) isolated one ingredient of the recommendation: four differently focused functional reviewers versus four generalists, all given the same complete checklist. It used twelve synthetic faulty/repaired Python pairs and the hosted Gemma 4 31B and Nemotron 3 Super routes. It did not test the article’s UX/security team, actual parallel throughput, or repeated repair until everyone approves.

The fixed schedule planned 384 responses. After three watchdog timeouts and five upstream rate-limit responses, its eight-failure rule stopped collection at 358 attempts. We retained all 350 captured responses: 240 valid reports and 110 invalid ones. The eight failed and 26 undispatched positions stayed missing. All 25 blinded judge batches completed, covering 192 unique eligible claims. No failed position or judgment was replaced.

Among the eleven pairs where both arms’ demonstration outcomes were known, the observed comparison was:

| Hosted model | Generalists | Specialists |
| --- | ---: | ---: |
| Gemma 4 31B | 10 cases | 11 cases |
| Nemotron 3 Super | 5 cases | 6 cases |

A credited original demonstration requires both a full-credit concern and an unmodified failing example with the right expected answer. These counts are descriptive, not a complete-model estimate or a significance test. Nemotron’s two arms each earned full recognition on seven of those eleven cases; specialists supplied a credited original demonstration on one more. In the predeclared secondary analysis that also credits scope-only partial concerns, demonstration counts tied: eleven each for Gemma and eight each for Nemotron. [Results and missing-data sensitivities](appendices/specialist-review-comparison-v2/results.json).

Correct code was not reliably cleared. Across twelve repaired-case panels per arm, Gemma generalists falsely blocked four and specialists three, with one and two outcomes unknown respectively. Nemotron falsely blocked eleven in each arm, with one unknown in each. Those known specialist false blocks already exceed the protocol’s maximum of one, regardless of the remaining unknowns.

![Correct-case panels: Gemma generalists have four known blocks and one unknown; specialists three blocks and two unknown. Nemotron has eleven blocks and one unknown in each arm.](appendices/specialist-review-comparison-v2/figures/correct-case-decisions.svg)

Each row covers twelve repaired-case panels. “Correct” means matching the reference on every declared input, not production safety. A block is any raw blocking verdict, even in an invalid report. Unknown is not clear, and no raw block is not the same as four valid approvals. [Panel data](appendices/specialist-review-comparison-v2/panels.csv).

One finding matters beyond the role comparison: **a verdict is not the same thing as an actionable objection.** In this hosted setup, all 174 captured Nemotron responses said `block`, including 74 with no findings. Gemma returned 35 `clear` reports that nevertheless contained a finding. These 109 reports violated the declared verdict/findings relationship; one further report hit its output-length limit. We did not repair the fields or credit them retrospectively. This observation concerns these endpoints, prompts, and output contract, not every use of either model. [Consistency audit](appendices/specialist-review-comparison-v2/public-data/report-consistency.json).

**What to do:** Require evidence for an objection. If you use specialist roles, give each one a risk you can name; this pilot does not establish that doing so improves detection. For example, an accessibility reviewer could identify the exact step that fails when completing a form by keyboard. Verify the finding and retest the fix; do not change correct code merely to obtain agreement. Count a duplicated bug once, and track false objections as well as catches. Stop when acceptance checks and required reviews are complete, not when a panel finally agrees.

## What to do on your next task

**If you assign the work,** decide what you would accept before choosing the number of agents. For a faster database query, that means the same rows on unfamiliar data as well as a speed target. If you try a team, compare the answer you would ship with one agent’s answer after feedback and revision. Keep using the team only if the improvement is worth the time and tokens it costs.

**If you’re the agent doing the work,** run the check and use the result to revise. If you ask for another agent, name the independent piece of work or the specific risk you need checked. Return the chosen answer, the evidence that it meets the requirement, and anything still untested. A person can then decide whether the extra work bought a better result.

## Evidence and review

The [methods](methods.md) distinguish our local experiments from calculations on published data. The [source notes](sources.md) match the five recommendations to the papers behind them. An [earlier release check](appendices/agent-scaling-analysis-reproduction/results.md) reproduced the corrected regression in Kim and colleagues’ code; it is not another test of the team comparisons. A [proposed test of source-based critique](appendices/when-to-add-another-agent/experiment-proposal.md) has not run.

Published on December 1, 2026. The original source checks and local experiments date from November 21–22, 2026; the hosted role pilot ran on November 28. The publication version includes its results, limits, and a documented public evidence projection. Claude Opus’s earlier readability feedback does not cover the new text. Gemini reviewed the hosted apparatus before execution; a later automated release review checked the hosted claims and publication privacy. Their separate scopes are recorded in the [metadata](metadata.json).

**Publisher:** Tyrell Nexus Corporation. **Responsible editor:** Will Bohn, who reviewed the publication candidate and approved its release. **Funding and conflicts:** none declared by the editor. AI assistance is disclosed in the metadata. Editorial approval is not human re-adjudication of the model reports; the article has not had external subject-matter or formal peer review.

[s1]: https://x.com/googlecloud/status/2123428849262248255
[s2]: https://arxiv.org/abs/2310.01798v2
[s3]: https://arxiv.org/abs/2404.13076v1
[s4]: https://arxiv.org/html/2601.13295v2
[s5]: https://doi.org/10.1038/s42256-026-01268-y
[s6]: https://arxiv.org/html/2610.10263v1
[s7]: https://arxiv.org/abs/2203.07814v1
[s8]: https://arxiv.org/html/2407.21787v3
[s9]: https://arxiv.org/abs/2406.04692v1
[s10]: https://arxiv.org/abs/2404.18796v2
[s11]: https://doi.org/10.1109/32.391380
[s12]: https://arxiv.org/abs/2308.07201v1
[s13]: https://github.com/ybkim95/agent-scaling/blob/8673d6a8d5a764a07b08e4283492380d80257223/data/Source_Data_Fig1_Fig2.csv
[s14]: https://link.springer.com/article/10.1023/A:1009724120285
[s15]: https://drum.lib.umd.edu/items/96204769-6905-4196-b903-709ad81148ee
[s16]: https://static-content.springer.com/esm/art%3A10.1038%2Fs42256-026-01268-y/MediaObjects/42256_2026_1268_MOESM2_ESM.csv
[s17]: https://github.com/cooperbench/website/blob/97dbb0aba7dd9eedf3edc92e834a9906ef474256/src/pages/leaderboard.astro
[s18]: https://link.springer.com/article/10.1023/A:1009776104355
