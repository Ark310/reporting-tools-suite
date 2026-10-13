"""JSON serialization for embedding inside a <script> block.

Incident titles and client names end up in the embedded slice data. A value
containing "</script>" would terminate the block early and break the whole
dashboard, so the three characters that can matter to an HTML parser are emitted
as JSON unicode escapes. The result is still valid JSON — JSON.parse decodes them
back — so no special handling is needed on the JavaScript side.
"""
from __future__ import annotations
import json

_ESCAPES = (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"))


def dumps_for_script(obj) -> str:
    out = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    for raw, esc in _ESCAPES:
        out = out.replace(raw, esc)
    return out
