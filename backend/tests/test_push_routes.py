"""Every route the server puts in a push notification must be a screen the
app's router has, under the recipient role's own prefix.

A tap on a push calls router.go(route). A path the router doesn't know, or one
under another role's prefix, left the user on their home screen: parents got
"/parent/tests" (no such screen) and "/student/broadcasts" (a student page).

This catches a path with no screen. It can't tell which role a route is sent
to, so a role mix-up like the second one still needs a reviewer's eye.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ROUTER = ROOT / "frontend" / "lib" / "core" / "router" / "app_router.dart"
APP = ROOT / "backend" / "app"

ROLE_PREFIX = {"student": "/student", "parent": "/parent",
               "teacher": "/teacher", "admin": "/admin"}


def _app_paths() -> set[str]:
    """Full paths of the role sections in app_router.dart (one nesting level
    under each role's top-level route, plus nested children)."""
    src = ROUTER.read_text()
    paths: set[str] = set()
    for role, prefix in ROLE_PREFIX.items():
        start = src.find(f"path: RouteNames.{role}Dashboard")
        assert start != -1, role
        nxt = min([i for i in (src.find("path: RouteNames.", start + 1),) if i != -1] or [len(src)])
        block = src[start:nxt]
        paths.add(prefix)
        # Track nesting by indentation of `path:` lines.
        stack: list[tuple[int, str]] = []
        for m in re.finditer(r"^( *)path: '([^']+)'", block, re.M):
            indent, seg = len(m.group(1)), m.group(2)
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1] if stack else prefix
            full = f"{parent}/{seg}"
            paths.add(full)
            stack.append((indent, full))
    return paths


def _push_routes() -> set[str]:
    found = set()
    for f in APP.rglob("*.py"):
        for m in re.finditer(r'''(?:["']route["']\s*:\s*|route\s*[:=]\s*(?:str\s*=\s*)?|_push\([^,]+,\s*)["'](/[^"']+)["']''',
                             f.read_text()):
            found.add(m.group(1))
    return found


@pytest.mark.skipif(not ROUTER.exists(), reason="frontend not checked out")
def test_every_push_route_is_a_screen():
    app_paths = _app_paths()
    routes = _push_routes()
    assert routes, "no push routes found — the pattern is stale"
    missing = sorted(r for r in routes
                     if r.split("?")[0] not in app_paths
                     and not re.search(r"/:\w+", r))
    assert not missing, f"push routes with no screen: {missing}"


@pytest.mark.skipif(not ROUTER.exists(), reason="frontend not checked out")
def test_known_routes_parse():
    paths = _app_paths()
    for p in ("/parent/homework", "/parent/grades", "/student/broadcasts",
              "/teacher/broadcasts", "/student/tests", "/teacher/presentations"):
        assert p in paths, p
    assert "/parent/tests" not in paths
