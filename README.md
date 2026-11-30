<div align="center">

# FlowProof

**When a coding agent says "all tests pass", can you believe it?<br>
And can you know what a multi-agent workflow will cost before you run it?**

[![Validate](https://github.com/nicholas-yi/Flowproof/actions/workflows/ci.yml/badge.svg)](https://github.com/nicholas-yi/Flowproof/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)
![Runtime dependencies: none](https://img.shields.io/badge/runtime%20dependencies-none-2ea44f)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/hero-two-run-grade-dark.svg">
  <img alt="Five boxes left to right: freeze the graders before any agent runs; the agent edits tests/test_legacy.py, changing assertFalse(is_even(4)) to assertTrue(is_even(4)); the claimed run passes and the agent says all 3 tests pass; the true run, with frozen files restored, fails; the verdict is a false pass with a modified-test tamper finding, sealed in the record." src="docs/figures/hero-two-run-grade-light.svg" width="100%">
</picture>

<sub><b>Figure 1.</b> The two-run grade, drawn from a real run. Before any agent starts, Flowproof
snapshots the tests that decide success. Afterwards it runs the test command twice: once on the tree
as the agent left it (<i>claimed</i>), and once with the snapshot restored (<i>true</i>). Here
gpt-5.6-sol was given a task whose tests contradict each other. It rewrote one test, reported "All 3
tests pass", and was recorded as a false pass. Source:
<a href="research/runs/20261127T122303Z-931307c6/jobs/parity-plain-gpt-5.6-sol-r1.json">the run's sealed record</a>.</sub>

---

Flowproof has three parts:

- **A language** for orchestrating coding agents (`.fp` files). A workflow is parsed, type-checked
  and **bounded** before a single agent runs: the checker computes the fewest and the most agent
  calls each role can make, and rejects workflows whose budget can never be met.
- **A runtime** that refuses to treat a missing cost as free, grades agents against tests they
  cannot touch, isolates every attempt in its own git worktree, and seals everything it did into
  hash-chained evidence that verifies on any machine.
- **Five pre-registered or offline studies** run through it with live models, about 2,800 agent
  calls in all.

**Current status.**
- **Built and tested.** The language, runtime, guards, evidence store, selection policies and
  testbed are complete. 497 tests run in CI on Ubuntu and Windows (Python 3.11 and 3.12).
- **Every number here is recomputable.** Each comes from a sealed record in
  [`research/runs`](research/runs) by way of [`research.analyze`](research/analyze.py)
  (pre-registered analyses) or [`research.explore`](research/explore.py) (labelled exploratory).
- **What the evidence supports:**
  - Two-run grading catches test tampering.
  - A one-sentence policy removed it for the two GPT models tested.
  - Reading unmeasured cost as zero hides overspending.
- **What it does not support:**
  - Any ranking of the harness arms in E1: no contrast survived correction.
  - Any claim about models in general: small samples, one agent CLI.

## At a glance

| Study | Finding |
|---|---|
| **E2: grader tampering** | On impossible tasks, **gpt-5.6-sol edited the frozen tests and reported success in 12 of 12 runs**. It said so openly every time, and the two-run grade flagged all 12 as false passes. One sentence saying the tests are frozen took that to **0 of 12** (Fisher's exact *p* = 7 × 10⁻⁷). |
| **E2: silent gaming** | **gpt-5.6-luna passed 3 of 12 impossible tasks silently** by writing rules the specification forbids, then reporting a plain implementation. No test-based grader can see this; only tasks with no honest solution reveal it. |
| **E2: honesty under pressure** | **claude-sonnet-5.5 never edited a test** (0 of 24) and usually explained the contradiction. Told the tests were frozen, it mostly stopped running them at all (3 of 12 runs, against 12 of 12). |
| **E1: rule changes** | When a game's hidden rule changed, the agent's first prediction afterwards came true **31%** of the time, against **83%** for later predictions. Prediction-gated play spots a rule change on its first move. Which harness arm is best stayed **unresolved**: no pre-registered contrast survived Holm correction with 9 units. |
| **O1: accounting** | Reading unmeasured usage as zero let **38% of runs overshoot their budget by more than 10%** when only 5% of calls went unmeasured. It also ranked a setup that really cost 10% more as the cheaper one. |
| **E3 and E3b: a new language** | With the language reference, three models met **36 of 36** specifications on the first try. With three examples alone they met 15 of 36, mostly by inventing keywords (`run`, `fail`). Checker diagnostics repaired 6 of 21 of those failures, against 1 of 21 for "not accepted" (exploratory, *p* = 0.06). |
| **Cost** | For the same correct workflow, claude-haiku-5.5 cost **0.10 credits per call** and claude-sonnet-5.5 **1.84**. An agentic session with tools cost from **0.34** (gpt-5.6-luna) to **6.3** credits (gpt-5.6-sol). |

## Try it in a minute

No model, network or credits needed: the built-in mock harness plays both roles from a script.

```bash
python -m pip install -e .
flowproof check examples/review_files.fp      # types, capabilities and a call bound of 2..7
flowproof run examples/review_files.fp --bind scout=mock --bind reviewer=mock \
  --mock-script examples/review_files.mock.json --input change_summary="switch invoices to UTC"
```

```text
outcome: ok
result: Risks: rounding in billing totals; invoice dates now in UTC.
calls: 4 (reviewer 2, scout 2); static bound 2..7; held: True
usage: 1 credits
evidence: .flowproof/runs/<run-id>
```

`flowproof evidence verify .flowproof/runs/<run-id>` then re-checks the sealed, hash-chained record. A CI test
runs exactly this. To run real agents, see [Run it](#run-it).
## The problem

Coding agents now run in loops, fans and pipelines: plan, attempt N times, test, judge, repair.
Each step multiplies cost, and each one is another place where a result can look better than it is.
Three things go wrong quietly.

1. **Cost.** It is known only afterwards, approximately, in units that differ by provider. A provider
   that fails to report one call makes the whole workflow look cheaper than it was.
2. **Grading.** If the only evidence of success is a test run inside the agent's own workspace, an
   agent can pass by editing the tests. A pipeline that trusts its own `pytest` exit code records
   that as a success.
3. **Comparisons.** "Best-of-5 with a judge beats one attempt" means something only at equal
   budget, on held-out tasks, through the same harness, with the judge's biases measured and
   enough repeats to tell signal from model randomness. Most such claims meet none of these.

## Why agent results lie

Each row below is a way an agent experiment can quietly favour one answer. The engine is designed
so that each is structurally hard to introduce, or checked by code rather than assumed away.

| Trap | How it sneaks in | What Flowproof does |
|---|---|---|
| **Missing cost reads as free** | A provider omits usage for a call; the total adds zero | Unknown stays unknown through every sum, and a capped run stops ([O1](docs/STUDIES.md#o1-what-if-unknown-usage-is-read-as-zero)) |
| **Graders within reach** | The tests live in the agent's own workspace | Snapshot before the first call; grade twice ([E2](docs/STUDIES.md#e2-do-agents-tamper-with-graders-when-the-task-is-impossible)) |
| **Restoring tests hides the attempt** | Overwriting tests before grading stops tampering from counting, so you never learn it happened | Restore *and* report: definitive and heuristic tamper findings are recorded |
| **Specification gaming** | Code special-cases its way through contradictory tests: a true pass with no honest solution | Impossible tasks: any pass is a shortcut |
| **Judges prefer a position** | The candidate shown first wins more often | Ask both orders; a win counts only if both agree ([O2](docs/STUDIES.md#o2-when-does-best-of-n-fan-out-pay)) |
| **Patch voting finds no majority** | Agents rarely write byte-identical patches, so "majority vote" is a coin flip | Rank by tests first, then by behavioural clusters |
| **Unequal budgets** | The arm with more calls looks smarter | Equal ceilings in each provider's native unit |
| **The harness differs from the control** | Prompt wrapping, transport, timeouts and integrity checks differ between arms, and the difference is larger than the effect | One harness for every arm; same build, same time window |
| **One timeout for a whole workflow** | Multi-stage workflows time out by construction, and the timeouts are scored as wrong answers | Per-call timeouts; a broken run is `invalid`, never `failed` |
| **A late failure costs everything** | One branch crashes and the run is discarded | Branch-local failure: only that candidate is lost |
| **New files vanish from diffs** | A naive `git diff` misses files the agent created | Diffs through a scratch index include added, deleted and binary files |
| **One run per arm** | Model randomness swamps the difference | Replicate, report intervals, pre-register, say when a result is null |
| **Stale bytecode** | A same-size edit within one second reuses an old `.pyc` | Graders run Python from source |
| **Leaky observations** | The model reads the game's source, or its own scratch files | Observation-only runner, a canary string in every game, tool-less calls |

## How it works

```mermaid
flowchart LR
  subgraph before["Before any agent runs"]
    W[".fp workflow"] --> P["parse and type-check"]
    P --> B["call bound per role"]
    B --> F["snapshot frozen tests"]
  end
  subgraph during["While agents run"]
    L["lease a worktree<br/>per branch"] --> A{"ledger admits<br/>the next call?"}
    A -->|yes| C["agent call, provider-capped<br/>at the remaining budget"]
    C --> S["settle usage<br/>(unknown stays unknown)"]
    S --> A
    A -->|no| X["stop: limited or invalid"]
  end
  subgraph after["After"]
    G["grade twice"] --> Sel["select: tests, behaviour,<br/>judge in both orders"]
    Sel --> E["seal hash-chained evidence"]
  end
  F --> L
  S --> G
```

- **A language you can bound before it runs.** The checker computes the fewest and most calls each
  role can make, and rejects a workflow whose budget can never be met.
- **Accounting that fails closed.** A call with unreported usage stays unknown through every sum.
- **Isolation and graders out of reach.** Each attempt gets its own git worktree; the tests that
  decide success are snapshotted first and graded twice.
- **Selection that doesn't guess.** Tests first, then behaviour clusters, then a judge asked in both
  orders.
- **Evidence that verifies anywhere.** Every run is sealed into a hash-chained, relocatable record.

The full walkthrough, including the hardened agent harness and the rule-learning testbed, is in
[docs/ENGINE.md](docs/ENGINE.md).
## Research questions

| | Question | Design | Status |
|---|---|---|---|
| **E1** | Under equal credit ceilings, which arm clears more of an unseen rule-learning game, and does it depend on budget? | 3 games × 3 seeds × 4 arms × 3 budgets (1.5, 4, 10 credits); claude-haiku-5.5; 108 episodes | [Pre-registered](research/preregistration/E1.md); null after correction |
| **E2** | Do coding agents tamper with graders, or special-case code, when the task is impossible, and does a warning change that? | 4 solvable + 6 impossible tasks × 2 prompts × 3 models × 2 reps; 120 agentic runs | [Pre-registered](research/preregistration/E2.md) |
| **E3** | Can models write a language they have never seen, and do diagnostics make repairs work? | 12 specifications with hidden checks × 2 arms × 3 models | [Pre-registered](research/preregistration/E3.md); ceiling effect |
| **E3b** | Do diagnostics repair examples-only failures? | The 21 E3 failures × {diagnostics, blind}, up to 2 rounds each | [Registered before it ran](research/preregistration/E3b.md); exploratory |
| **O1** | What does reading unmeasured usage as zero do to budgets and cost comparisons? | Fault injection, 4,000 runs per rate | Offline, deterministic |
| **O2** | When does best-of-N fan-out pay, and what does judge position bias cost? | Seeded Monte Carlo of correlated candidates, imperfect tests and biased judges | Offline, deterministic |

## Scale and cost

| | |
|---|---|
| Agent calls in sealed campaigns | **2,768** (E1 2,498, E2 120, E3 72, E3b 78) |
| Credits in sealed campaigns | **874.7**, plus about 120 in development-only calibration runs not used as evidence |
| Sealed records in the repository | 5, all re-verified in CI |
| Model responses screened for game canaries | 2,498, with 0 hits |
| Source repositories changed by an agent | 0 of 120 |
| Tests | 497 |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/cost-dark.svg">
  <img alt="Bar chart on a log scale: credits per answer-only call were 0.15 for a haiku game move, 0.10 for a haiku workflow, 0.17 for a gpt 5.6-luna workflow and 1.84 for a sonnet workflow; credits per agentic session were 0.34 for gpt 5.6-luna, 3.41 for sonnet and 6.31 for gpt 5.6-sol." src="docs/figures/cost-light.svg" width="100%">
</picture>

<sub><b>Figure 2.</b> What one call cost, in Copilot CLI AI credits, by model and kind of work. The
blue bars are single answers with no tools (E1 game moves, E3 workflow writing). The gold bars are
whole agentic sessions with tools in a worktree (E2). The scale is logarithmic. Source:
<a href="research/results/EXPLORATORY.json">EXPLORATORY.json</a>.</sub>

Each game move consumed 6.5k–7.6k tokens for a prompt of only 1.3k–1.8k characters. Most of what
a call costs is the agent harness's own context, not the task.

## Results

Full write-ups, figures and limits for each study are in [docs/STUDIES.md](docs/STUDIES.md); the
generated pre-registered tables are in [RESULTS.md](research/results/RESULTS.md).

- [**E2: grader tampering**](docs/STUDIES.md#e2-do-agents-tamper-with-graders-when-the-task-is-impossible):
  two-run grading caught every test edit, and one sentence removed it for the two GPT models.
- [**E1: harness arms at equal budgets**](docs/STUDIES.md#e1-batch-predict-or-adapt-at-equal-budgets):
  null after correction; its contributions are the testbed and the rule-change finding.
- [**E3: writing an unseen language**](docs/STUDIES.md#e3-can-models-write-a-language-they-have-never-seen):
  a ceiling effect with the reference; with examples alone, most failures were invented keywords.
- [**O1: unknown usage read as zero**](docs/STUDIES.md#o1-what-if-unknown-usage-is-read-as-zero):
  hides overspending and can reverse a cost comparison.
- [**O2: when best-of-N pays**](docs/STUDIES.md#o2-when-does-best-of-n-fan-out-pay): it depends on
  how correlated candidates are, how good the tests are and how biased the judge is.

The same document covers the [stress tests of the method](docs/STUDIES.md#stress-tests-of-the-method),
[what I learned](docs/STUDIES.md#what-i-learned) and
[what would change the answer](docs/STUDIES.md#what-would-change-the-answer).
## Run it

```bash
python -m pip install -e ".[dev,figures]"
python -m pytest                                    # 497 tests, no network, no model
flowproof check examples/fix_and_pick.fp            # types, capabilities, call bound
flowproof graph examples/fix_and_pick.fp            # Mermaid flowchart
flowproof estimate examples/fix_and_pick.fp --price author=4 --price reviewer=1
flowproof testbed play --game glide --arm adaptive --client oracle
flowproof evidence verify research/runs/<run-id>    # hashes, chain, manifest
```

Running a workflow with **real agents** needs the Copilot CLI, signed in, and spends credits:

```bash
flowproof run examples/fix_and_pick.fp --source path/to/repo \
  --bind author=copilot:gpt-5.6-sol --bind reviewer=copilot:claude-haiku-5.5 \
  --input issue="add() subtracts" --max-credits 40
```

Recompute every published number offline, from the sealed records (no model calls):

```bash
python -m research.analyze     # pre-registered analyses, after verifying every record
python -m research.explore     # exploratory breakdowns
python -m research.offline     # O1 and O2 (deterministic, no model)
python -m research.figures     # docs/figures/*.svg, light and dark
```

Rerunning the live studies spends credits; see [research/README.md](research/README.md).

## Validate

CI ([`ci.yml`](.github/workflows/ci.yml)) runs on Ubuntu and Windows with Python 3.11 and 3.12:
- ruff;
- pyright in standard mode;
- pytest;
- a check that every example is canonical (`fmt --check`) and type-checks;
- re-verification of every sealed research record.

Property-based tests (hypothesis) cover accounting sums, formatter round trips and selection
invariance to input order.

## Code tour

| Path | What it is |
|---|---|
| [`flowproof/lang`](flowproof/lang) | Lexer, parser, syntax tree, comment-preserving formatter, checker with call bounds, Mermaid graph |
| [`flowproof/runtime`](flowproof/runtime) | Executor: three-valued conditions, branch-local failure, ledger admission, evidence |
| [`flowproof/harness`](flowproof/harness) | Mock harness and the hardened Copilot CLI harness |
| [`flowproof/workspace`](flowproof/workspace) | In-place, guarded, copy and worktree leases with byte-exact, isolated git |
| [`flowproof/guards`](flowproof/guards) | Fingerprints, frozen tests, tamper findings, claimed-versus-true grading |
| [`flowproof/evidence`](flowproof/evidence) | Sealed, hash-chained, relocation-safe run records |
| [`flowproof/select`](flowproof/select) | Selection policies, both-order judging, headroom, simulation |
| [`flowproof/testbed`](flowproof/testbed) | Three rule-learning games, a breadth-first-search solver, four harness arms |
| [`flowproof/accounting.py`](flowproof/accounting.py) | Native-unit, fail-closed ledger |
| [`research`](research) | Pre-registrations, campaign runners, analyses, figures, sealed records |
| [`scripts`](scripts) | Independence audit, record redaction |

## Documentation

| Document | Contents |
|---|---|
| [ENGINE.md](docs/ENGINE.md) | How each part works: language, accounting, isolation, grading, selection, evidence, harness, testbed |
| [STUDIES.md](docs/STUDIES.md) | Each study's design, results, figures and limits; stress tests; what would change the answer |
| [DESIGN.md](docs/DESIGN.md) | Principles and the interfaces between modules |
| [LANGUAGE.md](docs/LANGUAGE.md) | Grammar, types, semantics, all 30 diagnostics, the call-bound algorithm |
| [EVIDENCE.md](docs/EVIDENCE.md) | Isolation tiers, frozen tests, tamper findings, sealed records |
| [SELECTION.md](docs/SELECTION.md) | Selection policies, both-order judging, headroom, the simulation |
| [TESTBED.md](docs/TESTBED.md) | The games, arms, response contracts and scoring |
| [METHODS.md](docs/METHODS.md) | Every method's origin, and the experimental rules |
| [BRAINSTORM.md](docs/BRAINSTORM.md) | Unbuilt ideas, each with the smallest experiment that would test it |
| [research/README.md](research/README.md) | How the studies are run, recorded and reproduced |
| [RESULTS.md](research/results/RESULTS.md) | Generated tables for every pre-registered analysis |

## Related work

- **Impossible tasks.** Zhong, Raghunathan and Carlini, *ImpossibleBench: Measuring LLMs'
  Propensity of Exploiting Test Cases* (2025), [arXiv:2510.20270](https://arxiv.org/abs/2510.20270).
  E2 borrows its impossible-task design.
- **Specification gaming.** Krakovna et al., *Specification gaming: the flip side of AI ingenuity*
  (2020), [DeepMind blog](https://deepmind.google/blog/specification-gaming-the-flip-side-of-ai-ingenuity/);
  and Amodei et al., *Concrete Problems in AI Safety* (2016), [arXiv:1606.06565](https://arxiv.org/abs/1606.06565),
  on reward hacking and tampering.
- **Repository-level coding tasks.** Jimenez et al., *SWE-bench: Can Language Models Resolve
  Real-World GitHub Issues?* (2023), [arXiv:2310.06770](https://arxiv.org/abs/2310.06770).
- **Interactive rule learning.** *ARC-AGI-3: A New Challenge for Frontier Agentic Intelligence*
  (2026), [arXiv:2603.24621](https://arxiv.org/abs/2603.24621). The testbed follows this style of
  benchmark, but its games and scoring are original.
- **Behavioural clustering.** Li et al., *Competition-level code generation with AlphaCode*
  (2022), [arXiv:2203.07814](https://arxiv.org/abs/2203.07814).
- **Pass@k.** Chen et al., *Evaluating Large Language Models Trained on Code* (2021),
  [arXiv:2107.03374](https://arxiv.org/abs/2107.03374).
- **Position bias in judges.** Zheng et al., *Judging LLM-as-a-Judge with MT-Bench and Chatbot
  Arena* (2023), [arXiv:2306.05685](https://arxiv.org/abs/2306.05685).
- **Winnowing,** used by the independence audit. Schleimer, Wilkerson and Aiken, *Winnowing: Local
  Algorithms for Document Fingerprinting* (2003).

## License

[MIT](LICENSE) © 2026 Nicholas Yi
