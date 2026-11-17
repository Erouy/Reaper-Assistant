# Decisions Log

Short records of *why* things are the way they are. Add new ones at the bottom. If a decision is reversed, don't delete it: mark it **Superseded by Dxx**.

---

**D1: CLI first** · 2026-11-07 · Accepted
The command line is the fastest interface to build and test, and it forces a clean core API that a desktop or web UI can sit on later (#49, #50).

**D2: Python for the core** · 2026-11-07 · Accepted
Considered Python and C++ (your two strongest languages). Python wins because: the best local-LLM tooling (Ollama client, llama.cpp bindings, structured output libs) is Python-first; iteration is fast; code is easy to *read* (you'll mostly review code, not write it); and the core is I/O-bound (managing processes and messages), so C++ speed doesn't help. Performance-critical pieces could be native later, but none are planned. Tooling: `uv`, `ruff`, `pytest`.

**D3: Soul Blocks run as separate processes** · 2026-11-07 · Accepted
This allows any language, isolates crashes, makes sandboxing possible, and matches how real downloaded programs already run. The cost is per-message overhead, which is negligible for an assistant.

**D4: Protocol is JSON-RPC 2.0 over stdio, one message per line** · 2026-11-07 · Accepted, revisit in #8
Language-neutral, trivial to implement, easy to debug (it's readable text), and the same shape as MCP's stdio transport, so MCP compatibility stays cheap.

**D5: Manifests are TOML (`soul.toml`)** · 2026-11-07 · Accepted
Readable and supports comments; Python reads it with the stdlib (`tomllib`). Same style as `pyproject.toml`.

**D6: The LLM is used at build time, not run time** · 2026-11-07 · Accepted
The model generates adapters and tethers, which are saved as plain code. At run time, tethers execute without a model. This keeps idle load near zero and makes behavior predictable and reviewable. Exception: `reaper ask` (natural language) needs the model on demand.

**D7: Ollama is the first LLM backend, behind an interface** · 2026-11-07 · Accepted
Easiest local setup on Windows, handles GPU offload and model download. Wrapped in `reaper.llm` so llama.cpp or others can replace it (#33).

**D8: All generated code needs human approval** · 2026-11-07 · Accepted
Generated adapters and tethers are tested in a sandbox and then shown to the user (#41). Never auto-enabled. This is both a safety requirement and a product trust feature.

**D9: Second sample block is Node.js, not C++** · 2026-11-07 · Accepted
The point is to prove language independence. Node is already installed; C++ needs a compiler toolchain that isn't set up yet. A C++ block is in the backlog (#48).

**D10: Windows is a first-class platform; Linux is tested in CI** · 2026-11-07 · Accepted
The dev machine is Windows 10, and early testers (friends) are likely on Windows. Avoid Unix-only assumptions such as fork, signals, and `/tmp`.

**D11: v1 Soul Blocks are CLI programs and scripts** · 2026-11-07 · Accepted
These are the most feasible to harvest automatically. GUI apps with no API are deferred (#51).

**D12: Reaper is proprietary, all rights reserved** · 2026-11-07 · Accepted (#1)
Considered Apache-2.0 (lets anyone copy and sell the code, which is the opposite of the goal) and BSL 1.1 (source-available, but each version automatically becomes open source after its change date). The goal is that the code belongs to the Owner and is used only with written permission, so the license is proprietary. Testers sign `legal/TESTER_AGREEMENT.md`. Anyone whose code is merged signs `legal/CONTRIBUTOR_AGREEMENT.md` first, so ownership of the repo's code stays with the Owner. Revisit before public launch (BSL for the core is still an option then).

**D13: Third-party Soul Blocks are never restricted** · 2026-11-07 · Accepted (#1)
Code that other people write stays theirs under their own license, even when it is harvested into or tethered inside the Shroud. Anyone may implement the protocol and manifest format without permission. The Soul Block SDK stays proprietary, but anyone with access may use it, and redistribute it unmodified, only as part of a Soul Block (LICENSE section 4). Files Reaper generates for a user (adapters, tethers) belong to that user. Before a public launch, consider a permissive license (e.g. Apache-2.0) for the SDK and specs so the block ecosystem can grow.

**D14: "Tether" and "the Shroud" are final names** · 2026-11-07 · Accepted (#5)
Links between Soul Blocks are Tethers, and the whole web is the Shroud. CLI verbs (uninstall, daemon start/stop) are still open in #5.

**D15: CLI verbs are `release`, `wake` and `rest`, with hidden plain aliases** · 2026-11-08 · Accepted (#5)
`reaper release <block>` uninstalls (the opposite of `harvest`). `reaper wake` and `reaper rest` start and stop the background daemon (#28), and "Reaper is awake" reads naturally in `reaper status`. Considered banish and exorcise (too harsh or long to type), rise/slumber and summon/dismiss (less obvious; "summon" could sound like calling a block), and plain words (lose the theme). Plain aliases (`install`, `uninstall`, `start`, `stop`) also work but are hidden from `--help`, so the docs stay themed while new users and testers can still guess a command.

**D16: Soul Blocks are local by default, portable, and shareable by choice** · 2026-11-08 · Accepted
A Soul Block is made by the user, for their own assistant, and stays on their machine. Every block is packaged to be self-contained (manifest, adapter, tests, provenance, no machine-specific paths), so it works in any other Reaper. A user may *choose* to share a block. The long-term home for sharing is the Workshop (#52), a site like Steam Workshop where people upload and download blocks, with signing (#53). Pre-made, well-tested starter blocks (#69) exist for people who'd rather download than generate, and anyone can contribute their own. Shared blocks stay their author's property (D13).

**D17: Harvest from a git URL or a local folder** · 2026-11-08 · Accepted
`reaper harvest <git-url>` clones a repo. `reaper harvest <path>` uses a folder already on the machine (your own scripts, a downloaded program, a block someone sent you). Both go through the same validate → approve → install flow. Later sources (a Workshop download, a single file, an archive) plug into the same step.

**D18: Tethers are Starlark, type-checked against manifests** · 2026-11-17 · Accepted (#83)
Tethers were planned as Python files (#26 and the first architecture draft). Python can't be sandboxed reliably in-process (#21): a tether could `import os` and do anything. Tethers are now written in **Starlark**, a Python dialect made for embedding (Bazel, Buck2) with no file, network or `import` access, so a tether can only act through the blocks handed to it. It still reads like Python, so people can review it easily and models already write it well.

On top of that, a **tether checker** (#84) types every block call against the block's `soul.toml` before a tether is approved or run. It catches the mistakes a small local model makes (#42) before anything executes, and its errors feed the repair loop. A tether reaches blocks only through `load("@blocks", ...)`, so the `uses` rule (#27) becomes a scope rule: a block that isn't loaded isn't bound.

Considered: Python with runtime `uses` checks (not sandboxable), Lua (its I/O must be stripped by hand, and models know it less well), YAML config like Home Assistant (too weak for real logic, which is why tethers are code), a brand-new language (no model has seen it, so generation suffers).

Open questions, settled in #26 and #84:

- How Starlark runs next to the Python core (D2): a Python binding, or a separate Rust process (starlark-rust) that speaks JSON-RPC like a block (D3).
- Whether the checker can build on starlark-rust's optional type annotations and typechecker by turning each manifest into typed stubs, or must be written from scratch. Check this before writing one.
- Exact syntax for registration, events and state.

Affects #21, #26, #27, #41, #42, #43.
