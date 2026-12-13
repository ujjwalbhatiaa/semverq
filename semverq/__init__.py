"""semverq — Semantic Versioning parser, comparator, and range checker."""

from .core import Version, VersionError, satisfies, sort_versions

__version__ = "1.0.0"
__all__ = ["Version", "VersionError", "satisfies", "sort_versions",
           "__version__"]
