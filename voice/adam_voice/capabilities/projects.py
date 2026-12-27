"""Opening a listed project folder in VS Code."""

from __future__ import annotations

from pathlib import Path

from ..tools import Action, Capability, Said
from .matching import matching


def capabilities(context) -> list[Capability]:
    projects = context.projects
    if not projects or not context.code:
        return []

    def open_project(name: str) -> str | Action:
        found = matching(list(projects), name, str)
        if len(found) != 1:
            return Said(f"I only know these projects: {', '.join(projects)}.", ok=False)
        key, folder = found[0], projects[found[0]]
        return Action(
            key, lambda: context.run([context.code, folder]),
            f"The {key} project is open in VS Code.",
            f"I asked VS Code to open the {key} project, but I can't see it yet.",
            verify=lambda: context.show(
                {"process": "Code.exe", "title_has": (Path(folder).name, "Visual Studio Code")}),
            content=folder)

    return [Capability(
        "open_project", "Open a code project folder in VS Code.", open_project,
        {"name": {"type": "string", "description": f"one of: {', '.join(projects)}"}}, ("name",))]
