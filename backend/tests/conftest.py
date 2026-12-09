"""Pytest configuration for backend tests."""

from __future__ import annotations

import os

# Disable KB auto-indexing during tests to avoid touching real provider/state.
os.environ.setdefault("KB_AUTOINDEX", "false")
# Keep tests isolated from a developer .env key.
os.environ.setdefault("GEMINI_API_KEY", "")
