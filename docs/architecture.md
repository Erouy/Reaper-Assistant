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

### Manifest: `soul.toml` (spec: [docs/spec/soul-manifest.md](spec/soul-manifest.md))

```toml
spec = "0"

[block]
name        = "calendar"
version     = "0.1.0"
description = "Stores events and answers questions about them."
authors     = ["a friend"]

[run]
command = ["node", "main.js"]       # run from the block's folder
install = ["npm", "install"]        # optional, runs once at harvest after approval
kind    = "native"                  # or "wrapped"

[permissions]
filesystem = ["data"]    # read/write its own data folder (~/.reaper/data/calendar/)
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

Descriptions matter: in Phase 4 they become the tool descriptions the LLM reads. The spec also covers types, optional params, naming rules and the portability rules every block follows (D16).

### Protocol: JSON-RPC 2.0, one JSON object per line (spec: [docs/spec/protocol.md](spec/protocol.md))

```jsonc
// core → block: handshake
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"spec":"0","reaper":"0.1.0","block":"calendar"}}
// block → core
{"jsonrpc":"2.0","id":1,"result":{"spec":"0","actions":["add_event","list_events","remove_event"],"events":["event_added"]}}

// core → block: call an action (the method is the action name)
{"jsonrpc":"2.0","id":2,"method":"list_events","params":{"start":"2026-11-08T00:00","end":"2026-11-09T00:00"}}
{"jsonrpc":"2.0","id":2,"result":[{"id":"e1f0","title":"Exam 3","start":"2026-11-08T10:00:00-08:00","end":null}]}

// block → core at any time: an event (a notification, so it has no id)
{"jsonrpc":"2.0","method":"event","params":{"name":"event_added","payload":{"id":"e1f0","title":"Gym","start":"..."}}}

// core → block
{"jsonrpc":"2.0","id":3,"method":"shutdown","params":{}}
{"jsonrpc":"2.0","id":3,"result":null}
```

- stdout is reserved for protocol messages. **stderr is for logs**, and Reaper captures it.
- A block must also exit when its stdin closes, the one shutdown signal that works on every OS.
- This has the same shape as MCP's stdio transport on purpose (D4, #8).

### Native vs wrapped blocks

```
native:   core ⇄ [ block speaks protocol ]

wrapped:  core ⇄ [ adapter (Python + SDK) ] ── runs ──► unaware program (CLI / files)
```

For a wrapped block, the adapter is the only Reaper-specific code. Phase 2 (#23) writes one by hand. Phase 5 (#38) has the LLM write them.

### Running a block (`reaper.process`, #10)

`BlockProcess` starts a block from its manifest, performs the handshake, and turns `call("list_events", {...})` into a request. Before anything is sent, it checks the params against the manifest. It waits for the answer with a time limit (the manifest's `timeout`, else `calls.timeout`), and passes events to a callback. A crash, a timeout or a stray line on stdout becomes a clear Python exception (`BlockCrashed`, `CallTimeout`, `ProtocolViolation`, ...) that names the block, and includes its last stderr lines when it crashed. `BlockManager` runs several blocks by name. Each block has two helper threads, one per output pipe (D22). In v0 nothing restarts automatically.

Known v0 limit: killing a block kills only its own process. If a wrapped block starts another program and then crashes, that program can keep running. Windows Job Objects (or process groups on Linux) fix this, and belong with sandboxing (#21).

## CLI v0 (#11)

```
reaper list                                  blocks Reaper can see, and whether they're usable
reaper info <block | folder>                 actions, events, permissions, from the manifest
reaper call <block> <action> key=value ...   start the block, run one action, print JSON, stop it
```

- **Finding blocks** (`reaper.registry`): the Crypt first, then the folders in `REAPER_BLOCK_PATH` (D25). A broken manifest is listed as `broken`, not hidden, and `reaper info <folder>` shows every problem.
- **`call` params** are `key=value`. Values are converted using the manifest's types (`seconds=2` becomes a number, `tags='["a"]'` a list), then checked against the manifest before the block starts.
- **Exit codes:** `0` success, `1` the block or action failed, `2` bad usage (unknown block or action, bad params).
- Each `call` starts the block and stops it again. With the daemon (#28), calls will go to blocks that are already running.

## Tethers (finalized in #26)

A tether is a small Python file:

```python
from reaper.tether import tether, on

@tether(name="calendar-reminders", uses=["clock", "calendar", "notify"])
@on("clock.minute")
def remind(event, blocks, state):
    now = event.payload["time"]
    for e in blocks.calendar.list_events(start=now, end=now.plus(minutes=10)):
        if e["id"] not in state.announced:
            blocks.notify.send(title="Coming up", body=e["title"])
            state.announced.add(e["id"])
```

- A tether may only call the blocks listed in `uses`. Reaper enforces this, and the review screen shows it.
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

Created on the first run of any `reaper` command (#16).

```
~/.reaper/            (override with REAPER_HOME)
  config.toml         settings; created with every line commented out
  crypt/<block>/      harvested blocks (code only, treated as read-only)
  data/<block>/       each block's own data (REAPER_DATA_DIR, D18)
  logs/reaper.log     rotating log: 1 MB, 3 old files kept
  tethers/*.py        (Phase 3)
  approvals.toml      permission decisions + provenance (Phase 2, #19)
```

**Config is layered:** built-in defaults, then an org layer (future, #62), then the user's `config.toml`. Later layers win, one setting at a time. Unknown settings are errors with a "did you mean" hint, like the manifest (D19). v0 settings:

| Setting | Default | Meaning |
|---|---|---|
| `log.level` | `"INFO"` | How much goes into `logs/reaper.log` |
| `calls.timeout` | `30` | Seconds to wait for a block to answer, unless its manifest sets `timeout` |

**Logs:** everything goes to `logs/reaper.log`. The terminal shows only warnings and errors, unless you pass `--verbose` (`-v`), which shows everything, and also writes DEBUG to the file. Each block's stderr is logged as `reaper.block.<name>`, at the level its line starts with (`INFO`, `WARNING`, ...), see the protocol spec.

Known v0 limit: two Reaper processes writing one log at once (later: the daemon plus a CLI command) can make rotation fail on Windows, which can't rename an open file. Revisit with the daemon (#28).

## Security model (expanded in #20)

| Threat | Mitigation | Issue |
|---|---|---|
| Malicious block from a repo | Permission prompt, sandbox, review | #19, #21 |
| AI-generated code does damage | Tests run only in a sandbox, then human approval | #39, #41 |
| Prompt injection via a program's README or source | Analyzer treats input as untrusted; LLM output is always reviewed, never auto-run | #37, #20 |
| Tether calls blocks it shouldn't | `uses` enforced by the runner | #27 |
| Data leaving the machine | Core is offline; network is a per-block permission | #19 |

Honest v0 note: permission enforcement before sandboxing (#21) is best-effort. The docs and UI must say so.
