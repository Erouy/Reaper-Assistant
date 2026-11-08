"""A test block written with the SDK (tests/test_sdk.py)."""

import datetime as dt

from reaper_sdk import ActionError, action, data_dir, emit, log, run


@action
def add(a: int, b: int = 0) -> int:
    return a + b


@action
def today() -> dict:
    return {"date": dt.date(2026, 11, 8), "tags": ("a", "b")}


@action
def boom() -> None:
    raise ValueError("something broke")


@action(name="find")
def find_item(id: str) -> dict:
    raise ActionError(f"No item with id '{id}'.", data={"id": id})


@action
def chatty() -> str:
    print("a stray print that must not reach stdout")
    return "ok"


@action
def ping(n: int) -> str:
    emit("ping", {"n": n})
    return "pinged"


@action
def unserializable() -> object:
    return object()


@action
def where() -> str:
    return str(data_dir())


emit("ping", {"n": 0})  # before the handshake: held until it's done
log.warning("demo block starting")
run()
