"""Local, offline CS2 demo analyzer focused on round timing insights."""

__version__ = "1.9.1"
# Version of what gets stored per match (history tables, report cache). Bump it only when analysis output changes:
# a new app version with the same ANALYSIS_VERSION starts instantly, with nothing re-analyzed.
ANALYSIS_VERSION = "1.9.1"

from .model import DemoData  # noqa: F401
try:
    from .report import analyze  # noqa: F401
except ImportError:  # pragma: no cover
    pass
