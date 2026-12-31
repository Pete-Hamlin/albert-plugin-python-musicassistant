"""Interact with a music-assistant instance to control media/players.

Synopsis: <trigger> <entity filter>
"""

from pathlib import Path
from time import sleep
from typing import Any, Generator, override
from urllib.parse import urlparse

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

        self._internal_url: str = self.readConfig("internal_url", str) or "http://musicassistant.local:8123"
        self._public_url: str = self.readConfig("public_url", str) or ""
        self._api_key: str = self.readConfig("api_key", str) or ""
        self._search_limit: int = self.readConfig("search_limit", int) or 25
        self._selected_players: str = self.readConfig("selected_players", str) or ""
        self._search_items: str = self.readConfig("search_items", str) or "track,album,podcast_episode"

        self._headers["Authorization"] = f"Bearer {self._api_key}"
        self.active_url = self._internal_url or self._public_url

    ################################################################################
    ## CONFIG
    ################################################################################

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
    def search_limit(self, value: int):
        self._search_limit = value
        self.writeConfig("search_limit", value)

    @property
    def selected_players(self):
        return self._selected_players

    @selected_players.setter
    def selected_players(self, value: str):
        self._selected_players = value
        self.writeConfig("selected_players", value)

    @property
    def search_items(self):
        return self._search_items

    @search_items.setter
    def seach_items(self, value: str):
        self._search_items = value
        self.writeConfig("search_items", value)

    @override
    def configWidget(self):
        return [
            {"type": "label", "text": "Connect to your Home Assistant instance."},
            {
                "type": "lineedit",
                "label": "Internal URL",
                "property": "internal_url",
                "widget_properties": {"placeholderText": "e.g., http://musicassistant.local:8123"},
            },
            {
                "type": "lineedit",
                "label": "Public URL",
                "property": "public_url",
                "widget_properties": {"placeholderText": "e.g., https://your-domain.duckdns.org"},
            },
            {
                "type": "lineedit",
                "label": "Long-Lived Access Token",
                "property": "api_key",
                "widget_properties": {"echoMode": "Password"},
            },
            {
                "type": "lineedit",
                "label": "Selected Players",
                "property": "selected_players",
            },
            {
                "type": "lineedit",
                "label": "Search Items",
                "property": "search_items",
            },
            {
                "type": "spinbox",
                "property": "search_limit",
                "label": "Search Results Limit",
            },
        ]

    ################################################################################
    ## REQUESTS
    ################################################################################

    def _request(self, command: dict):
        endpoint = self.active_url.strip().rstrip("/") + "/api"
        debug(f"Querying: {endpoint}")
        response = requests.post(
            endpoint,
            json=command,
            headers=self._headers,
            timeout=10,
        )
        if response.ok:
            data = response.json()
            return data
        else:
            warning(f"Got response {response.status_code} querying {endpoint}: {response.text}")
            return []

    ################################################################################
    ## PLAYERS
    ################################################################################

    def playerItems(self, query: str) -> list[StandardItem]:
        """Generate a list of itemized list players on the current system.

        Args:
            query (str): Current query string.

        Returns:
            list[StandardItem]: List of itemized players

        """
        players = [
            StandardItem(
                id=str(player["player_id"]),
                text=player["name"],
                subtext=self.__player_subtext(player),
                icon_factory=lambda player=player: self.makePlayerIcon(player),
                actions=[Action("toggle", "Toggle active player", lambda player=player: self.__toggle_active_player(player))],
            )
            for player in self._request(command={"command": "players/all"})
            if query in player["name"]
        ]
        return players

    def __player_subtext(self, player: dict[Any, Any]):
        return "{} - {}, Volume: {}".format(
            player.get("provider", "").title(),
            player.get("playback_state", "").title(),
            player.get("volume_level"),
        )

    def __toggle_active_player(self, player: dict[Any, Any]):
        player_id: str = player["player_id"]
        if self.__player_active(player_id):
            self.selected_players = ",".join([item for item in self._selected_players.split(",") if player_id != item])
        else:
            active_players = self._selected_players.split(",")
            # Check if players can be grouped
            if all(active in player["can_group_with"] for active in active_players):
                self.selected_players = self._selected_players + "," + player_id
            else:
                # Otherwise blat existing group
                self.selected_players = player["player_id"]

    def __player_active(self, player_id: str):
        return player_id in self._selected_players

    def makePlayerIcon(self, player: dict[Any, Any]):
        status = ["player"]
        if player.get("playback_state") != "idle":
            status.append("play")
        if self.__player_active(player["player_id"]):
            status.append("active")
        icon = Path(__file__).parent / "icons/{}.svg".format("-".join(status))
        return Icon.image(icon)

    ################################################################################
    ## SEARCH
    ################################################################################

    def searchItems(self, query: str, ctx) -> Generator[list[StandardItem]]:
        """Search Music Assistant for items matching the given query."""
        categories = self._search_items.split(",")
        command = {
            "command": "music/search",
            "args": {
                "search_query": str(query),
                "limit": self._search_limit,
                "media_types": categories,
            },
        }
        results = self._request(command=command)
        items = [item for item in self.defaultItems(query)]
        if not ctx.isValid:
            return
        for category in categories:
            if cat_list := results.get(category + "s"):
                items += [self.__create_search_item(item, category) for item in cat_list]
        yield items

        # Podcasts
        if "podcast_episode" in categories:
            for podcast in self._get_podcasts():
                # Stop wasting requests on aborted query
                if not ctx.isValid:
                    return
                if results := self.__search_pocast_episodes(podcast, query):
                    yield results
        return

    @staticmethod
    def __search_subtext(entry: dict, category: str) -> str:
        """Build the subtext for a search result item."""
        match category:
            case "podcast":
                return entry.get("publisher") or ""
            case "track":
                artists = ", ".join(artist.get("name", "") for artist in entry.get("artists", []))
                album = (entry.get("album") or {}).get("name", "")
                return " - ".join(part for part in (artists, album) if part)
            case _:
                # Just return what it is
                return category.title()

    def __create_search_item(self, entry: dict[str, str], category: str):
        name = entry.get("name", "")
        return StandardItem(
            id=entry.get("uri") or f"{entry.get('item_id', name)}",
            text=name,
            subtext=self.__search_subtext(entry, category),
            icon_factory=lambda category=category: self.makeEntityIcon(category),
            actions=[
                Action("mix", "Endless mix", lambda entry=entry: self.__radio_mix(entry.get("uri"))),
                Action("play", "Play now", lambda entry=entry: self.__play_media(entry.get("uri"))),
                Action("enqueue", "Queue item", lambda entry=entry: self.__play_media(entry.get("uri"), option="add")),
                Action("next", "Play next", lambda entry=entry: self.__play_media(entry.get("uri"), option="next")),
            ],
        )

    def __play_media(self, media: str | list[str], option: str = "play"):
        command = {
            "command": "player_queues/play_media",
            "args": {
                "queue_id": self.__get_queue_id(),
                "media": media,
                "option": option,
            },
        }
        self._request(command)

    def __radio_mix(self, media: str | list[str]):
        command = {
            "command": "player_queues/play_media",
            "args": {
                "queue_id": self.__get_queue_id(),
                "media": media,
                "option": "play",
                "radio_mode": True,
            },
        }
        self._request(command)

    @staticmethod
    def makeEntityIcon(category: str):
        return Icon.image(Path(__file__).parent / f"icons/{category}.svg")

    ################################################################################
    ## PODCASTS
    ################################################################################

    def _get_podcasts(self) -> list[dict[str, str]]:
        command = {
            "command": "music/podcasts/library_items",
            "args": {
                "limit": self._search_limit,
                "summary": False,
            },
        }
        return self._request(command)

    def __search_pocast_episodes(self, podcast: dict[str, str], query: str):
        # __PRINT_LOC_START
        print("┆__search_pocast_episodes┆ ┊1┊")  # __PRINT_LOC_END
        command = {
            "command": "music/podcasts/podcast_episodes",
            "args": {
                "item_id": podcast["item_id"],
                "provider_instance_id_or_domain": podcast["provider"],
                "search": str(query),
                "limit": self._search_limit,
            },
        }
        results = self._request(command)
        return [self.__create_search_item(item, "podcast_episode") for item in results]

    ################################################################################
    ## NOW PLAYING
    ################################################################################

    def _resolve_ma_image(self, image_url: str | None) -> Path | None:
        if not image_url:
            return None
        url = image_url if image_url.startswith("http") else f"{self.active_url}{image_url}"
        name = Path(urlparse(url).path).name or "now_playing"
        cache_dir = Path(self.cacheLocation())
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / name
        if not cache_path.exists():
            r = requests.get(url, headers=self._headers, timeout=10)
            if not r.ok:
                return None
            cache_path.write_bytes(r.content)
        return cache_path

    def nowPlaying(self) -> list[StandardItem]:
        players = self._request({"command": "players/all"}) or []
        selected = {p for p in self._selected_players.split(",") if p}

        candidates = [p for p in players if p.get("player_id") in selected] or players
        candidates = [p for p in candidates if p.get("state") in ("playing", "paused") and p.get("current_media")]

        items = []
        for player in candidates:
            player_id = player.get("player_id")
            media = player.get("current_media") or {}
            title = media.get("title") or media.get("name")
            artist = media.get("artist")
            # if not title or title in playing:
            if not title:
                continue
            text = f"{title} - {artist}" if artist else title

            speaker = player.get("display_name") or player.get("name")
            volume = player.get("volume_level")
            subtext = f"{player.get('provider')} - {speaker} - Volume: {volume}" if volume else f"{player.get('provider')} - {speaker}"

            # Unholy icon fudging
            icon_path = self._resolve_ma_image(media.get("image_url") or media.get("image"))
            icon_factory = (lambda p=icon_path: Icon.image(str(p))) if icon_path else self.makeEntityIcon("player-play")
            items.append(
                StandardItem(
                    id=f"now_playing_{player['player_id']}",
                    text=text,
                    subtext=subtext,
                    icon_factory=icon_factory,
                    actions=[
                        Action(
                            "play_pause",
                            "Play/Pause",
                            lambda command="player_queues/play_pause", player_id=player_id: self.__media_command(command, player_id),
                        ),
                        Action(
                            "next",
                            "Next item",
                            lambda command="player_queues/next", player_id=player_id: self.__media_command(command, player_id),
                        ),
                        Action(
                            "previous",
                            "Previous item",
                            lambda command="player_queues/previous", player_id=player_id: self.__media_command(command, player_id),
                        ),
                    ],
                )
            )
        return items

    def __get_queue_id(self) -> str:
        [parent, *children] = self._selected_players.split(",")
        if children:
            command = {
                "command": "players/cmd/group_many",
                "args": {
                    "target_player": parent,
                    "child_player_ids": children,
                },
            }
            self._request(command)
        return parent

    def __media_command(self, ma_command, player_id: str | None = None):
        queue_id = player_id or self._selected_players.split(",")[0]
        command = {"command": ma_command, "args": {"queue_id": queue_id}}
        self._request(command)

    ################################################################################
    ## ITEMS
    ################################################################################

    def defaultItems(self, query: str = "") -> list[StandardItem]:
        return [
            StandardItem(
                id=item,
                text=item.replace("_", "/").title(),
                icon_factory=lambda category=f"media-{item}": self.makeEntityIcon(category),
                actions=[Action(item, "Run Action", lambda command=f"player_queues/{item}": self.__media_command(command))],
            )
            for item in ["play_pause", "next", "previous"]
            if query in item
        ]

    def items(self, ctx):
        if query := ctx.query.strip():
            if query.startswith("players"):
                yield self.playerItems(query[7:])
                return
            elif len(query) >= 3:
                yield from self.searchItems(query, ctx)
                return
            yield self.defaultItems(query)
            return
        else:
            # Wait timeout before expensive query
            sleep(0.2)
            yield self.nowPlaying()
