"""Names the test suite patches on backend.controller itself.

Several suites do `patch('backend.controller.now', ...)` (pinned timers),
`patch('backend.controller.evaluate', ...)` (analysis time),
`patch('backend.controller.resolve_sources', ...)` and
`patch('backend.controller.detached_science_profile', ...)`. That only works
while the calling code resolves the name through the controller module.

Code that moved out of controller.py therefore calls these helpers, which look
the binding up on backend.controller at call time. A module-level `from
.common import now` in a mixin would freeze the original function and silently
defeat the patch.
"""
import sys

from .capture_diagnostics import calculate_diagnostics as _calculate_diagnostics
from .capture_diagnostics import resolve_sources as _resolve_sources
from .common import now as _now
from .quality import evaluate as _evaluate


def _binding(name, default):
    module = sys.modules.get('backend.controller')
    if module is not None:
        value = getattr(module, name, None)
        if value is not None:
            return value
    return default


def now():
    return _binding('now', _now)()


def evaluate(*args, **kwargs):
    return _binding('evaluate', _evaluate)(*args, **kwargs)


def resolve_sources(*args, **kwargs):
    return _binding('resolve_sources', _resolve_sources)(*args, **kwargs)


def calculate_diagnostics(*args, **kwargs):
    return _binding('calculate_diagnostics', _calculate_diagnostics)(*args, **kwargs)


def detached_science_profile(*args, **kwargs):
    # backend.controller defines this one itself, so there is no local default
    # to fall back to; importing controller here would be circular.
    module = sys.modules['backend.controller']
    return module.detached_science_profile(*args, **kwargs)
