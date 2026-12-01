"""Obsidian vault structure builder."""

from __future__ import annotations

import json
import os
from typing import Any


_OBSIDIAN_APP = {
    "legacyEditor": False,
    "livePreview": True,
    "defaultViewMode": "source",
    "alwaysUpdateLinks": True,
    "newFileLocation": "current",
    "attachmentFolderPath": "images",
}

_OBSIDIAN_APPEARANCE = {
    "theme": "obsidian",
    "accentColor": "#9FEF00",
}


def sanitize_folder(name: str) -> str:
    result = "".join("-" if ch in r'/\?%*:|"<>.' else ch for ch in name)
    return result.strip(" -")[:80]


def sanitize_filename(name: str) -> str:
    result = "".join("-" if ch in r'/\?%*:|"<>' else ch for ch in name)
    return result.strip()[:100]


class VaultBuilder:
    def __init__(self, vault_path: str) -> None:
        self.vault_path = vault_path
        self._modules: list[dict[str, Any]] = []
        os.makedirs(vault_path, exist_ok=True)
        self._init_obsidian()

    def _init_obsidian(self) -> None:
        obs_dir = os.path.join(self.vault_path, ".obsidian")
        os.makedirs(obs_dir, exist_ok=True)
        _write_json(os.path.join(obs_dir, "app.json"), _OBSIDIAN_APP)
        _write_json(os.path.join(obs_dir, "appearance.json"), _OBSIDIAN_APPEARANCE)

    def module_dir(self, module_title: str) -> str:
        return os.path.join(self.vault_path, sanitize_folder(module_title))

    def images_dir(self, module_title: str) -> str:
        return os.path.join(self.module_dir(module_title), "images")

    def save_section(
        self,
        module_title: str,
        section_idx: int,
        section_title: str,
        content: str,
    ) -> str:
        mod_dir = self.module_dir(module_title)
        os.makedirs(mod_dir, exist_ok=True)
        safe_title = sanitize_filename(section_title)
        filename = f"{section_idx:02d} - {safe_title}.md"
        filepath = os.path.join(mod_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return filepath

    def save_module_index(
        self,
        module_title: str,
        metadata: dict,
        sections: list[dict],
    ) -> None:
        mod_dir = self.module_dir(module_title)
        os.makedirs(mod_dir, exist_ok=True)

        lines = [f"# {module_title}", ""]

        if metadata.get("description"):
            lines += [metadata["description"], ""]
        if metadata.get("difficulty"):
            lines += [f"**Difficulty:** {metadata['difficulty']}", ""]
        if metadata.get("category"):
            lines += [f"**Category:** {metadata['category']}", ""]

        lines += ["---", "", "## Sections", ""]
        for i, sec in enumerate(sections, 1):
            title = sec.get("title", f"Section {i}")
            safe = sanitize_filename(title)
            lines.append(f"- [[{i:02d} - {safe}|{title}]]")

        lines += [""]
        index_path = os.path.join(mod_dir, "index.md")
        with open(index_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        self._modules.append(
            {
                "title": module_title,
                "folder": sanitize_folder(module_title),
                "section_count": len(sections),
            }
        )

    def save_home_index(self) -> None:
        lines = [
            "# HTB Academy Vault",
            "",
            "> Created with [HTB Academy Vault Builder](https://github.com/louay009/htb-academy-to-md)",
            "",
            "## Modules",
            "",
        ]
        for mod in self._modules:
            folder = mod["folder"]
            title = mod["title"]
            count = mod["section_count"]
            lines.append(f"- [[{folder}/index|{title}]] — {count} sections")

        lines += [""]
        home_path = os.path.join(self.vault_path, "Home.md")
        with open(home_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


def _write_json(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
