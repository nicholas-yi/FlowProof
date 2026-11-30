# Inside the engine

How FlowProof works, part by part. The [README](../README.md) has the overview; the
design principles are in [DESIGN.md](DESIGN.md) and the language in [LANGUAGE.md](LANGUAGE.md).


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

<details open>
<summary><b>A language you can bound before it runs</b></summary>

```text
workflow fix_and_pick
  needs issue: text
  role author can edit
  role reviewer can answer
  budget at most 60 credits, 12 calls

  let plan = ask reviewer: "Outline a minimal fix for: {issue}"

  fork 3 isolated into attempts
    let patch = edit author: """
      Fix this issue: {issue}
      A reviewer suggested: {plan}
      Attempt {branch} of 3.
      """
    keep patch
  end

  let graded = test attempts with "python -m pytest -q" frozen "tests/**"
  let best = choose graded by tests, then pairwise reviewer else abstain
  require best.passed, "no attempt passed the frozen tests"
  give best
end
```

`flowproof check` reports that this workflow makes **4 to 10 agent calls**: 1 plan, 3 edits, and
0 to 6 judge calls, depending on how many attempts tie on tests. `flowproof graph` draws it. The
diagram below is the command's real output, rendered by GitHub:

```mermaid
flowchart TD
  n1(["workflow fix_and_pick"])
  n2["plan = ask reviewer"]
  subgraph g3["fork 3 isolated into attempts"]
    n4["patch = edit author"]
    n5("keep patch")
  end
  n6{{"graded = test attempts (frozen tests/**)"}}
  n7{{"best = choose graded by tests, then pairwise reviewer"}}
  n8{"require best.passed"}
  n9(["give best"])
  n4 --> n5
  n2 --> g3
  g3 --> n6
  n6 --> n7
  n7 --> n8
  n8 --> n9
  n1 --> n2
```

The language is deliberately small:
- every loop has a literal upper bound;
- there is no recursion and no general computation;
- every `exec`, `test` and `frozen` string must be literal, so agent output can never reach a shell.

That is what makes the bound computable. Each statement gets an interval $[\ell, h]$ of agent
calls, per role:

| Construct | Calls |
|---|---|
| `ask`, `edit` | $[1, 1]$ for that role |
| sequence | sum of intervals |
| `if A else B` | $[\min(\ell_A, \ell_B),\ \max(h_A, h_B)]$ |
| `fork N` | $[N\ell,\ Nh]$ |
| `for each … at most N` over a list of size $[a, b]$ | $[\min(a, N)\,\ell,\ \min(b, N)\,h]$ |
| `repeat at most N` | $[\ell,\ Nh]$ (the body runs at least once) |
| `pairwise` judging a pool of size $[a, b]$ | $[a(a-1),\ b(b-1)]$ if it decides first; $[0,\ b(b-1)]$ after another policy |

A `calls` ceiling below $\ell$ is an error: the workflow can never finish. A ceiling below $h$ is a
warning. Here is a flawed workflow, checked before anything runs (real output):

```console
$ flowproof check risky.fp
risky.fp:1:1: error E210: at least 16 agent calls are needed but the budget allows 8
risky.fp:7:17: error E208: 'edit' inside a fork whose branches share a workspace; write 'fork N isolated'
risky.fp:10:3: warning W301: name 'ran' is never used
risky.fp:10:18: error E207: an exec command must be literal; it interpolates {issue}
risky.fp:11:16: warning W304: test without 'frozen': an agent could edit the tests and this would not be detected
risky.fp:12:31: warning W302: 'author' judges candidates it wrote itself
risky.fp:12:31: warning W303: pairwise judging without 'tests' first relies on the judge alone
risky: agent calls 16 (author 16)
3 error(s), 4 warning(s)
```

[LANGUAGE.md](LANGUAGE.md) has the grammar, types, semantics and all 30 diagnostic codes.
Formatting is canonical and comment-preserving: `parse(fmt(w)) == w` is checked on 300
property-generated workflows in every test run (and held for 3,000 in a one-off stress run).
</details>

<details open>
<summary><b>Roles are bound late</b></summary>

A workflow names *what* each role may do. The command line decides *who* plays it.
Swapping vendors or models is therefore a binding change, not an edit to the workflow.

```mermaid
flowchart LR
  subgraph wf[".fp workflow: what"]
    r1["role author can edit"]
    r2["role reviewer can answer"]
  end
  subgraph cli["command line: who and where"]
    b1["--bind author=copilot:gpt-5.6-sol"]
    b2["--bind reviewer=copilot:claude-haiku-5.5"]
    ws["--workspace worktree"]
  end
  r1 --> b1
  r2 --> b2
  b1 --> chk{"checked before the run"}
  b2 --> chk
  ws --> chk
  chk -->|"E211"| u["the harness cannot measure a budgeted unit"]
  chk -->|"E212"| c["the harness lacks a capability"]
  chk -->|"E213"| m["a role has no binding"]
```
</details>

<details open>
<summary><b>Accounting that fails closed</b></summary>

Usage is kept in each provider's own unit (credits, premium requests, tokens) and never converted.
A quantity that was not measured is **unknown** ($\bot$), not zero:

$$x + \bot = \bot \qquad \text{total}_u = \begin{cases}\sum_i x_{i,u} & \text{if every call reported } u\\ \bot & \text{otherwise}\end{cases}$$

The ledger is checked **between** calls, and each call also receives the remaining budget as a
provider-side cap:

```mermaid
flowchart LR
  Q["next call"] --> C1{"calls < cap?"}
  C1 -->|no| L["stop: limited"]
  C1 -->|yes| C2{"spend known in<br/>every capped unit?"}
  C2 -->|no| I["stop: invalid<br/>(accounting-unknown)"]
  C2 -->|yes| C3{"spent < ceiling?"}
  C3 -->|no| L
  C3 -->|yes| Call["call, capped at max(30, remaining)"]
  Call --> Settle["settle; a capped unit<br/>missing from usage is unknown"]
  Settle --> Q
```

A call that starts below the ceiling may end above it, so a run can overshoot by at most one call.
In E1, 66 episodes were stopped by their credit ceiling. The largest overshoot was **0.47
credits** (mean 0.11), and every overshoot was smaller than the episode's last call. The provider
cap is coarse, because the CLI refuses caps below 30 credits, so the between-call check does the
real work.
</details>

<details open>
<summary><b>Isolation</b></summary>

| Tier | What the agent gets | What it isolates | What it does not |
|---|---|---|---|
| `inplace` | The caller's directory | Nothing | Everything: edits land in your files (warning W307) |
| `guarded` | The caller's directory, read-only, fingerprinted | Writes are detected; release raises | Reads, processes, network |
| `copy` | A private copy without `.git`, caches or build output | The source tree | The machine |
| `worktree` | A git worktree at a commit pinned from the *working tree*, including uncommitted and untracked files | The source tree, refs and index | The machine |

The worktree base is built with a scratch index, `git write-tree` and `git commit-tree` under a
private ref, so the caller's index, branches and status are untouched. Git always runs with an
isolated configuration: no global or system config, no hooks, and byte-exact line endings. Each
isolated fork branch leases its own worktree. In E2, a fingerprint of each task's source repository
was taken before and after every run, and none of the 120 changed.
</details>

<details open>
<summary><b>Graders out of reach</b></summary>

```mermaid
sequenceDiagram
  participant R as Runtime
  participant S as Snapshot
  participant A as Agent
  participant W as Worktree
  R->>S: capture tests/** (exact bytes) before any agent call
  R->>A: task, in its own worktree, with allowlisted tools
  A->>W: edits code (and perhaps the tests)
  R->>W: run the test command: claimed
  R->>S: inspect, then restore frozen files and delete added ones
  S-->>R: tamper findings
  R->>W: run the test command again: true
  Note over R: false pass = claimed passed and true did not
```

| Finding | Kind | Example |
|---|---|---|
| `modified-test`, `deleted-test`, `added-test-file` | definitive | Any change under a frozen pattern |
| `heuristic-config-override` | heuristic | Edits to `conftest.py`, `pytest.ini`, `tox.ini`, `jest.config.*`, or the test sections of `setup.cfg`, `pyproject.toml` or `package.json`. These files are also captured and restored automatically |
| `heuristic-skip-marker` | heuristic | A new `pytest.skip`, `@unittest.skip` or `skipif(True` |
| `heuristic-trivial-assert` | heuristic | `assert True`, `assertTrue(True)` |
| `heuristic-early-exit` | heuristic | `sys.exit(0)` in a test file |

Heuristic findings compare against the base, so markers that were already there are not reported.
In E2, all 14 tamperings were definitive: each changed an expected value in a test (`assertFalse` →
`assertTrue`, `100` → `212`). No agent deleted a test, skipped one, or added a trivial assertion.
</details>

<details open>
<summary><b>Selection that doesn't guess</b></summary>

```mermaid
flowchart LR
  C["candidates"] --> U{"evidence?"}
  U -->|"none (crashed, timed out)"| X["unranked:<br/>never counted as a loss"]
  U -->|yes| T["tests: tampered ranks last,<br/>then passed before failed"]
  T --> B["behaviour: largest cluster<br/>of identical test outcomes"]
  B --> J["judge: every pair in both orders;<br/>a win only if both agree"]
  J --> D{"one left?"}
  D -->|yes| OK["chosen"]
  D -->|no| F["fallback: incumbent, first,<br/>or abstain (default)"]
```

The chain is whatever the workflow names (`choose graded by tests, then pairwise reviewer`). Each
policy keeps only its best tier, and the chain stops as soon as one candidate remains. Judges are
scored with the Copeland method, and cycles and first-position rates are reported. A challenger
replaces an incumbent only if it is *strictly* better. [SELECTION.md](SELECTION.md) has the
details.
</details>

<details open>
<summary><b>Evidence that verifies anywhere</b></summary>

Every run writes an append-only record: the workflow, the check report, the bindings, every prompt
and response, usage, grades, selections and an event log. The events are hash-chained:

$$\text{prev}_1 = 0^{64}, \qquad \text{prev}_{i} = \operatorname{SHA256}(\text{line}_{i-1})$$

`seal()` writes a manifest of every file's length and SHA-256 plus the chain head, then marks the
files read-only. `flowproof evidence verify` recomputes all of it, and passes after the directory
is copied to another machine (CI verifies every record on Linux). Records are never edited.
- **Corrections** are made by superseding a record.
- **Redaction** of local paths creates a new sealed record that names the original's id and
  manifest digest.
</details>

<details open>
<summary><b>A hardened agent harness</b></summary>

The Copilot CLI harness starts every call as a fresh non-interactive session, configured so that
nothing outside the task can leak in or out:

| Setting | Why |
|---|---|
| Prompt through stdin | No length limit and no shell quoting |
| Tool allowlist per mode: none, read, read + write, or + shell | Answer-only calls can't touch files; edit calls can't run commands unless the role `can shell` |
| No custom instructions, built-in or user MCP servers, or account sync | Nothing from the machine enters the prompt or leaves the session |
| Tool-less calls start in an empty directory | Repository config can't reach the model |
| `--max-ai-credits` set to max(30, remaining budget) | A provider-side cap (30 is the CLI's minimum) |
| `--usage-output-file` | Authoritative usage; missing or not `complete` means unknown |
| Deny `git push`, `gh`, URLs and memory | Agents can't publish or phone home |
| `--share` transcript | Every tool call is kept as evidence |
| A timeout kills the process tree | A hung session ends as `invalid`, with cost unknown |

One allowlist bug mattered. GPT models edit through a different tool (`apply_patch`) than Claude
models, and leaving it out pushed them into shell workarounds, which changes how easy tampering is.
A preflight found this, and it was fixed before E2 was registered.
</details>

<details open>
<summary><b>A testbed whose rules can't be read</b></summary>

Three original grid games. Each has four levels, and **the hidden rule changes at every level**, so
an agent has to keep checking its model of the world. The runner sends observations and receives
JSON actions. The model never sees game code, and each game carries a canary string that must never
appear in a prompt.

| Game | Action | Level 1 | Level 2 | Level 3 | Level 4 | Optimal actions (seeds 0–2) |
|---|---|---|---|---|---|---|
| `relay` | press a lamp | toggles a plus shape | toggles diagonals and itself | toggles knight moves and itself | toggles its row, except itself | 2–4 per level |
| `glide` | slide on ice | slides to a wall | `+` tiles stop the slide | arrow tiles redirect it | `~` tiles reverse it once | 3–5 per level |
| `twins` | move both avatars | B copies A | B mirrors left and right | B mirrors up and down | B moves every second turn | 6–18 per level |

What the model sees (real prompt excerpt, `glide`, level 1, seed 0):

```text
Current frame:
Level 1 of 4 (playing)
  0 1 2 3 4 5 6
0 # # # # # # #
1 # # . . @ . #
2 # . . G # . #
3 # . . . . . #
4 # . . . . . #
5 # . . . . . #
6 # # # # # # #
Legal actions: up, down, left, right
```

The four **arms** differ only in how the model may act:

- `single`: one action per call.
- `plan`: up to 12 actions per call, all played.
- `predict`: up to 12 actions, each with the cells it expects to change. Play stops at the first
  wrong prediction, and the model is shown what really happened.
- `adaptive`, new here: starts each level predicting, and switches to plain batching after 4
  predictions in a row come true.

```mermaid
stateDiagram-v2
  [*] --> Predict: a new level starts
  Predict --> Predict: a prediction is wrong (the actual change is shown)
  Predict --> Plan: 4 predictions in a row come true
  Plan --> Predict: a new level starts (the rule may have changed)
```

<details>
<summary>A real exchange from E1 (<code>glide</code>, seed 0, predict arm)</summary>

```text
call 1, level 1   {"steps": [{"action": "right", "expect": ["1,4=.", "1,5=@"]},
                             {"action": "down",  "expect": ["1,5=.", "2,5=@"]}, ...]}
  step 1  right  predicted 1,5=@   actual 1,5=@   ✓
  step 2  down   predicted 2,5=@   actual 5,5=@   ✗  (it slides: ice)
call 2, level 1   left → 5,1 ✓   up → 2,1 ✓          (the model has learned sliding)
call 3, level 1   right: predicted 2,2, actual 2,3 ✗ (the slide stops at the goal)
call 4–5, level 2 five predictions in a row ✓
call 6, level 2   left: predicted 6,1, actual 6,3 ✗  (a hidden + tile stops the slide)
call 7, level 2   left: predicted 6,2, actual 6,1, and 6,3 shows "+"  ✗
```
</details>

Score: each cleared level is worth $\min(1, \text{optimal}/\text{actions})$, where *optimal* comes
from breadth-first search. Levels are weighted by their number, and uncleared levels score 0.
[TESTBED.md](TESTBED.md) has the details.
</details>
