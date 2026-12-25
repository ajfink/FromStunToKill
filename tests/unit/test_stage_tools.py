"""Every stage says which tools it uses, so a missing one is found before a run and not hours into it (ADR 0039)."""
from __future__ import annotations

import ast
from functools import cache
from pathlib import Path

import pytest

import fstk.stages  # noqa: F401  (registers them)
from fstk.stages.base import REGISTRY
from fstk.workflow import preflight

SRC = Path(__file__).resolve().parents[2] / "src" / "fstk"
#: tools a helper can use that this stage never reaches (the call is in a branch it does not take)
NOT_REACHED: dict[str, set[str]] = {}


@cache
def _code() -> tuple[dict, dict]:
    """({(module, name): (tools asked for, names used)}, {module: {name: (module, name there)}}) of the whole source."""
    funcs: dict = {}
    imports: dict = {}
    for f in SRC.rglob("*.py"):
        mod = ".".join(("fstk", *f.relative_to(SRC).with_suffix("").parts))
        tree = ast.parse(f.read_text(encoding="utf-8"))
        names = imports[mod] = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                base = n.module or ""
                if n.level:
                    base = ".".join(mod.split(".")[:-n.level] + ([n.module] if n.module else []))
                names.update({a.asname or a.name: (base, a.name) for a in n.names})

        def visit(node, prefix, mod=mod):
            for c in ast.iter_child_nodes(node):
                if isinstance(c, ast.FunctionDef):
                    tools = {n.args[0].value for n in ast.walk(c)
                             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "tool"
                             and n.args and isinstance(n.args[0], ast.Constant)}
                    used = {(None, n.id) for n in ast.walk(c) if isinstance(n, ast.Name)}
                    used |= {(n.value.id, n.attr) for n in ast.walk(c)
                             if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
                    funcs[mod, prefix + c.name] = (tools, used)
                if isinstance(c, (ast.FunctionDef, ast.ClassDef)):
                    visit(c, prefix + c.name + ".")

        visit(tree, "")
    return funcs, imports


def _reached(stage: type) -> set[str]:
    """The tools the stage's own methods and every helper they call by name ask for."""
    funcs, imports = _code()
    todo = [k for kl in stage.__mro__ if kl.__module__.startswith("fstk.stages") and kl.__name__ != "Stage"
            for k in funcs if k[0] == kl.__module__ and k[1].startswith(kl.__name__ + ".")]
    seen: set = set()
    while todo:
        key = todo.pop()
        if key in seen or key not in funcs:
            continue
        seen.add(key)
        mod, name = key
        for owner, attr in funcs[key][1]:
            if owner is None:
                todo += [(mod, attr), imports[mod].get(attr, ("", ""))]
            elif owner == "self":
                todo.append((mod, name.split(".")[0] + "." + attr))
            elif owner in imports[mod]:
                todo.append((".".join(imports[mod][owner]), attr))
    return {t for k in seen for t in funcs[k][0]}


@pytest.mark.parametrize("stage_id", sorted(k for k, s in REGISTRY.items() if s.__module__.startswith("fstk.")))
def test_a_stage_declares_every_tool_it_uses(stage_id):
    stage = REGISTRY[stage_id]
    assert "tools" in vars(stage) or any("tools" in vars(b) for b in stage.__mro__[1:-2]), f"{stage_id} says nothing"
    declared = set(stage.tools)
    assert _reached(stage) - NOT_REACHED.get(stage_id, set()) <= declared, f"{stage_id} also uses these"
    assert declared <= set(preflight.ADAPTERS), "every adapter has its tools and how to ask them"
    assert preflight.stage_tools(stage_id) == frozenset(declared)


def test_the_check_sees_helpers_in_other_files():
    assert "ffmpeg" in _reached(REGISTRY["dvd-free-audio"]) and "vapoursynth" in _reached(REGISTRY["disc-chapters"])
