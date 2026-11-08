# Decisions Log

Short records of *why* things are the way they are. Add new ones at the bottom. If a decision is reversed, don't delete it: mark it **Superseded by Dxx**.

---

**D1: CLI first** · 2026-11-07 · Accepted
The command line is the fastest interface to build and test, and it forces a clean core API that a desktop or web UI can sit on later (#49, #50).

**D2: Python for the core** · 2026-11-07 · Accepted
Considered Python and C++ (your two strongest languages). Python wins because: the best local-LLM tooling (Ollama client, llama.cpp bindings, structured output libs) is Python-first; iteration is fast; code is easy to *read* (you'll mostly review code, not write it); and the core is I/O-bound (managing processes and messages), so C++ speed doesn't help. Performance-critical pieces could be native later, but none are planned. Tooling: `uv`, `ruff`, `pytest`.

**D3: Soul Blocks run as separate processes** · 2026-11-07 · Accepted
This allows any language, isolates crashes, makes sandboxing possible, and matches how real downloaded programs already run. The cost is per-message overhead, which is negligible for an assistant.

**D4: Protocol is JSON-RPC 2.0 over stdio, one message per line** · 2026-11-07 · Accepted, confirmed by D20 (#8)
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

**D18: A block's data lives outside its code folder** · 2026-11-08 · Accepted (#6)
Each block gets `~/.reaper/data/<block>/`, passed to it as `REAPER_DATA_DIR`, and must treat its own folder in the Crypt as read-only. Considered keeping data inside `crypt/<block>/` (the original sketch), but then updating (#18) or re-harvesting a block has to carefully avoid deleting the user's data, and a shared block folder could accidentally include someone's personal data. With a separate folder, code can be replaced freely, and `release` can ask whether to keep the data.

**D19: Manifest v0 is small and strict** · 2026-11-08 · Accepted (#6)
`soul.toml` uses a tiny type vocabulary (`string`, `int`, `float`, `bool`, `datetime`, `object`, `list[T]`, `any`, `null`), one naming rule for everything (`^[a-z][a-z0-9_]*$`), and treats unknown keys as errors with a "did you mean" hint. Small and strict because a small local model has to write these files in Phase 5: fewer choices means fewer mistakes, and strict checking turns its mistakes into clear errors the repair loop (#40) can act on, instead of blocks that load but quietly misbehave. The types map directly onto JSON Schema, so MCP and LLM tool calls stay easy.

**D20: Soul Blocks speak Reaper's own protocol, not MCP; MCP is reached through bridges** · 2026-11-08 · Accepted (#8)
Considered (a) MCP as-is, (b) MCP plus Reaper extensions, and (c) our own small protocol with bridges. MCP (spec 2026-07-28) has no block-defined events, only a fixed list of notifications, and events are what Tethers run on. It also has no manifest or permissions, so `soul.toml` is needed either way. Its session model was replaced within a year, which every block and generated adapter would have to track. So blocks speak the small protocol in `docs/spec/protocol.md`, which is deliberately MCP-shaped (newline JSON-RPC, stderr logs, exit on closed stdin). MCP's ecosystem is reached through the core instead: MCP servers can run as blocks (`kind = "mcp"`, manifest generated from `tools/list`), and `reaper mcp` can expose Reaper's blocks to MCP hosts. Revisit if MCP adds named, subscribable server events. Full notes: `docs/research/mcp-spike.md`.

**D21: The manifest loader uses plain dataclasses, not pydantic** · 2026-11-08 · Accepted (#9)
The issue allowed either. Plain dataclasses keep Reaper free of runtime dependencies, which matters because it ships to friends' machines (Phase 7). They also let the error messages say exactly what we want: every problem at once, in file order, with a location like `actions.list_events.params.start` and a fix hint, instead of pydantic's generic validation errors. The cost is about 300 lines of hand-written checks, covered by one fixture per error.

**D22: The process manager uses threads, not asyncio** · 2026-11-08 · Accepted (#10)
Each running block gets two small threads: one reads its stdout and matches answers to calls by id, and one copies its stderr into the log. A call is a plain blocking function with a time limit (`block.call("now")`). asyncio would work too (and is fine on Windows), but everything that calls blocks is synchronous: the CLI now, and Tethers, whose planned API is `blocks.calendar.list_events(...)`. asyncio would push `async`/`await` into all of that code, and into code an LLM writes in Phase 6. Threads keep it simple. Revisit if the daemon (#28) needs to run hundreds of blocks at once.

**D23: The Python SDK ships inside Reaper, and Python blocks run on Reaper's own Python** · 2026-11-08 · Accepted (#12)
`reaper_sdk` is a second top-level package in the same install as `reaper`. A block's `{python}` placeholder becomes the interpreter running Reaper, which can always `import reaper_sdk`. So a Python block works anywhere Reaper is installed, with no `pip install` and no guessing which `python` is on PATH (on Windows it may open the Microsoft Store), which keeps blocks portable (D16). The SDK is a single standard-library file. The cost: in v0, Python blocks can't have their own dependencies. Per-block environments (`run.install` into a private venv) come later, when a real block needs one.

**D24: The CLI uses argparse** · 2026-11-08 · Accepted (#11)
Considered Typer (nicer help, type hints become options) and argparse (stdlib). argparse wins: Reaper keeps zero runtime dependencies (D21), it was already in use, and its help is good enough. Hidden plain-word aliases (D15) are done with a small table that swaps the alias for the real command before parsing, because argparse's own `aliases=` shows them in `--help`. `HIDDEN_ALIASES` in `cli.py` gets an entry as each themed command lands.

**D25: `REAPER_BLOCK_PATH` lets Reaper use blocks that aren't installed** · 2026-11-08 · Accepted (#11)
Until `reaper harvest` (#17) installs blocks into the Crypt, Reaper needs a way to find the sample blocks. `REAPER_BLOCK_PATH` lists extra folders, separated like `PATH`, each either a block folder or a folder of them, e.g. the repo's `blocks/`. Blocks are used in place: nothing is copied. The Crypt is searched first, and on a name clash the first block found wins and the other is listed as a duplicate. It stays useful after harvest exists, for block authors testing a block they're writing. Considered copying the samples into the Crypt by hand (a manual harvest, but every edit then needs a re-copy) and auto-detecting the repo (magic that wouldn't exist for testers).
