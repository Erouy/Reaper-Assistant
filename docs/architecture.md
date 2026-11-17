# Architecture

> Draft. This is the target design. The specs in `docs/spec/` (written in #6, #7, #26) are the source of truth once they exist.

## Big picture

```
          you
           │  reaper call / ask / harvest / tether / shroud
           ▼
   ┌───────────────┐        ┌──────────────────────────┐
   │   CLI          │◄──────►│   Reaper daemon (core)    │
   └───────────────┘  local │                           │
                       pipe │  Registry  (what's installed)
                            │  Process manager (run blocks)
                            │  Event bus  (route events)
                            │  Tether runner (run links)
                            │  Permissions / sandbox
                            └─────┬───────────┬─────────┘
             JSON-RPC over stdio  │           │  only when needed
            ┌─────────┬───────────┤           ▼
            ▼         ▼           ▼     ┌────────────────┐
        ┌───────┐ ┌────────┐ ┌────────┐ │ Local LLM      │
        │ clock │ │calendar│ │ notify │ │ (Ollama)       │
        │Python │ │ Node   │ │ Python │ │ harvest / tether│
        └───────┘ └────────┘ └────────┘ │ generation, ask │
         Soul Blocks in ~/.reaper/crypt └────────────────┘
```

## Principles

1. **Blocks are separate processes.** They can be written in any language, a crash in one can't take down Reaper, and they're easier to sandbox. (D3)
2. **One small contract.** Manifest (`soul.toml`) plus protocol (JSON-RPC 2.0 over stdio). If a block meets the contract, Reaper doesn't care what's inside.
3. **The LLM builds, plain code runs.** Generated adapters and tethers are ordinary files you can read. At run time no model is needed, so the idle load is near zero. (D6)
4. **Nothing generated runs without approval.** Generated code is tested in a sandbox, then shown to you. (D8)
5. **Offline by default.** The core never needs the internet. Blocks get network access only if their manifest asks and you approve.

## Soul Block contract

### Manifest: `soul.toml` (draft, finalized in #6)

```toml
spec = "0"

[block]
name        = "calendar"
version     = "0.1.0"
description = "Stores events and answers questions about them."
authors     = ["a friend"]

[run]
command = ["node", "src/main.js"]   # run from the block's folder
install = ["npm", "install"]        # optional, runs once at harvest after approval
kind    = "native"                  # or "wrapped"

[permissions]
filesystem = ["block"]   # only its own folder
network    = false
exec       = false       # may it launch other programs?

[[actions]]
name        = "list_events"
description = "List events between two times."
params      = { start = "datetime", end = "datetime" }
returns     = "list[object]"

[[events]]
name        = "event_added"
description = "Emitted after an event is created."
payload     = { title = "string", start = "datetime" }
```

Descriptions matter: in Phase 4 they become the tool descriptions the LLM reads.

### Protocol: JSON-RPC 2.0, one JSON object per line (finalized in #7)

```jsonc
// core → block: handshake
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"spec":"0"}}
// block → core
{"jsonrpc":"2.0","id":1,"result":{"spec":"0","actions":["add_event","list_events","remove_event"]}}

// core → block: call an action
{"jsonrpc":"2.0","id":2,"method":"list_events","params":{"start":"2026-11-08T00:00","end":"2026-11-09T00:00"}}
{"jsonrpc":"2.0","id":2,"result":[{"title":"Exam 3","start":"2026-11-08T10:00"}]}

// block → core at any time: an event (a notification, so it has no id)
{"jsonrpc":"2.0","method":"event","params":{"name":"event_added","payload":{"title":"Gym","start":"..."}}}

// core → block
{"jsonrpc":"2.0","id":3,"method":"shutdown"}
```

- stdout is reserved for protocol messages. **stderr is for logs**, and Reaper captures it.
- This has the same shape as MCP's stdio transport on purpose (D4, #8).

### Native vs wrapped blocks

```
native:   core ⇄ [ block speaks protocol ]

wrapped:  core ⇄ [ adapter (Python + SDK) ] ── runs ──► unaware program (CLI / files)
```

For a wrapped block, the adapter is the only Reaper-specific code. Phase 2 (#23) writes one by hand. Phase 5 (#38) has the LLM write them.

## Tethers (finalized in #26)

A tether is a small **Starlark** file (D18). Starlark is a Python dialect built to be embedded and sandboxed. It has no file, network or `import` access, so a tether can only affect the world through the blocks it was given. Draft syntax, finalized in #26:

```python
# ~/.reaper/tethers/calendar-reminders.star
load("@blocks", "calendar", "notify")

def remind(event, state):
    now = event.payload.time
    for e in calendar.list_events(start = now, end = now + minutes(10)):
        if e.id not in state.announced:
            notify.send(title = "Coming up", body = e.title)
            state.announced.add(e.id)

tether(
    name = "calendar-reminders",
    on = "clock.minute",
    handler = remind,
)
```

```
tether.star ─► parse ─► tether checker ─► review (D8) ─► runner
                         │  uses soul.toml of
                         │  every loaded block
                         └─ errors ─► author, or the LLM repair loop (#42)
```

- **Scope is the permission.** A tether can call only the blocks it `load`s from `@blocks`, which replaces the old `uses=[...]` list. A block that isn't loaded isn't bound, so the tether can't even name it. The checker rejects it before run, and the runner only hands over loaded blocks (#27).
- **Checked before approval.** The tether checker (#84) types every block call against that block's `soul.toml` actions (`params`, `returns`). It reports unknown blocks, unknown actions, wrong argument types and missing arguments, with line numbers. A tether that fails the check can't be enabled.
- **Starlark limits.** No decorators, classes or `import`, and module-level values are frozen after loading. So registration is a plain `tether(...)` call, and state that lasts between runs (`state`) and helpers like `minutes()` come from the host.
- Tethers are code rather than config because real links need logic (time windows, dedupe, formatting).
- Generated tethers (Phase 6) are this same file format, so you can always read and edit them.

## Harvest flow

```
reaper harvest <url>
  1. clone (git URL) or copy (local folder) into ~/.reaper/crypt/<name>
  2. soul.toml present? ── yes ─► validate ─┐
        │ no (Phase 5+)                      │
        ▼                                    │
     analyze program → LLM drafts manifest + adapter + tests
        → run tests in sandbox → repair loop  │
        ▼                                    │
  3. show manifest, permissions, code, test results ◄┘
  4. you approve → run install step → handshake smoke test → registered
```

## Home folder

```
~/.reaper/            (override with REAPER_HOME)
  config.toml
  crypt/<block>/      harvested blocks + their data
  tethers/*.star
  approvals.toml      permission decisions + provenance
  logs/
```

## Security model (expanded in #20)

| Threat | Mitigation | Issue |
|---|---|---|
| Malicious block from a repo | Permission prompt, sandbox, review | #19, #21 |
| AI-generated code does damage | Tests run only in a sandbox, then human approval. Tethers are Starlark, with no file or network access (D18) | #39, #41 |
| Prompt injection via a program's README or source | Analyzer treats input as untrusted; LLM output is always reviewed, never auto-run | #37, #20 |
| Tether calls blocks it shouldn't | Only `load`ed blocks are in scope: rejected by the tether checker before run, unbound at run time | #27, #84 |
| Data leaving the machine | Core is offline; network is a per-block permission | #19 |

Honest v0 note: permission enforcement before sandboxing (#21) is best-effort. The docs and UI must say so.
