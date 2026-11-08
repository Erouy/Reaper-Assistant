# Spike: should the Reaper protocol just be MCP?

> Issue #8 · 2026-11-08 · Outcome: **(c) own protocol, with MCP bridges** (D20)

## The question

The [Model Context Protocol](https://modelcontextprotocol.io) lets programs ("servers") expose tools to AI apps ("hosts"). If Soul Blocks spoke MCP, every existing MCP server would be a Soul Block for free, and every Soul Block would work in Claude Desktop, IDEs and other MCP hosts. The worry: MCP is built around request/response, and Tethers need events.

Options from the issue:

- **(a)** adopt MCP as-is,
- **(b)** MCP plus small Reaper extensions,
- **(c)** keep our own protocol, and bridge to MCP.

## What MCP looks like today

Read from the current spec, **2026-07-28** ([overview](https://modelcontextprotocol.io/specification/latest), [base protocol](https://modelcontextprotocol.io/specification/2026-07-28/basic.md), [stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio.md), [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools.md), [subscriptions](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/subscriptions.md)).

| Area | MCP 2026-07-28 |
|---|---|
| Wire format | JSON-RPC 2.0. On stdio: one message per line, UTF-8, stdout only for messages, stderr for logs. **Same as ours.** |
| Session | **Stateless.** There is no `initialize` handshake any more. Every request carries its protocol version and the client's capabilities in `params._meta`. A server must not treat the connection as a session. Old servers (2025-11-25 and earlier) still use `initialize`, so clients probe with `server/discover` and fall back. |
| Features | Tools (`tools/list`, `tools/call`), resources, prompts. Optional extensions: tasks, apps, skills. |
| Tool calls | `tools/call {name, arguments}` returns `{resultType, content: [...], structuredContent?, isError?}`. Parameters are described with full JSON Schema (2020-12). |
| Errors | Two layers: protocol errors (JSON-RPC errors) and tool errors (`isError: true` in a normal result, so the LLM can read and retry). MCP has carved up the `-32000..-32099` range for itself. |
| Notifications | A client opens `subscriptions/listen` and picks from a **fixed list**: tools / prompts / resources list changed, and `resources/updated` for given URIs. A server **must not** send notification types the client didn't ask for. |
| Shutdown (stdio) | The client closes stdin, waits, then kills. Servers should exit on end-of-file. |
| Manifest / permissions | None in the protocol. A server describes itself at run time (`tools/list`), and the spec says hosts must treat those descriptions as **untrusted**. |

## What Reaper needs that MCP lacks

| Reaper needs | MCP | Gap |
|---|---|---|
| **Block-defined events** with a payload (`clock.minute`, `calendar.event_added`), which drive Tethers | Only the fixed notification list. The closest workaround is one resource per event type plus `resources/updated` and then `resources/read`: two round trips, no payload in the notification, and it stretches what a "resource" means. | **Big.** Events are half of what a Soul Block is. |
| **A static manifest** the user reviews *before* anything runs: permissions, provenance, descriptions | Nothing; tools are self-reported at run time and untrusted | Needed either way, so `soul.toml` stays regardless of protocol. |
| **Permissions** (filesystem, network, exec) | Out of scope for MCP | Same: ours either way. |
| **Long-lived, stateful blocks** (the clock's ticker, a wrapped program kept open) | Stateless by design: "a STDIO process is not a session" | Not a blocker, but the opposite philosophy. |
| **A small target** for hand-written blocks in any language, and for a small local LLM in Phase 5 (D19) | A minimal modern server handles `_meta` on every request, `server/discover`, JSON Schema, content arrays, `resultType`, and legacy fallback | A Reaper block needs 4 message types. |
| **A stable target** | 2025-11-25 → 2026-07-28 replaced the whole session model, changed the result shape and re-partitioned error codes | Every block, the SDK, and every generated adapter would have to follow that churn. |

## What MCP gets right (and we copied)

- Newline-delimited JSON-RPC over stdio, logs on stderr.
- **Closing stdin is the shutdown signal**, followed by a kill after a grace period. It is the only portable signal (no POSIX signals on Windows, D10).
- Separating "the protocol broke" from "the action failed", so an LLM sees errors it can act on. Ours: JSON-RPC codes vs `1000` *Action failed*.
- Staying out of the `-32768..-32000` range for our own error codes.
- Tool descriptions written for an LLM: our manifest `description` fields.

## The options, scored

| | (a) MCP as-is | (b) MCP + extensions | (c) own protocol + bridges |
|---|---|---|---|
| Existing MCP servers usable | Yes (no events, still need a manifest for permissions) | Yes, same caveats | Yes, through a core-side bridge |
| Soul Blocks usable from Claude Desktop etc. | Yes, directly | Yes, minus events | Yes, through `reaper mcp` (Reaper as one MCP server), which also keeps permissions and logging in the loop |
| Events for Tethers | **No** | A custom notification. MCP hosts ignore it, and MCP's rule against unrequested notifications means a strict client may treat it as an error. | First-class |
| Simple for hand-written / generated blocks | No | No | **Yes** |
| Insulated from MCP spec churn | No | No | **Yes**: churn is absorbed in one bridge, not in every block |
| Work in Phase 1 | More | Most | Least |

**(a) is out:** without events there are no Tethers. **(b)** gets the interop of (a), but adds the one thing MCP hosts don't understand, so Soul Blocks would be second-class MCP servers *and* depend on a fast-moving spec.

## Recommendation: (c)

Keep the small Reaper protocol (#7) for Soul Blocks, deliberately MCP-shaped, and get MCP's ecosystem through two bridges in the core. Neither costs block authors anything:

1. **MCP servers as Soul Blocks (inbound).** A new run kind, e.g. `[run] kind = "mcp"`. The core speaks MCP to that process instead of the Reaper protocol: `tools/list` → actions, `tools/call` → calls, `structuredContent` (or the text content) → result, `isError` → error `1000`. Harvesting an MCP server can then write its `soul.toml` **mechanically** from `tools/list`, with no LLM needed. The permission review still applies, because MCP's self-description is untrusted. Such blocks have no events.
2. **Reaper as an MCP server (outbound).** A `reaper mcp` command that presents every installed block's actions as MCP tools to any MCP host. Calls go through Reaper, so permissions, logging and (later) the approval rules all still apply. That is safer than handing a host the raw blocks.

Our types map onto JSON Schema directly, which is what both bridges and the Phase 4 LLM tool calls need:

| Manifest type | JSON Schema |
|---|---|
| `string` | `{"type": "string"}` |
| `int` | `{"type": "integer"}` |
| `float` | `{"type": "number"}` |
| `bool` | `{"type": "boolean"}` |
| `datetime` | `{"type": "string", "format": "date-time"}` (plus a note that no offset means local time) |
| `object` | `{"type": "object"}` |
| `list[T]` | `{"type": "array", "items": <T>}` |
| `any` | `{}` |
| `null` | `{"type": "null"}` |

Going the other way (MCP → manifest) is lossy for rich schemas. They become `object` or `any`, the core passes values through unchecked, and the server validates them itself.

### When to revisit

- If MCP adds **server-defined events** that clients can subscribe to by name, (b) gets much more attractive.
- If the MCP spec stays stable for a year or more, the churn argument weakens.
- If most blocks people want turn out to be existing MCP servers, prioritise the inbound bridge.

## Proposed follow-up issues

Not scheduled. Both fit after Phase 3, once events and the daemon exist:

- **MCP servers as Soul Blocks** (`kind = "mcp"`, mechanical harvest from `tools/list`) · M–L
- **`reaper mcp`: expose Reaper's blocks to MCP hosts** · M

## Changes to the protocol spec

None needed. #7 was written alongside this spike and already takes the parts of MCP that fit (stdin-close shutdown, stderr logging, error ranges).
