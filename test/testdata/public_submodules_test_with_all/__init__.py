"""Test package with __all__ that excludes submodules.

This tests the fix for the issue where --include-submodules=all
would not work when the parent module has __all__ defined.
"""

__all__ = ["some_function"]


def some_function():
    """A function in the main module."""
    pass
