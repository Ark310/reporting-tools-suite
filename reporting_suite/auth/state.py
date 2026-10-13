from __future__ import annotations
import json

def _script(state: dict) -> str:
    origins = json.dumps(state.get("origins", []))
    return ("(() => { const o = " + origins + ".find(x => x.origin === location.origin);"
            " if (o) for (const kv of (o.localStorage || [])) localStorage.setItem(kv.name, kv.value); })();")

def apply_sync(context, state: dict) -> None:
    context.add_cookies(state.get("cookies", []))
    context.add_init_script(script=_script(state))

async def apply_async(context, state: dict) -> None:
    await context.add_cookies(state.get("cookies", []))
    await context.add_init_script(script=_script(state))
