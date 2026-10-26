"""Bundle manifest for the integrity check.

This committed placeholder has ``MANIFEST = None``, which means "source run --
skip the bundle check". ``build/nuitka_build.py`` overwrites this file with a
generated manifest just before compiling (so the manifest is baked into the exe)
and restores this placeholder afterwards, so the repository never carries a
machine-specific manifest.

See ``reporting_suite/security/integrity.py`` for the shape of a real MANIFEST.
"""
from __future__ import annotations

MANIFEST = None
