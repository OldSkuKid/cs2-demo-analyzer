"""Local, offline CS2 demo analyzer focused on round timing insights."""

__version__ = "1.2.1"

from .model import DemoData  # noqa: F401
try:
    from .report import analyze  # noqa: F401
except ImportError:  # pragma: no cover
    pass
