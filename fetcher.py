"""HTB Academy API client."""

from __future__ import annotations

from typing import Optional
from urllib.parse import unquote

import requests

CDN_BASE = "https://cdn.services-k8s.prod.aws.htb.systems"
ACADEMY_BASE = "https://academy.hackthebox.com"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:109.0) Gecko/20100101 Firefox/115.0"
)


class AuthenticationError(Exception):
    pass


class HTBClient:
    def __init__(self, cookies_str: str) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        self._set_cookies(cookies_str)

    def _set_cookies(self, cookies_str: str) -> None:
        for part in cookies_str.split(";"):
            part = part.strip()
            if "=" in part:
                name, _, value = part.partition("=")
                # URL-decode in case the user copied from a request URL
                value = unquote(value.strip())
                self.session.cookies.set(
                    name.strip(),
                    value,
                    domain="academy.hackthebox.com",
                )

    def authenticate(self) -> bool:
        try:
            resp = self.session.get(
                f"{ACADEMY_BASE}/app/dashboard",
                allow_redirects=False,
                timeout=15,
            )
            return resp.status_code == 200
        except Exception:
            return False

    @staticmethod
    def extract_module_id(url: str) -> str:
        parts = url.rstrip("/").split("/")
        for i, part in enumerate(parts):
            if part == "module" and i + 1 < len(parts):
                return parts[i + 1]
        raise ValueError(f"Could not extract module ID from URL: {url}")

    @staticmethod
    def normalize_url(url: str) -> str:
        if "/app/module/" in url:
            return url
        return url.replace("/module/", "/app/module/", 1)

    def get_module_metadata(self, module_id: str, referer: str) -> dict:
        resp = self.session.get(
            f"{ACADEMY_BASE}/api/v2/modules/{module_id}",
            headers={"Referer": referer},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json().get("data", {})

    def get_module_sections(self, module_id: str, referer: str) -> list:
        resp = self.session.get(
            f"{ACADEMY_BASE}/api/v3/modules/{module_id}/sections",
            headers={"Referer": referer},
            timeout=15,
        )
        resp.raise_for_status()
        groups = resp.json().get("data", [])
        sections: list[dict] = []
        for group in groups:
            sections.extend(group.get("sections", []))
        sections.sort(key=lambda s: s.get("page", 0))
        return sections

    def get_section_content(
        self, module_id: str, section_id: int, referer: str
    ) -> str:
        resp = self.session.get(
            f"{ACADEMY_BASE}/api/v2/modules/{module_id}/sections/{section_id}",
            headers={"Referer": referer},
            timeout=30,
        )
        resp.raise_for_status()
        content = resp.json().get("data", {}).get("content", "")
        return content.replace("\r\n", "\n")

    def fetch_image(self, url: str) -> Optional[bytes]:
        for attempt in self._image_candidates(url):
            try:
                resp = self.session.get(attempt, timeout=20)
                if resp.status_code == 200:
                    return resp.content
            except Exception:
                continue
        return None

    def _image_candidates(self, url: str):
        yield url
        if url.startswith(ACADEMY_BASE):
            path = url[len(ACADEMY_BASE):]
            yield f"{CDN_BASE}{path}"
