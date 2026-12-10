"""Dash application factory for SUNERGY F3-002."""

from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import Dash

from frontend_dash.callbacks import register_callbacks
from frontend_dash.layout import build_layout


def create_app() -> Dash:
    """Create and configure the SUNERGY Dash application without running a server."""
    app = Dash(
        __name__,
        external_stylesheets=[dbc.themes.DARKLY],
        title="SUNERGY",
    )
    app.layout = build_layout()
    register_callbacks(app)
    return app


if __name__ == "__main__":
    create_app().run(debug=False)
