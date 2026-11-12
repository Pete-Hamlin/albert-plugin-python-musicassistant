"""Interact with a music-assistant instance to control media/players.

Synopsis: <trigger> <entity filter>
"""

from pathlib import Path
from time import sleep
from typing import override

import requests
from albert import *

md_iid = "5.0"
md_version = "0.1.0"
md_name = "Music Assistant"
md_description = "Interact with a music-assistant instance to control media/players."
md_license = "MIT"
md_authors = ["@Pete-Hamlin"]
md_maintainers = ["@Pete-Hamlin"]
md_lib_dependencies = ["requests"]


class Plugin(PluginInstance, RankedQueryHandler):
    _internal_url = ""
    _public_url = ""
    _api_key = ""
    _search_limit = 25

    def __init__(self):
        RankedQueryHandler.__init__(self)
        PluginInstance.__init__(self)

        self._headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Authorization": "",
        }

        self._internal_url = (
            self.readConfig("internal_url", str) or "http://musicassistant.local:8123"
        )
        self._public_url = self.readConfig("public_url", str) or ""
        self._api_key = self.readConfig("api_key", str) or ""
        self._search_limit = self.readConfig("search_limit", int) or 25
        self._selected_player = self.readConfig("selected_player", str) or ""

        self._headers["Authorization"] = f"Bearer {self._api_key}"
        self.active_url = self._internal_url or self._public_url

    @staticmethod
    def makeIcon():
        return Icon.image(Path(__file__).parent / "musicassistant.png")

    def defaultTrigger(self):
        return "ma "

    # Properties
    @property
    def internal_url(self):
        return self._internal_url

    @internal_url.setter
    def internal_url(self, value: str):
        self._internal_url = value.strip().rstrip("/")
        self.writeConfig("internal_url", self._internal_url)
        self.active_url = self._internal_url or self._public_url

    @property
    def public_url(self):
        return self._public_url

    @public_url.setter
    def public_url(self, value: str):
        self._public_url = value.strip().rstrip("/")
        self.writeConfig("public_url", self._public_url)
        if not self.active_url:
            self.active_url = self._public_url

    @property
    def api_key(self):
        return self._api_key

    @api_key.setter
    def api_key(self, value: str):
        self._api_key = value
        self.writeConfig("api_key", value)
        self._headers["Authorization"] = f"Bearer {value}"

    @property
    def search_limit(self):
        return self._search_limit

    @search_limit.setter
    def search_limit(self, value: str):
        self._search_limit = value
        self.writeConfig("search_limit", value)

    @property
    def selected_player(self):
        return self._selected_player

    @selected_player.setter
    def selected_player(self, value: str):
        self._selected_player = value
        self.writeConfig("selected_player", value)

    @override
    def configWidget(self):
        return [
            {"type": "label", "text": "Connect to your Home Assistant instance."},
            {
                "type": "lineedit",
                "label": "Internal URL",
                "property": "internal_url",
                "widget_properties": {
                    "placeholderText": "e.g., http://musicassistant.local:8123"
                },
            },
            {
                "type": "lineedit",
                "label": "Public URL",
                "property": "public_url",
                "widget_properties": {
                    "placeholderText": "e.g., https://your-domain.duckdns.org"
                },
            },
            {
                "type": "lineedit",
                "label": "Long-Lived Access Token",
                "property": "api_key",
                "widget_properties": {"echoMode": "Password"},
            },
            {
                "type": "spinbox",
                "property": "search_limit",
                "label": "Search Results Limit",
            },
            {
                "type": "lineedit",
                "label": "Selected Player",
                "property": "selected_player",
            },
        ]

    def _request(self, command: str):
        endpoint = self.active_url.strip().rstrip("/") + "/api"
        response = requests.post(
            endpoint,
            json={"command": command},
            headers=self._headers,
            timeout=10,
        )
        if response.ok:
            data = response.json()
            return data
        else:
            warning(f"Got response {response.status_code} querying {endpoint}")
            return []

    def _fetch_available_players(self, api_key: str) -> list[dict]:
        """Query a Music Assistant API and return the list of available players."""
        pass

    def _search(self, query: str):
        pass

    def defaultItems(self) -> list[StandardItem]:
        return []

    def playerItems(self, query) -> list[StandardItem]:
        players = [
            StandardItem(
                id=str(player["player_id"]),
                text=player["name"],
                icon_factory=Plugin.makeIcon,
                actions=[],
            )
            for player in self._request(command="players/all")
            if query in player["name"]
        ]
        return players

    def searchItems(self) -> list[StandardItem]:
        return []

    def items(self, ctx):
        if query := ctx.query.strip():
            if query.startswith("players"):
                yield self.playerItems(query[7:])
                return
            elif len(query) >= 3:
                yield self.searchItems()
                return
        else:
            # Wait timeout before expensive query
            sleep(0.5)
            yield self.defaultItems()
