# Soul Block manifest spec v0 (`soul.toml`)

> **Status:** v0, draft. Anything may still change before v1. Written in #6.
> Companion spec: [protocol.md](protocol.md) (how Reaper talks to a running block).

Every Soul Block has a `soul.toml` file at the top of its folder. The manifest tells Reaper:

- **who** the block is (`[block]`),
- **how to run it** (`[run]`),
- **what it may touch** (`[permissions]`),
- **where it came from** (`[provenance]`),
- **what it can do** (`[[actions]]`) and **what it announces** (`[[events]]`).

The manifest is the contract. Reaper trusts the manifest, not the block: permissions are reviewed against it, calls are checked against it, and in Phase 4 the `description` fields become the tool descriptions the local LLM reads. In Phase 5 the LLM *writes* manifests, so this spec is also the target it is graded against. Write descriptions for a reader who has never seen the program.

The key words **must**, **must not**, **should** and **may** mean what they mean in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

---

## A full example

The `calendar` sample block (#14):

```toml
spec = "0"

[block]
name        = "calendar"
version     = "0.1.0"
description = "Stores events and answers questions about them."
authors     = ["Reaper"]

[run]
command = ["node", "main.js"]   # run from the block's folder

[permissions]
filesystem = ["data"]           # read/write its own data folder
network    = false
exec       = false

[[actions]]
name        = "add_event"
description = "Add an event to the calendar. Returns the stored event, including its new id."
returns     = "object"

  [actions.params.title]
  type        = "string"
  description = "Short name of the event, e.g. 'Exam 3'."

  [actions.params.start]
  type        = "datetime"
  description = "When the event starts."

  [actions.params.end]
  type        = "datetime"
  description = "When the event ends. Leave out for a point-in-time event."
  optional    = true

[[actions]]
name        = "list_events"
description = "List events that start between two times, earliest first."
params      = { start = "datetime", end = "datetime" }
returns     = "list[object]"

[[actions]]
name        = "remove_event"
description = "Remove the event with the given id."
params      = { id = "string" }
returns     = "object"

[[events]]
name        = "event_added"
description = "Emitted after an event is created."
payload     = { id = "string", title = "string", start = "datetime" }
```

The indented `[actions.params.title]` tables belong to the `[[actions]]` entry above them. The indentation is only for readability; TOML ignores it. Each action picks one style: the short inline form (`params = { start = "datetime" }`) or one table per param (the long form). TOML doesn't allow both inside the same action. See [Fields](#fields-params-and-payload).

---

## Top level

| Key | Type | Required | Meaning |
|---|---|---|---|
| `spec` | string | yes | Version of this spec the manifest follows. Must be `"0"` for now. |
| `[block]` | table | yes | Identity. |
| `[run]` | table | yes | How to start the block. |
| `[permissions]` | table | no | What the block may access. Omitted means *nothing extra* (all defaults). |
| `[provenance]` | table | no | Where the block came from. |
| `[[actions]]` | array of tables | no | What the block can do. |
| `[[events]]` | array of tables | no | What the block announces. |

A block with no actions and no events is valid but useless. Reaper warns about it.

**Unknown keys are errors.** A typo such as `descripton` must not be silently ignored, so the loader rejects any key this spec doesn't define, and suggests the closest known key. This matters most in Phase 5, where an LLM writes manifests and a silent typo would hide a broken block.

## `[block]`

| Key | Type | Required | Rules |
|---|---|---|---|
| `name` | string | yes | The block's id. See [Names](#names). Max 32 characters. |
| `version` | string | yes | `MAJOR.MINOR.PATCH`, optionally followed by `-prerelease` and/or `+build`, e.g. `0.1.0`, `1.2.0-beta.1`. |
| `description` | string | yes | One or two sentences: what the block is for. Not empty. |
| `authors` | list of strings | no | Who wrote the block. |
| `license` | string | no | The block's license, ideally an SPDX id (`MIT`, `Apache-2.0`). Blocks stay their author's property (D13). |
| `homepage` | string | no | A URL for the block or the program it wraps. |

## `[run]`

| Key | Type | Required | Rules |
|---|---|---|---|
| `command` | list of strings | yes | The program and its arguments. Not empty. Run with the block's folder as the working directory. |
| `install` | list of strings | no | A command run **once** at harvest time, after the user approves (Phase 2, #17). Same rules as `command`. Ignored before Phase 2. |
| `kind` | string | no | `"native"` (default): the block speaks the protocol itself. `"wrapped"`: an adapter that drives a program that doesn't know about Reaper. Informational: Reaper treats both the same, but the review screen and `reaper info` show it. |

`command` is a list, not a string, so there is no shell and no quoting: `["node", "main.js"]`, never `"node main.js"`. Reaper never runs a block through a shell.

### The first element of `command`

The first element says which program to start. It must be one of:

1. **A placeholder.** v0 has one:

   | Placeholder | Becomes |
   |---|---|
   | `{python}` | A Python 3.12+ interpreter that can `import reaper_sdk`. In v0 this is the same Python that runs Reaper. |

   Use `{python}` rather than `python` for Python blocks. `python` means different things on different machines (on Windows it may even open the Microsoft Store), while `{python}` always works anywhere Reaper is installed. In v0, Python blocks may only use the standard library and `reaper_sdk`. Per-block dependencies (`install = ["{python}", "-m", "pip", ...]` into a private environment) come later.

2. **A bare program name** such as `node`. Reaper looks it up on `PATH`. On Windows the usual extensions are tried, so `npm` finds `npm.cmd`.

3. **A relative path inside the block folder** such as `bin/mytool`. Use `/` as the separator on every OS.

A placeholder must be a whole element: `"{python}"` is fine, but `"{python}3"` is an error. The other elements are passed to the program as they are.

## `[permissions]`

Permissions are what the user approves at harvest time (#19). In v0 they are **declared, shown, and recorded, but not enforced**: enforcement needs the sandbox (#21). Reaper's docs and UI must say so honestly.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `filesystem` | list of strings | `[]` | Extra file access. v0 knows one scope: `"data"`, read/write access to the block's own [data folder](#data-and-config). Other scopes (for example a folder in the user's home) are designed in #19. Any other value is an error in v0. |
| `network` | bool | `false` | May the block use the network? |
| `exec` | bool | `false` | May the block start other programs? A wrapped block that runs its program needs `exec = true`. |

Every block may always read its own folder; it can't run otherwise. That needs no permission.

Permissions are always a **request**. Something above the block may cap them: the user's answer at the approval prompt, and later an organization's policy (`docs/organizations.md`). A block never gets more than its manifest asks for.

## `[provenance]`

Who or what produced the block. It travels with the block (D16), so a block shared with a friend still says where it came from. All keys are optional.

| Key | Type | Meaning |
|---|---|---|
| `made_by` | string | `"human"` (default) or `"reaper"` (generated by Reaper's LLM, Phase 5). |
| `source` | string | Where the original program came from, e.g. a git URL. |
| `generator` | string | For `made_by = "reaper"`: Reaper version, model and prompt version, e.g. `"reaper 0.5.0; qwen2.5-coder:7b; harvest-prompt v3"`. |
| `created` | date or datetime | When the block (not the program) was made, e.g. `created = 2026-11-08`. A TOML date, not a string. |

Approval records (who approved which permissions, when) are **not** in the manifest. They belong to the user's machine, not to the block, and live in `~/.reaper/approvals.toml` (#19).

## `[[actions]]`

Each `[[actions]]` entry is one thing the block can do when asked: a request that gets a response.

| Key | Type | Required | Rules |
|---|---|---|---|
| `name` | string | yes | See [Names](#names). Max 64 characters. Unique within the block. Not `initialize`, `shutdown` or `event` (reserved by the protocol). |
| `description` | string | yes | What it does and what it returns. The LLM reads this, so be concrete. Not empty. |
| `params` | table | no | Named parameters. See [Fields](#fields-params-and-payload). Omitted means no parameters. |
| `returns` | type | no | The type of the result. See [Types](#types). Default `"any"`. |
| `timeout` | number | no | Seconds Reaper waits for this action before giving up, if it needs longer than the default (30 s). Must be > 0. |

Parameters are always **named** (an object), never positional. Reaper rejects a call with an unknown or missing parameter before it reaches the block.

## `[[events]]`

Each `[[events]]` entry is something the block announces on its own, with no request. Events drive Tethers in Phase 3. A block may only emit events listed here; Reaper logs and drops any others.

| Key | Type | Required | Rules |
|---|---|---|---|
| `name` | string | yes | See [Names](#names). Max 64 characters. Unique among the block's events. An event may share a name with an action. |
| `description` | string | yes | When it is emitted and what it means. Not empty. |
| `payload` | table | no | The event's data. See [Fields](#fields-params-and-payload). Omitted means no data. |

Outside the block, an event is named `<block>.<event>`, e.g. `clock.minute` or `calendar.event_added`.

## Fields (`params` and `payload`)

`params` and `payload` are tables that map a field name to a field spec. A field spec has a **short form** and a **long form**.

**Short form:** a type string. Add `?` at the end to make the field optional.

```toml
params = { start = "datetime", end = "datetime?" }
```

**Long form:** a table, when you want a description (recommended for anything not obvious).

```toml
[actions.params.end]
type        = "datetime"                       # required
description = "When the event ends."           # optional, but the LLM reads it
optional    = true                             # optional, default false
```

In the long form, write `optional = true` rather than a `?` in `type`.

Short-form values can also be long-form tables inside the inline table, e.g. `params = { id = { type = "string", description = "The event's id." } }`. That is handy for one or two fields, but TOML (before 1.1) requires an inline table to fit on one line, so separate tables read better for anything longer.

Field names follow the [Names](#names) rule. A field is **required** unless marked optional. An optional field may be left out; it may not be sent as `null` unless its type allows `null` (`any` or `null`).

## Types

A small vocabulary on purpose. It covers what CLI programs and scripts deal in, it is easy for a small local model to get right, and it maps directly onto JSON (the protocol) and JSON Schema (MCP, LLM tool calling).

| Type | JSON value | Notes |
|---|---|---|
| `string` | string | |
| `int` | number with no fraction | `3`, not `3.0`. Booleans are not ints. |
| `float` | number | An `int` is accepted where a `float` is expected. |
| `bool` | `true` / `false` | |
| `datetime` | string | ISO 8601 with a time, see below. |
| `object` | object | Any JSON object. v0 doesn't describe its keys; say what's in it in the `description`. |
| `list[T]` | array | Every item has type `T`, e.g. `list[string]`, `list[object]`, `list[list[int]]`. |
| `any` | anything | Use sparingly. |
| `null` | `null` | Mostly for `returns`, for an action that returns nothing useful. |

Type names are lowercase and contain no spaces. `list` on its own is not a type: write `list[any]`.

**`datetime`** is a string in the form `YYYY-MM-DDTHH:MM[:SS[.ffffff]][offset]`, where the optional offset is `Z` or `±HH:MM`.

- `2026-11-08T10:00` (no offset) means **local time on the user's machine**. This is what people type, so blocks must accept it.
- `2026-11-08T18:00Z` and `2026-11-08T10:00-08:00` are exact instants.
- A date with no time (`2026-11-08`) is **not** a datetime. Different languages read it differently (JavaScript treats it as UTC midnight, Python as local midnight), so v0 rejects it rather than guess.

Blocks should return datetimes **with** an offset so that nothing is ambiguous.

## Names

Block, action, event and field names all follow one rule:

- lowercase ASCII letters, digits and `_`,
- starting with a letter,
- regex `^[a-z][a-z0-9_]*$`.

So `list_events`, `event_added`, `clock`, `aim_trainer`. Not `listEvents`, `aim-trainer` or `2fa`.

Why so strict: names show up as CLI arguments (`reaper call aim_trainer start`), as Python attributes in Tethers (`blocks.aim_trainer.start()`), as protocol method names, and as LLM tool names. Each of those has its own rules about hyphens, case and dots, and this rule is safe in all of them. A name with no `.` or `/` also can never collide with a protocol method, because future protocol methods will contain `/` (see [protocol.md](protocol.md)).

---

## Portability rules

A Soul Block is made on one machine but must work in **any** Reaper (D16). These rules make that possible. Reaper's loader checks the ones it can; the others are rules for block authors (and for the Phase 5 generator).

1. **Self-contained.** Everything the block needs is inside its folder, except the runtime named by `run.command` (`{python}`, `node`, ...) and the program a wrapped block drives. A block must not depend on files elsewhere on the author's machine.
2. **No absolute paths** in the manifest. Not `C:\Tools\mycal.exe`, not `/home/me/bin/mycal`. *(Checked.)*
3. **Relative paths stay inside the folder.** No `..` that climbs out of it. Use `/` as the separator. *(Checked.)*
4. **Don't write into the block folder.** Treat it as read-only. Harvesting, updating (#18) and releasing replace or delete it, and anything written there is lost. All state goes in the data folder.
5. **Data and config live in known places**, given to the block at start-up, never hard-coded:

   | What | Where | How the block finds it |
   |---|---|---|
   | Code | the block folder | it is the working directory |
   | Data (state, caches, the calendar's events file) | `~/.reaper/data/<block>/` | `REAPER_DATA_DIR` environment variable |
   | Config | not in v0 | a `[config]` section is planned |

   Reaper creates the data folder before starting the block. The full list of environment variables is in [protocol.md](protocol.md#starting-a-block).
6. **Don't ship machine-specific files.** No `node_modules/`, `.venv/`, build output or data files in a block you share; `run.install` recreates what's needed.
7. **Provenance is included** when the block was generated or comes from someone else's program (`[provenance]`).
8. **Text is UTF-8**, including `soul.toml`. Line endings don't matter.

## Folder layout

```
calendar/            the block folder (in the Crypt: ~/.reaper/crypt/calendar/)
  soul.toml          required, at the top
  main.js            whatever run.command needs
  README.md          recommended: what it does, how to try it by hand
```

In the Crypt, the folder is named after `block.name`.

## Versioning

- `spec` is a string. The manifest format and the protocol are versioned **together** as one "Soul Block spec", so `spec = "0"` here and `"spec": "0"` in the protocol handshake are the same number.
- **v0** is the development version. It may change in breaking ways, and every block in this repo gets updated when it does.
- From **v1** on, a version only gains *optional* keys. Anything that would break an existing block gets a new major number, and Reaper keeps reading the versions it supports.
- A manifest with a `spec` Reaper doesn't support is rejected with an error that says which versions it does support.

## Checking a manifest

Until `reaper info` (#11) and `reaper harvest` (#17) do it for you:

```
uv run python -m reaper.manifest path/to/block-folder
```

prints `ok` or **every** problem it finds, each with where it is (`actions.list_events.params.start`) and, when it can, how to fix it. An entry with an invalid name is located by position instead: `actions[2]` is the second `[[actions]]` table.

## Open questions

Deliberately left out of v0. Each will get an issue when it matters:

- **Block config** (`[config]`: settings the user fills in, like an API key or a folder path).
- **Runtime requirements** (`requires = ["node>=18"]`), so harvest and `reaper doctor` (#24) can say "this block needs Node" before it fails.
- **Richer object types** (describing an object's keys), if the LLM needs them for good tool calls in Phase 4.
- **Filesystem scopes** beyond `"data"`, in the permission model (#19).

---

## Appendix: the `clock` sample block

The other Phase 1 sample block (#13), in Python using the SDK (#12). This is a copy of `blocks/clock/soul.toml`. It uses the long form for `seconds`, so it can carry a description:

```toml
spec = "0"

[block]
name        = "clock"
version     = "0.1.0"
description = "Tells the time, runs simple timers, and announces each new minute."
authors     = ["Reaper"]

[run]
command = ["{python}", "main.py"]

[[actions]]
name        = "now"
description = "Get the current local date and time: 'time' (ISO 8601 with UTC offset), 'timezone' (its name) and 'weekday' (e.g. 'Sunday')."
returns     = "object"

[[actions]]
name        = "timer"
description = "Wait the given number of seconds (0 to 3600), then return 'seconds', 'started' and 'finished'."
returns     = "object"
timeout     = 3610

  [actions.params.seconds]
  type        = "float"
  description = "How long to wait, in seconds. At most 3600 (one hour)."

[[events]]
name        = "minute"
description = "Emitted at the start of every minute while the block is running. 'time' is the minute that just started."
payload     = { time = "datetime" }
```
