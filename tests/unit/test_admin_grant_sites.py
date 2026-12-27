"""Every place in the runtime that can make a user an admin, pinned.

Admin is granted only by an explicit, named act: the operator's bootstrap email
(`AINDY_BOOTSTRAP_ADMIN_EMAIL`), the `aindy-runtime auth promote-admin` CLI, or an existing
admin's promote route. Nothing may grant admin by position, such as "the first user in the
table" (CLAUDE.md, *Admin bootstrap — grant-only*).

This derives the census from source with the AST rather than listing files by hand. A new
`<x>.is_admin = True` assignment or `is_admin=True` keyword anywhere under `AINDY/` fails here
until someone adds it to the allowlist on purpose.
"""

from __future__ import annotations

import ast
from pathlib import Path

_AINDY = Path(__file__).resolve().parents[2] / "AINDY"

# (module path relative to AINDY/, enclosing function) -> why it is allowed
_ALLOWED_GRANT_SITES = {
    ("startup.py", "_bootstrap_admin_email"): "operator names the email in AINDY_BOOTSTRAP_ADMIN_EMAIL",
    ("runtime_only.py", "_promote_admin"): "operator runs `aindy-runtime auth promote-admin <email>`",
    ("routes/platform/admin_router.py", "promote_user"): "an existing admin promotes a named user",
}


def _is_true(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _grant_sites() -> set[tuple[str, str]]:
    sites: set[tuple[str, str]] = set()
    for path in sorted(_AINDY.rglob("*.py")):
        rel = path.relative_to(_AINDY).as_posix()
        if rel.startswith("apscheduler/"):  # vendored shim, not runtime code
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent

        def enclosing(node: ast.AST) -> str:
            cur = parents.get(node)
            while cur is not None:
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return cur.name
                cur = parents.get(cur)
            return "<module>"

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and _is_true(node.value):
                for target in node.targets:
                    if isinstance(target, ast.Attribute) and target.attr == "is_admin":
                        sites.add((rel, enclosing(node)))
            elif isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "is_admin" and _is_true(kw.value):
                        sites.add((rel, enclosing(node)))
    return sites


def test_the_census_finds_the_known_grant_sites():
    # Liveness: if the walk found nothing, the equality check below would be meaningless.
    found = _grant_sites()
    assert found, "the AST walk found no admin grant at all; the census is broken"
    for site in _ALLOWED_GRANT_SITES:
        assert site in found, f"allowed grant site {site} no longer found; update the allowlist"


def test_admin_is_granted_only_at_the_allowed_sites():
    unexpected = _grant_sites() - set(_ALLOWED_GRANT_SITES)
    assert not unexpected, (
        f"new code grants is_admin=True at {sorted(unexpected)}. Admin may only be granted by an "
        "explicit, named act (bootstrap email, promote-admin CLI, admin promote route), never by "
        "position such as the first user. If this site is a deliberate new grant path, add it "
        "to _ALLOWED_GRANT_SITES with the reason."
    )
