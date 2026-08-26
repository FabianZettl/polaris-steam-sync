"""Minimal Polaris REST client for managing /api/apps entries.

Uses Bearer token auth, which Polaris exempts from CSRF checks - no
session/cookie/login dance needed, just the API key from polaris_state.json.
"""

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests

DEFAULT_STATE_FILE = os.path.expanduser("~/.config/polaris/polaris_state.json")


class PolarisError(Exception):
    pass


@dataclass
class PolarisConfig:
    host: str = "localhost"
    port: int = 47990
    api_key: Optional[str] = None

    @property
    def base_url(self) -> str:
        return f"https://{self.host}:{self.port}"


def load_api_key(state_file: str = DEFAULT_STATE_FILE) -> Optional[str]:
    if not os.path.exists(state_file):
        return None
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("api_key") or None
    except Exception:
        return None


class PolarisClient:
    def __init__(self, config: PolarisConfig):
        self.config = config
        self.session = requests.Session()
        self.session.verify = False  # Polaris uses a self-signed cert, same as Sunshine
        if config.api_key:
            self.session.headers["Authorization"] = f"Bearer {config.api_key}"

    def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        url = f"{self.config.base_url}{path}"
        try:
            resp = self.session.request(method, url, timeout=15, **kwargs)
        except requests.exceptions.RequestException as e:
            raise PolarisError(f"Verbindung zu Polaris fehlgeschlagen: {e}") from e

        if resp.status_code == 401:
            raise PolarisError("Nicht autorisiert - API-Key falsch oder fehlt.")
        if not resp.ok:
            raise PolarisError(f"Polaris antwortete mit {resp.status_code}: {resp.text[:300]}")

        try:
            return resp.json()
        except ValueError:
            return {}

    def get_apps(self) -> List[Dict[str, Any]]:
        data = self._request("GET", "/api/apps")
        return data.get("apps", []) if isinstance(data, dict) else []

    def find_app_uuid_by_steam_appid(self, appid: str, existing: Optional[List[Dict]] = None) -> Optional[str]:
        """migrate_apps() (server-side) matches and replaces entries purely by
        "uuid" - it explicitly strips any "index" field from the payload -
        so that's the only way to update in place instead of duplicating."""
        apps = existing if existing is not None else self.get_apps()
        for app in apps:
            if app.get("source") == "steam" and str(app.get("steam-appid")) == str(appid):
                return app.get("uuid")
        return None

    def add_or_update_steam_app(
        self,
        name: str,
        appid: str,
        uuid: Optional[str] = None,
        launch_mode: str = "big-picture",
    ) -> None:
        payload = {
            "name": name,
            "source": "steam",
            "steam-appid": appid,
            "steam-launch-mode": launch_mode,
            "auto-detach": True,
            "wait-all": True,
            "exit-timeout": 5,
            "exclude-global-prep-cmd": False,
        }
        if uuid:
            payload["uuid"] = uuid
        self._request("POST", "/api/apps", json=payload)

    def test_connection(self) -> bool:
        try:
            self.get_apps()
            return True
        except PolarisError:
            return False
