"""Browser-local persistence for the GTN project."""
from pathlib import Path

import streamlit.components.v1 as components


_FRONTEND = Path(__file__).resolve().parent / "browser_storage_frontend"
_browser_storage = components.declare_component(
    "gtn_browser_project_storage",
    path=str(_FRONTEND),
)


def read_browser_project():
    """Return a project previously saved in this browser, or None while loading."""
    return _browser_storage(mode="read", key="gtn_browser_project_reader")


def write_browser_project(project_data):
    """Persist the latest project snapshot in this browser's localStorage."""
    _browser_storage(
        mode="write",
        project_data=project_data,
        key="gtn_browser_project_writer",
    )
