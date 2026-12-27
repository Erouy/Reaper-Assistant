# Reaper protocol spec v0

> **Status:** v0, draft. Anything may still change before v1. Written in #7. Compared with MCP in #8 ([notes](../research/mcp-spike.md), D20).
> Companion spec: [soul-manifest.md](soul-manifest.md) (the `soul.toml` that describes a block).

This is how Reaper (the **core**) talks to a running Soul Block (the **block**). It is [JSON-RPC 2.0](https://www.jsonrpc.org/specification), one message per line, over the block's stdin and stdout. Any language that can read and write lines of JSON can implement it. The Python SDK (#12) implements the block side for Python, and the `calendar` sample (#14) implements it by hand in JavaScript in about 100 lines.

The key words **must**, **must not**, **should** and **may** mean what they mean in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

---

## A full session

Lines starting `→` are written by the core to the block's stdin; `←` are written by the block to its stdout. Comments are not part of the wire format.

```jsonc
// 1. Handshake
→ {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"spec":"0","reaper":"0.1.0","block":"calendar"}}
← {"jsonrpc":"2.0","id":1,"result":{"spec":"0","actions":["add_event","list_events","remove_event"],"events":["event_added"]}}

// 2. Call an action. The method is the action name; params are always named.
→ {"jsonrpc":"2.0","id":2,"method":"add_event","params":{"title":"Exam 3","start":"2026-11-09T10:00"}}
// 3. The block announces an event (a notification: no id) ...
← {"jsonrpc":"2.0","method":"event","params":{"name":"event_added","payload":{"id":"e1f0","title":"Exam 3","start":"2026-11-09T10:00:00-08:00"}}}
// ... and answers the call.
← {"jsonrpc":"2.0","id":2,"result":{"id":"e1f0","title":"Exam 3","start":"2026-11-09T10:00:00-08:00","end":null}}

→ {"jsonrpc":"2.0","id":3,"method":"list_events","params":{"start":"2026-11-09T00:00","end":"2026-11-10T00:00"}}
← {"jsonrpc":"2.0","id":3,"result":[{"id":"e1f0","title":"Exam 3","start":"2026-11-09T10:00:00-08:00","end":null}]}

// 4. An action that fails
→ {"jsonrpc":"2.0","id":4,"method":"remove_event","params":{"id":"nope"}}
← {"jsonrpc":"2.0","id":4,"error":{"code":1000,"message":"No event with id 'nope'."}}

// 5. Shutdown
→ {"jsonrpc":"2.0","id":5,"method":"shutdown","params":{}}
← {"jsonrpc":"2.0","id":5,"result":null}
// The core closes stdin; the block exits with code 0.
```

Meanwhile the block may write anything it likes to **stderr**, e.g. `INFO loaded 1 event from events.json`. Reaper puts it in its log.

---

## Transport

- The core starts the block as a child process (see [Starting a block](#starting-a-block)) and connects to its **stdin**, **stdout** and **stderr**.
- **stdin** carries messages from core to block; **stdout** carries messages from block to core.
- Each message is one JSON object encoded as **UTF-8**, on **one line**, ending with `\n`. JSON escapes newlines inside strings (`\n`), so a message never contains a raw newline.
  - A receiver **must** accept a `\r` before the `\n` (Windows text-mode output does this) and **should** ignore empty lines.
- **stdout is for protocol messages only.** A block **must not** print anything else there: not a banner, not a debug line, not a progress bar. A line that isn't a valid message is a [protocol violation](#protocol-violations), and Reaper stops the block. If a wrapped program prints to stdout, the adapter must capture that output instead of letting it through.
- **stderr is for logs.** Free-form UTF-8 text, one entry per line. Reaper captures it into its log file, tagged with the block name. A line **may** start with a level (`DEBUG`, `INFO`, `WARNING` or `ERROR`, then a space), and Reaper logs it at that level; any other line is logged as `INFO`. Output on stderr never means an error by itself.
- JSON-RPC **batches** (an array of messages on one line) are not used. A block that receives one **should** answer with error `-32600`.
- Every message includes `"jsonrpc": "2.0"`.

## Starting a block

The core:

1. Resolves `run.command` from the manifest: substitutes placeholders such as `{python}`, then finds the program (see [soul-manifest.md](soul-manifest.md#the-first-element-of-command)).
2. Creates the block's data folder if it doesn't exist.
3. Starts the program with:
   - **working directory:** the block folder,
   - **no shell**: the arguments are passed exactly as listed,
   - **environment:** the user's environment plus:

     | Variable | Value |
     |---|---|
     | `REAPER_SPEC` | The spec version the core speaks, e.g. `0` |
     | `REAPER_BLOCK` | The block's name, e.g. `calendar` |
     | `REAPER_DATA_DIR` | Absolute path of the block's data folder, e.g. `C:\Users\you\.reaper\data\calendar` |

   (In v0 the block inherits the user's whole environment. Narrowing it is part of sandboxing, #21.)
4. Sends `initialize`.

A block **should** be ready to read stdin as soon as it starts, and **should** do slow set-up work (loading files, connecting to a program it wraps) before answering `initialize`, not after.

## Lifecycle

```
 start ──► initialize ──► ready: actions, events ──► shutdown ──► exit
             (handshake)                               │
                                    stdin closed ──────┘ (also exit)
```

### `initialize` (core → block, request)

The first message the core sends. Params:

| Field | Type | Meaning |
|---|---|---|
| `spec` | string | The spec version the core speaks: `"0"`. |
| `reaper` | string | The core's version, e.g. `"0.1.0"`. For logs only. |
| `block` | string | The block's name, as in its manifest. |

The block replies with:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `spec` | string | yes | The spec version the block speaks. Must equal the one it was offered. |
| `actions` | list of strings | yes | The names of the actions it implements. |
| `events` | list of strings | no | The names of the events it may emit. |

If the block doesn't support the offered `spec`, it answers with error `1002` and puts the versions it does support in `data`: `{"supported": ["1"]}`.

The core then checks the reply against the manifest:

- An action in the manifest that the block **doesn't** report: the block fails to start, with an error naming the missing actions. The manifest promised something the block can't do.
- An action the block reports that **isn't** in the manifest: a warning, and the action can't be called. The user approved the manifest, not the block's own claims.
- `events` is compared the same way, but a mismatch is only a warning.

Before it has answered `initialize`, a block **must not** write anything to stdout. A request other than `initialize` that arrives first gets error `1001`.

### Action calls (core → block, request)

- `method` is the action name from the manifest, e.g. `"list_events"`.
- `params` is always an **object** of named parameters, `{}` if there are none. Never an array.
- The core checks params against the manifest **before** sending: unknown, missing and wrongly typed params never reach the block. Blocks **should** still validate, because they may also be run by hand.
- The block answers with **either** `result` (any JSON value, `null` included) **or** `error`, never both.

The core **may** send several requests without waiting for answers, and the block **may** answer them in any order; the `id` matches each answer to its request. A block **may** also simply handle one request at a time. The core's ids are integers, unique within one run of the block.

### Events (block → core, notification)

```json
{"jsonrpc":"2.0","method":"event","params":{"name":"minute","payload":{"time":"2026-11-08T14:03:00-08:00"}}}
```

| Field | Type | Meaning |
|---|---|---|
| `name` | string | The event's name, as declared in the manifest's `[[events]]`. Not prefixed with the block name. |
| `payload` | object | The event's data, as declared by `payload` in the manifest. `{}` if it has none. |

- An event is a **notification**: it has no `id`, and the core never answers it.
- A block **may** emit events at any time after it has answered `initialize` and before it answers `shutdown`. Events are not tied to a request: the calendar emits `event_added` while handling `add_event`, the clock emits `minute` on its own.
- The core drops (and logs) an event that isn't in the manifest. A payload that doesn't match the manifest is logged as a warning but still delivered in v0.
- Delivery is best effort. If the core is busy or not listening (no Tether uses the event yet), the event is lost. Blocks must not depend on an event being seen.

### `shutdown` (core → block, request)

- No params (`{}`).
- The block stops what it is doing, saves anything it needs to, answers with `result: null`, and exits with code 0.
- In-flight requests may be abandoned; the core has already given up on them.
- After answering `shutdown`, the block **must not** write anything else to stdout.
- Any request after `shutdown` gets error `1003`.

The core waits **2 seconds** after sending `shutdown` (the *grace period*), closing stdin once the answer arrives. If the block hasn't exited by then, the core kills it.

### Closed stdin

When a block's stdin reaches end-of-file, the block **must** exit promptly, whether or not it got `shutdown`. This is what happens if Reaper crashes or is killed, and it is the only shutdown signal that works the same on every OS (there are no POSIX signals on Windows, D10). It is also the shutdown signal MCP uses (#8).

## Errors

An error response has the standard JSON-RPC shape:

```json
{"jsonrpc":"2.0","id":4,"error":{"code":1000,"message":"No event with id 'nope'.","data":{"id":"nope"}}}
```

- `message` is a short sentence a person (or the LLM, in Phase 4) can act on. Say what was wrong and, if possible, what would be right: `"seconds must be between 0 and 3600, got 5000."` beats `"bad value"`.
- `data` is optional and may be any JSON value.

### Codes

| Code | Name | Use it when |
|---|---|---|
| `-32700` | Parse error | A line on stdin is not valid JSON. `id` is `null`. |
| `-32600` | Invalid request | Valid JSON, but not a valid request (missing `method`, a batch, ...). |
| `-32601` | Method not found | No action with that name. |
| `-32602` | Invalid params | Params are missing, unknown or the wrong type. |
| `-32603` | Internal error | A bug in the block (an unexpected exception). Put details on stderr. |
| `1000` | Action failed | The action ran and could not do what was asked: the event doesn't exist, the file is locked, the wrapped program returned an error. **This is the normal "it didn't work" error.** |
| `1001` | Not initialized | A request arrived before `initialize`. |
| `1002` | Unsupported spec | `initialize` offered a spec version the block doesn't speak. `data.supported` lists the ones it does. |
| `1003` | Shutting down | A request arrived after `shutdown`. |

- Codes `1000`–`1999` are reserved for this spec; codes not listed above must not be used yet.
- A block **may** use codes `2000` and up for its own errors, and should describe them in its README. The core treats them like `1000`.
- Codes `-32768` to `-32000` are reserved by JSON-RPC (and MCP partitions that range for itself). Apart from the five standard codes above, a block **must not** use them.

### Errors the core makes itself

Some failures never cross the wire, because they happen in the core. The core reports them to whoever made the call (the CLI, a Tether) as errors of its own:

| Failure | What the core does |
|---|---|
| **Timeout:** no answer within the call's time limit (manifest `timeout`, else 30 s; 10 s for `initialize`) | Fails the call. If the answer arrives later, it is logged and dropped. The block keeps running. |
| **Crash:** the block exits, or closes stdout, while calls are waiting | Fails every waiting call, including the exit code and the last lines of stderr. No automatic restart in v0. |
| **Protocol violation** (below) | Kills the block and fails every waiting call, quoting the bad line. |

### Protocol violations

The core treats these as fatal for the block, because after any of them it can't trust the stream:

- a line on stdout that isn't JSON, or isn't a JSON object,
- a message without `"jsonrpc": "2.0"`,
- a response whose `id` the core never sent,
- a response with both `result` and `error`, or neither,
- anything on stdout before the `initialize` answer, or after the `shutdown` answer.

Being strict is deliberate. A stray `print()` in an adapter is the most common bug a generated adapter will have (Phase 5), and failing loudly with the offending line is what lets the repair loop (#40) find and fix it.

## Names and reserved methods

- Action names follow the manifest's [naming rule](soul-manifest.md#names) (`^[a-z][a-z0-9_]*$`), so they can never contain `/` or `.`.
- `initialize`, `shutdown` and `event` are protocol methods and can't be action names.
- **Every future protocol method will contain a `/`** (for example `reaper/ping` or `reaper/cancel`), so it can never collide with an action. JSON-RPC's own reserved prefix, `rpc.`, contains a `.` and can't collide either.
- A block **must** ignore notifications it doesn't recognise, so that the core can add new ones later without breaking old blocks.
- In v0 a block **must not** send requests to the core; the core answers any it gets with `-32601`. (Blocks asking the core for things, such as calling another block, is a Tether's job, not a block's.)

## Versioning

The protocol shares its version with the manifest format: one **Soul Block spec**, currently `"0"`. See [soul-manifest.md](soul-manifest.md#versioning). The `initialize` handshake is where versions meet: the core offers one, the block accepts or answers `1002`.

## Not in v0

- **Cancelling** a call (`reaper/cancel`). Today the core just stops waiting.
- **Progress** for long actions.
- **Subscriptions:** the core receives every event a block emits; filtering happens in the core (Phase 3, #25).
- **Block → core requests** (asking the user something, calling another block).
- **Restart policy** for crashed blocks (the daemon, #28, will need one).
