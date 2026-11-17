# Reaper Dev Path

The roadmap for Reaper, from an empty repo to a modular assistant that harvests Soul Blocks and tethers them together. Every step is a GitHub issue, so you can spend each session closing one issue.

> **Status:** Phase 0 done (2026-11-08). Phase 1 next: start with #6. Update this line when a phase finishes.

**Docs map**

| Doc | Read it for |
|---|---|
| [docs/vision.md](docs/vision.md) | What Reaper is, why it's different, prior art, whether it's feasible |
| [docs/glossary.md](docs/glossary.md) | Soul Block, Harvest, Tether, Shroud, Crypt... |
| [docs/architecture.md](docs/architecture.md) | How the pieces fit: manifest, protocol, core, tethers, security |
| [docs/decisions.md](docs/decisions.md) | Why we chose Python, CLI-first, JSON-RPC, etc. |
| [docs/hardware.md](docs/hardware.md) | Local LLM sizing, your RTX 3080, whether to add the Tesla |
| [docs/organizations.md](docs/organizations.md) | Endgame: company-managed assistants (paid org tier) |

---

## Where to start

Your first ~10 hours, in order:

1. **Read** [docs/vision.md](docs/vision.md) and [docs/glossary.md](docs/glossary.md) (30 min). This gives you the vocabulary for everything else.
2. **#2 Python project skeleton** (S). The first code in the repo. Ask Claude: *"Work on issue #2 in Reaper-Assistant."*
3. **#3 CI** (S). From here on, every PR is checked automatically.
4. **#1 License** and **#5 Names** (S each). Decisions only, no code. Good for a low-energy session.
5. **#6 Manifest spec** then **#7 Protocol spec** (M each). These are the most important design docs in the project. Read them carefully, because everything else is built on them.
6. **#8 MCP spike** (M). Do this before writing any protocol code. It may change #7.

After that, follow the phases in order. Inside a phase, issues are listed in a sensible working order.

## How to work an issue

Since Claude writes most of the code and you review it:

1. Pick an issue. For a 5–10 h week, that's about one **L**, two or three **M**, or a handful of **S**.
2. Tell Claude: *"Work on issue #N."* Claude creates a branch (`issue-N-short-name`), does the work, and opens a PR that says `Closes #N`.
3. **You review the PR.** Read the diff, run `uv run pytest`, and try the feature. If you don't understand a piece, ask. Your job is to understand the system, not to type it.
   - **Hand tests:** every PR with tests has a **Hand tests** section. Each automated test has a matching command you run yourself, with the expected output and exit code. Run each one and check that you get what it says. A green `pytest` alone isn't enough.
4. Merge it, then tick the box below.

Size labels: **S** ≤ 2 h · **M** 2–5 h · **L** 5–10 h (may get split into smaller issues).
Labels `good first issue` mark easy wins for short sessions.

---

## Phases

Each phase ends with a **demo**, something you can actually run. If the demo works, the phase is done.

| Phase | Goal | Exit demo |
|---|---|---|
| 0 Foundations | Repo, tooling, decisions | CI green on an empty package |
| 1 Core & First Soul Blocks | Contract + core + 2 blocks in 2 languages | `reaper call calendar list_events` |
| 2 Harvesting (manual) | Install from git URL, permissions | `reaper harvest <url>` installs safely |
| 3 Tethers & the Shroud | Events, links, daemon | Calendar reminder notification fires |
| 4 Local LLM | Ollama, evals, natural language | `reaper ask "what's on tomorrow?"` |
| 5 AI Harvesting | LLM writes + tests adapters | Unaware program harvested with no hand-written code |
| 6 AI Tethers | LLM writes + tests tethers | Reminder tether generated from one sentence |
| 7 Friends Alpha | Packaging, outside testers | A friend installs and uses it without you |

The order matters. **Phases 1–3 contain no AI.** They build the system that the AI will later generate parts of. When the AI arrives in Phase 5, its job is precise ("produce a `soul.toml` and adapter that pass these tests"), and you already have a working assistant if the AI falls short.

### Phase 0: Foundations · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/1)
- [x] #2 Set up the Python project skeleton · S
- [X] #3 GitHub Actions CI (Windows + Linux) · S
- [x] #1 Choose a license · S
- [X] #5 Finalize theme names · S
- [X] #4 CONTRIBUTING.md + templates · S

### Phase 1: Core & First Soul Blocks · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/2)
Single features that work on their own inside Reaper. No linking yet.
- [ ] #6 Soul Block manifest spec v0 (`soul.toml`) · M
- [ ] #7 Reaper protocol spec v0 · M
- [ ] #8 Spike: should the protocol just be MCP? · M
- [ ] #16 Home folder layout + logging · S
- [ ] #9 Manifest loader + validation · M
- [ ] #10 Block process manager · L
- [ ] #12 Python Soul Block SDK · M
- [ ] #13 Sample block: `clock` (Python) · S
- [ ] #14 Sample block: `calendar` (Node.js) · M
- [ ] #11 CLI v0: `list` / `info` / `call` · M
- [ ] #15 Integration test across both blocks · S

### Phase 2: Harvesting (manual) · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/3)
"Download a friend's program and it becomes a feature," with no AI yet.
- [ ] #20 Threat model · M
- [ ] #19 Permission model v0 + approval prompt · M
- [ ] #17 `reaper harvest <git-url>` · L
- [ ] #18 `reaper release` + update · S
- [ ] #22 Unaware test-subject programs · M
- [ ] #23 Hand-written adapter for an unaware program · M
- [ ] #21 Sandboxing research · M
- [ ] #24 `reaper doctor` · S

### Phase 3: Tethers & the Shroud · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/4)
The web of features, hand-built. Tethers are Starlark files, type-checked against block manifests before they run (D18).
- [ ] #83 Decision: Starlark tethers + tether checker · S
- [ ] #25 Event bus · L
- [ ] #26 Tether spec v0 · M
- [ ] #27 Tether runner · L
- [ ] #84 Tether checker v0 · L
- [ ] #28 Background daemon · L
- [ ] #29 Sample block: `notify` · M
- [ ] #30 **Demo: clock + calendar reminder** · M
- [ ] #31 `reaper shroud` visualization · M

### Phase 4: Local LLM · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/5)
- [ ] #32 Ollama + candidate models · S
- [ ] #33 LLM client abstraction · M
- [ ] #34 **Model eval harness** (decides models and the Tesla question) · L
- [ ] #35 `reaper ask` natural-language commands · L
- [ ] #36 Resource policy: keep Reaper light · M

### Phase 5: AI Harvesting · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/6)
The core differentiator.
- [ ] #37 Harvest analyzer · M
- [ ] #38 Generate manifest + adapter · L
- [ ] #39 Generate + run tests in a sandbox · L
- [ ] #40 Generate → test → repair loop · L
- [ ] #41 Human review screen · M

### Phase 6: AI Tethers · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/7)
- [ ] #42 `reaper tether "..."` from plain English · L
- [ ] #43 Simulated-event tether testing · L
- [ ] #44 Tether suggestions · M

### Phase 7: Friends Alpha · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/8)
- [ ] #45 Packaging + installation · L
- [ ] #46 First-run setup wizard · M
- [ ] #47 Friends alpha test plan · S
- [ ] #69 Starter Soul Blocks: pre-made, pre-tested set · M
- [ ] #55 Revisit licensing before public launch · M
- [ ] #56 Trademark and name check for "Reaper" · S

### Backlog · [milestone](https://github.com/Erouy/Reaper-Assistant/milestone/9)
Not on the critical path. Pull these in when they become relevant.
- #48 C++ sample block · #49 Desktop app · #50 Web UI with login · #51 GUI-app harvesting research · #52 The Workshop (share + download Soul Blocks) · #53 Block signing · #54 Voice interface

**Endgame: Reaper for Organizations** · epic #61 · see [docs/organizations.md](docs/organizations.md). Companies spec the functions their employees' assistants get. Starts after Phase 7.
- #62 Org profile spec (`profile.toml`) · M · #63 Deploy profiles to employee machines · L · #64 Org audit log + compliance · M · #65 Business model + pricing research · M

---

## Rough timeline

At 5–10 h/week, these are estimates and will drift:

| Phase | ~Hours | ~Weeks at 7 h/wk |
|---|---|---|
| 0 | 6 | 1 |
| 1 | 30 | 4–5 |
| 2 | 25 | 3–4 |
| 3 | 40 | 5–6 |
| 4 | 25 | 3–4 |
| 5 | 35 | 5 |
| 6 | 25 | 3–4 |
| 7 | 20 | 3 |

So expect a **hand-built working assistant (end of Phase 3) in about 3–4 months**, and AI harvesting a few months after that. That is normal for a project this size. Each phase demo is a good point to show friends or post an update.

## Adding to this file

- New idea: open an issue, put it in the right milestone (or Backlog), and add a line here.
- Decision made: add it to [docs/decisions.md](docs/decisions.md).
- Phase finished: tick the boxes, update the **Status** line at the top, and record a short demo.
