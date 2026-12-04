from __future__ import annotations

from typing import Any

__all__ = ["__version__", "Dispatcher", "register_dev2_tools"]
__version__ = "0.1.0-dev2"


def __getattr__(name: str) -> Any:
    """Lazy re-exports to avoid an import cycle with the package's tools."""
    if name == "Dispatcher":
        from buildcycle.mcp_server.dispatcher import Dispatcher

        return Dispatcher
    if name == "register_dev2_tools":
        from buildcycle.mcp_server.registry import register_dev2_tools

        return register_dev2_tools
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
