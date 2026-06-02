#!/usr/bin/env python3
"""Hermes Agent Release Script

Generates changelogs and creates GitHub releases with CalVer tags.

Usage:
    # Preview changelog (dry run)
    python scripts/release.py

    # Preview with semver bump
    python scripts/release.py --bump minor

    # Create the release
    python scripts/release.py --bump minor --publish

    # First release (no previous tag)
    python scripts/release.py --bump minor --publish --first-release

    # Override CalVer date (e.g. for a belated release)
    python scripts/release.py --bump minor --publish --date 2026.3.15
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = REPO_ROOT / "hermes_cli" / "__init__.py"
PYPROJECT_FILE = REPO_ROOT / "pyproject.toml"

# ACP Registry manifest must stay version-locked with pyproject.toml.
# tests/acp/test_registry_manifest.py enforces this lockstep so the release
# bump touches both files atomically.
ACP_REGISTRY_MANIFEST = REPO_ROOT / "acp_registry" / "agent.json"

# ──────────────────────────────────────────────────────────────────────
# Git email → GitHub username mapping
# ──────────────────────────────────────────────────────────────────────

# Auto-extracted from noreply emails + manual overrides
AUTHOR_MAP = {
    "ben.bartholomew@vectorize.io": "benfrank241",
    "74339271+SaguaroDev@users.noreply.github.com": "SaguaroDev",
    "subw3@mail2.sysu.edu.cn": "Subway2023",
    "trevin@trevinchow.com": "tmchow",
    "zhipengli@thebrainly.ai": "a1245582339",
    "mathijs.vd.hurk@gmail.com": "mathijsvandenhurk",
    "david.gutowsky@gmail.com": "davidgut1982",
    "drpelagik@gmail.com": "SeaXen",
    "lengr@users.noreply.github.com": "LengR",
    "17255546+CharZhou@users.noreply.github.com": "CharZhou",
