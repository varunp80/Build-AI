"""BuildCycle - Equipment Reuse Decision System."""
from __future__ import annotations

from typing import Any

# Dev 3 exports (relative imports work whether imported as buildcycle or src.buildcycle)
from .api import app
from .deterministic import *
from .kernel import *
from .models import *
from .orchestrator import Orchestrator, create_invoker

# Dev 2 exports (lazy to avoid import cycles)
__all__ = [
    "Orchestrator",
    "create_invoker",
    "app",
    "__version__",
    "Dispatcher",
    "register_dev2_tools",
]

__version__ = "0.1.0"


def __getattr__(name: str) -> Any:
    """Lazy re-exports to avoid import cycles with the package's tools."""
    if name == "Dispatcher":
        from .mcp_server.dispatcher import Dispatcher
        return Dispatcher
    if name == "register_dev2_tools":
        from .mcp_server.registry import register_dev2_tools
        return register_dev2_tools
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")