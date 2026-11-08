// calendar: stores events and answers questions about them.
//
// A Soul Block in plain JavaScript that speaks the Reaper protocol directly, with
// no SDK and no dependencies (docs/spec/protocol.md). Events are kept in
// events.json in the block's data folder (REAPER_DATA_DIR).
"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const readline = require("node:readline");

const SPEC = "0";
const ACTIONS = ["add_event", "list_events", "remove_event"];
const EVENTS = ["event_added"];

// Error codes (docs/spec/protocol.md#codes).
const PARSE_ERROR = -32700;
const INVALID_REQUEST = -32600;
const METHOD_NOT_FOUND = -32601;
const INVALID_PARAMS = -32602;
const INTERNAL_ERROR = -32603;
const ACTION_FAILED = 1000;
const NOT_INITIALIZED = 1001;
const UNSUPPORTED_SPEC = 1002;

// --- Talking to Reaper -----------------------------------------------------------

function send(message) {
  process.stdout.write(JSON.stringify(message) + "\n");
}

function reply(id, result) {
  send({ jsonrpc: "2.0", id, result });
}

function replyError(id, code, message, data) {
  const error = { code, message };
  if (data !== undefined) error.data = data;
  send({ jsonrpc: "2.0", id, error });
}

function emit(name, payload) {
  send({ jsonrpc: "2.0", method: "event", params: { name, payload } });
}

// Logs go to stderr, one line each, starting with a level Reaper understands.
function log(level, text) {
  process.stderr.write(`${level} ${text}\n`);
}

// An error the caller should see: becomes a JSON-RPC error response.
class CallError extends Error {
  constructor(code, message, data) {
    super(message);
    this.code = code;
    this.data = data;
  }
}

// --- Datetimes (docs/spec/soul-manifest.md#types) --------------------------------

const DATETIME =
  /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?(Z|[+-]\d{2}:\d{2})?$/;

// Parse a spec datetime into a Date. No offset means local time.
// Done by hand because JavaScript's Date.parse reads some forms differently.
function parseDateTime(text, field) {
  const m = typeof text === "string" ? DATETIME.exec(text) : null;
  if (!m) {
    throw new CallError(
      INVALID_PARAMS,
      `${field} must be a datetime like 2026-11-08T14:30, got ${JSON.stringify(text)}.`,
    );
  }
  const [, y, mo, d, h, mi, s = "0", frac = "0", offset] = m;
  const ms = Math.floor(Number(`0.${frac}`) * 1000);
  const parts = [Number(y), Number(mo) - 1, Number(d), Number(h), Number(mi), Number(s), ms];
  let date;
  if (offset === undefined) {
    date = new Date(...parts); // local time
  } else {
    const minutes =
      offset === "Z" ? 0 : (offset[0] === "-" ? -1 : 1) * (Number(offset.slice(1, 3)) * 60 + Number(offset.slice(4)));
    date = new Date(Date.UTC(...parts) - minutes * 60000);
  }
  // Reject impossible dates (month 13, 31 February) that Date would roll over.
  const check = offset === undefined ? date : new Date(Date.UTC(...parts));
  const [cy, cmo, cd, ch, cmi] =
    offset === undefined
      ? [check.getFullYear(), check.getMonth(), check.getDate(), check.getHours(), check.getMinutes()]
      : [check.getUTCFullYear(), check.getUTCMonth(), check.getUTCDate(), check.getUTCHours(), check.getUTCMinutes()];
  if (cy !== parts[0] || cmo !== parts[1] || cd !== parts[2] || ch !== parts[3] || cmi !== parts[4]) {
    throw new CallError(INVALID_PARAMS, `${field} is not a real date and time: ${text}.`);
  }
  return date;
}

// Format a Date as local time with its offset: 2026-11-08T10:00:00-08:00.
function formatLocal(date) {
  const pad = (n) => String(n).padStart(2, "0");
  const offset = -date.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const abs = Math.abs(offset);
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}` +
    `${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`
  );
}

// --- Storage -----------------------------------------------------------------------

const dataDir = process.env.REAPER_DATA_DIR || path.join(process.cwd(), "data");
const eventsFile = path.join(dataDir, "events.json");

function load() {
  try {
    const data = JSON.parse(fs.readFileSync(eventsFile, "utf8"));
    return Array.isArray(data.events) ? data.events : [];
  } catch (err) {
    if (err.code === "ENOENT") return [];
    throw new CallError(INTERNAL_ERROR, `could not read ${eventsFile}: ${err.message}`);
  }
}

// Write to a temporary file first, then rename, so a crash never leaves half a file.
function save(events) {
  fs.mkdirSync(dataDir, { recursive: true });
  const tmp = `${eventsFile}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify({ version: 1, events }, null, 2) + "\n", "utf8");
  fs.renameSync(tmp, eventsFile);
}

let events = [];

// --- Actions -----------------------------------------------------------------------

function checkParams(params, required, optional = []) {
  const known = [...required, ...optional];
  for (const key of Object.keys(params)) {
    if (!known.includes(key)) {
      throw new CallError(INVALID_PARAMS, `unknown param '${key}' (params: ${known.join(", ")}).`);
    }
  }
  for (const key of required) {
    if (!(key in params)) throw new CallError(INVALID_PARAMS, `missing param '${key}'.`);
  }
}

function newId() {
  let id;
  do {
    id = crypto.randomBytes(4).toString("hex");
  } while (events.some((e) => e.id === id));
  return id;
}

const handlers = {
  add_event(params) {
    checkParams(params, ["title", "start"], ["end"]);
    const title = typeof params.title === "string" ? params.title.trim() : "";
    if (!title) throw new CallError(INVALID_PARAMS, "title must be a non-empty string.");
    const start = parseDateTime(params.start, "start");
    const end = params.end === undefined || params.end === null ? null : parseDateTime(params.end, "end");
    if (end !== null && end < start) {
      throw new CallError(ACTION_FAILED, "end must not be before start.");
    }
    const event = { id: newId(), title, start: formatLocal(start), end: end && formatLocal(end) };
    const updated = [...events, event];
    save(updated);
    events = updated;
    log("INFO", `added ${event.id} '${title}' at ${event.start}`);
    emit("event_added", { id: event.id, title: event.title, start: event.start });
    return event;
  },

  list_events(params) {
    checkParams(params, ["start", "end"]);
    const from = parseDateTime(params.start, "start");
    const to = parseDateTime(params.end, "end");
    if (to < from) throw new CallError(ACTION_FAILED, "end must not be before start.");
    return events
      .map((e) => ({ event: e, at: new Date(e.start) }))
      .filter(({ at }) => at >= from && at < to)
      .sort((a, b) => a.at - b.at)
      .map(({ event }) => event);
  },

  remove_event(params) {
    checkParams(params, ["id"]);
    const event = events.find((e) => e.id === params.id);
    if (!event) {
      throw new CallError(ACTION_FAILED, `No event with id '${params.id}'.`, { id: params.id });
    }
    const updated = events.filter((e) => e.id !== params.id);
    save(updated);
    events = updated;
    log("INFO", `removed ${event.id} '${event.title}'`);
    return event;
  },
};

// --- The protocol loop -------------------------------------------------------------

let state = "new"; // "new" -> "ready" -> "closed"

function handle(line) {
  let message;
  try {
    message = JSON.parse(line);
  } catch {
    replyError(null, PARSE_ERROR, "not valid JSON");
    return;
  }
  if (typeof message !== "object" || message === null || typeof message.method !== "string") {
    replyError(message && message.id !== undefined ? message.id : null, INVALID_REQUEST, "not a JSON-RPC request");
    return;
  }
  if (!("id" in message)) return; // a notification: ignore ones we don't know

  const { id, method } = message;
  const params = message.params === undefined ? {} : message.params;

  if (method === "initialize") {
    if (!params || params.spec !== SPEC) {
      replyError(id, UNSUPPORTED_SPEC, `this block speaks spec '${SPEC}'`, { supported: [SPEC] });
      return;
    }
    events = load();
    log("INFO", `loaded ${events.length} event(s) from ${eventsFile}`);
    reply(id, { spec: SPEC, actions: ACTIONS, events: EVENTS });
    state = "ready";
    return;
  }
  if (state !== "ready") {
    replyError(id, NOT_INITIALIZED, "the first request must be 'initialize'");
    return;
  }
  if (method === "shutdown") {
    reply(id, null);
    state = "closed";
    rl.close();
    return;
  }
  const handler = Object.hasOwn(handlers, method) ? handlers[method] : undefined;
  if (!handler) {
    replyError(id, METHOD_NOT_FOUND, `no action '${method}'`);
    return;
  }
  if (typeof params !== "object" || params === null || Array.isArray(params)) {
    replyError(id, INVALID_PARAMS, "params must be an object of named values");
    return;
  }
  try {
    reply(id, handler(params));
  } catch (err) {
    if (err instanceof CallError) {
      replyError(id, err.code, err.message, err.data);
    } else {
      log("ERROR", `${method} failed: ${err.stack || err}`);
      replyError(id, INTERNAL_ERROR, `internal error in '${method}': ${err.message}`);
    }
  }
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  if (state === "closed" || !line.trim()) return;
  handle(line);
});
// stdin closed (or shutdown): stop reading. Node exits once stdout is flushed.
rl.on("close", () => {
  state = "closed";
  process.stdin.destroy();
});
