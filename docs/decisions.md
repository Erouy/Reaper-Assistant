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
