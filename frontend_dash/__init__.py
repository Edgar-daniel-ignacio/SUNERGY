"""Dash frontend package for SUNERGY.

Keeps ``dash`` and ``plotly`` unimported at package import time so ``frontend_dash.adapter``
can be imported and verified in backend-only environments.
"""

from __future__ import annotations

from typing import Any


def create_app(*args: Any, **kwargs: Any) -> Any:
    """Lazily import and invoke ``frontend_dash.app.create_app``."""
    from frontend_dash.app import create_app as _create_app

    return _create_app(*args, **kwargs)


__all__ = ["create_app"]
