"""Resolve bundled resources and persistent user data paths."""

import os
import sys
from pathlib import Path


def resource_path(filename: str) -> Path:
    """Return a resource path for source runs and PyInstaller bundles."""
    bundle_dir = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)
    return Path(bundle_dir) / filename


def user_data_path(filename: str) -> Path:
    """Keep packaged user data outside the temporary executable bundle."""
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        base_dir = (
            Path(local_app_data)
            if local_app_data
            else Path.home() / "AppData" / "Local"
        )
        base_dir /= "soulSyntax"
    else:
        base_dir = Path(__file__).resolve().parent.parent
    return base_dir / filename
