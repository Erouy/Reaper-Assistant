# Vision

## The idea in one paragraph

Reaper is a **modular, offline assistant**. On its own it does almost nothing. Its power comes from **Soul Blocks**. The user picks any program they want in their assistant (a clock, a calendar, an aim trainer, their own script or someone else's repo), and Reaper **harvests** it: it turns that program into a Soul Block, a feature the assistant can use, even if the program was never designed to work with Reaper. Soul Blocks are made **locally, by each user, for their own assistant**. They stay on the user's machine unless the user chooses to share them. It then **tethers** unrelated blocks together into new features ("remind me before calendar events" from a clock and a calendar written in different languages by different people). The result is a web of features, **the Shroud**, built around what each user actually wants. All of this runs on a local LLM, so nothing leaves the user's machine.

## Why it's different

There are many assistants. Most are either:
- **rigid**: a fixed set of features chosen by the company that makes them, or
- **modular only for developers**: plugins have to be written *for* that assistant, so the modules match the needs of whoever wrote them.

Reaper aims for **any program becomes a module, and any modules can be combined**, done locally.

## Prior art (as of Nov 2026)

| Project | What it does | How Reaper differs |
|---|---|---|
| **Zapier, IFTTT, n8n, Node-RED** | Connect apps with triggers → actions | A human writes a connector per app, and the app needs an API. Mostly cloud-based (n8n and Node-RED can self-host). |
| **MCP (Model Context Protocol)** | Standard way for a program to expose tools to any AI | The closest relative. An MCP server is basically a native Soul Block. But the app author must write it. Reaper *generates* the equivalent for programs that don't have one. See issue #8. |
| **Leon AI, OpenVoiceOS / Mycroft** | Open-source, offline, modular assistants | Skills must be written specifically for that assistant. |
| **Home Assistant** | Local automation hub with integrations, now with LLM features | Integrations are hand-written per device or service, and it focuses on the smart home. |
| **Open Interpreter and similar agents** | Local LLM that writes and runs code on your machine | General-purpose, with no persistent module system and no review or sandbox model. |
| **Apple Shortcuts / App Intents, Windows + MCP** | OS assistant chains actions that apps expose | Closed, platform-locked, and only covers apps that opt in. |

**What's new in Reaper:** the combination of (1) automatically generating adapters for programs that were *not built to integrate*, (2) testing them before trusting them, (3) persistent, user-approved links between them, and (4) doing all of it offline on consumer hardware. Each piece exists somewhere. As far as we know, no well-known project combines them.

**Strategic note:** compatibility with MCP could be a big advantage. If any existing MCP server works as a Soul Block, Reaper launches with an ecosystem of blocks, and its own strength (harvesting the programs that *aren't* MCP) adds on top. Issue #8 evaluated this (D20): Soul Blocks keep their own small protocol, because MCP has no events, and Reaper reaches MCP through bridges (MCP servers as blocks, and Reaper as an MCP server).

## Is it a good idea?

**As a first personal project: yes.** It touches process management, cross-language communication, plugin architecture, security design, local LLMs, and automated testing. Every phase produces something you can demo, even if later phases change.

**As a product: plausibly.** The main risks:
- **Reliability of generated adapters.** Small local models make mistakes. Mitigation: tests, a repair loop, human review, and an eval harness to measure progress (#34).
- **Security.** Running a model locally removes the "my data goes to a company" concern. It does **not** remove the "AI-written code runs on my computer" concern. Generated code can still delete files. Permissions, sandboxing, and human approval are core features (#19, #20, #21, #41), and doing them well is a selling point for a privacy-focused product.
- **Big players moving in.** Operating systems are adding MCP-style integration. Reaper's angle is local-only, works with programs that don't opt in, and user-curated.

## Is it feasible?

It depends on what the Soul Block is:

| Soul Block type | Feasibility |
|---|---|
| Program with an API, an MCP server, or files it reads and writes | Very feasible |
| CLI program with `--help`, or a script or library with source code | **Feasible now**, with a test-and-repair loop. This is the v1 target. |
| Compiled GUI app with no API | Very hard: needs UI automation or vision. Backlog (#51). |

The key design choice that makes it feasible on a home PC: **the LLM works at build time, not at run time.** It writes adapters and tethers once, and those are then plain code that runs with almost no load. The model is only loaded when harvesting, creating a tether, or answering a natural-language request (see `hardware.md`).

## Long-term direction

- Interfaces: CLI first, then a desktop app, then a web UI with login (#49, #50).
- Distribution: friends alpha (Phase 7) with a set of pre-made, well-tested starter blocks (#69), then **the Workshop** (#52): a website, like Steam Workshop, where users can share Soul Blocks they made and download other people's, with signing (#53). Sharing is always opt-in (D16).
- Organizations (endgame): companies define the blocks, tethers and permission rules their employees' assistants get, and roll them out to staff. This would be a second market alongside consumers, not a replacement: same app, optional company layer. See [organizations.md](organizations.md) and #61.
- Business model ideas for later: open-core (free core + SDK, paid hosted registry or pro features), or a one-time paid app. The license choice (#1) should leave these options open.
