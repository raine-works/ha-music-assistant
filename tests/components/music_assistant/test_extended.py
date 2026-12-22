"""The fork's own code (extended.py): the whole queue, its edits, podcasts, the Party link.

And no name search for a uri play_media can't play.

Not one of Home Assistant's tests: scripts/sync-upstream.sh leaves this file alone.
"""

from unittest.mock import AsyncMock, MagicMock, call

import pytest

from custom_components.music_assistant.const import DOMAIN
from custom_components.music_assistant.extended import (
    episode_page,
    may_search_by_name,
    queue_page,
)
from custom_components.music_assistant.services import (
    MusicAssistantService,
    MusicAssistantServiceArgument,
)
from homeassistant.const import ATTR_CONFIG_ENTRY_ID, ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .common import setup_integration_from_fixtures

PLAYER = "media_player.test_player_1"
PLAYER_ID = "00:00:00:00:00:01"

QUEUE = {
    "current_index": 3,
    "items": 40,
    "shuffle_enabled": True,
    "repeat_mode": "off",
    "dont_stop_the_music_enabled": True,
    "sources": [
        {
            "name": "Road Trip",
            "uri": "spotify://playlist/abc",
            "media_type": "playlist",
            "image": {"path": "https://img/rt.jpg", "remotely_accessible": True},
        }
    ],
}
ITEMS = [
    {
        "queue_item_id": "q4",
        "name": "fallback",
        "duration": 201,
        "image": {"path": "/local/cover.jpg", "remotely_accessible": False},
        "media_item": {
            "name": "Song",
            "uri": "spotify://track/1",
            "artists": [{"name": "A"}, {"name": "B"}],
            "album": {"name": "Album"},
        },
    }
]


def test_a_queue_page() -> None:
    """Each item as the dashboards show it; a cover only when a browser can load it."""
    assert queue_page(QUEUE, ITEMS, 3) == {
        "current_index": 3,
        "total": 40,
        "offset": 3,
        "items": [
            {
                "id": "q4",
                "index": 3,
                "name": "Song",
                "artist": "A, B",
                "album": "Album",
                "duration": 201,
                "image": None,
                "uri": "spotify://track/1",
            }
        ],
        "source": {
            "name": "Road Trip",
            "uri": "spotify://playlist/abc",
            "media_type": "playlist",
            "image": "https://img/rt.jpg",
        },
        "shuffle": True,
        "repeat": "off",
        "autoplay": True,
        "dont_stop_the_music": True,
    }
    renamed = {"autoplay_enabled": True, "dont_stop_the_music_enabled": False}
    page = queue_page(renamed, [], 0)
    assert page["autoplay"] is page["dont_stop_the_music"] is True
    assert queue_page({}, [], 0)["source"] is None


def test_an_episode_page() -> None:
    """Newest first, a page of them, the show notes as short plain text."""
    episodes = [
        {"uri": "p://e/1", "name": "Old", "position": 1, "metadata": {"release_date": "2026-01-01"}},
        {
            "uri": "p://e/2",
            "name": "New",
            "position": 2,
            "duration": 3600,
            "resume_position_ms": 61400,
            "fully_played": False,
            "metadata": {
                "release_date": "2026-11-20",
                "description": "<p>Hi &amp; welcome" + " x" * 200 + "</p>",
                "images": [{"path": "https://img/e2.jpg", "remotely_accessible": True}],
            },
        },
        {"name": "No URI"},
    ]
    page = episode_page(episodes, 0, 1)
    assert page["total"] == 2 and page["offset"] == 0
    (newest,) = page["episodes"]
    assert newest["name"] == "New" and newest["resume"] == 61 and newest["played"] is False
    assert newest["image"] == "https://img/e2.jpg"
    assert newest["description"].startswith("Hi & welcome") and len(newest["description"]) == 280
    assert [e["name"] for e in episode_page(episodes, 1, 5)["episodes"]] == ["Old"]


async def test_get_queue_items(hass: HomeAssistant, music_assistant_client: MagicMock) -> None:
    """From the playing item, by default, on the speaker's queue."""
    await setup_integration_from_fixtures(hass, music_assistant_client)
    music_assistant_client.send_command.side_effect = [QUEUE, ITEMS]
    response = await hass.services.async_call(
        DOMAIN,
        "get_queue_items",
        {ATTR_ENTITY_ID: PLAYER, "limit": 10},
        blocking=True,
        return_response=True,
    )
    queue_id = music_assistant_client.send_command.call_args_list[0].kwargs["queue_id"]
    assert music_assistant_client.send_command.call_args_list[1] == call(
        "player_queues/items", queue_id=queue_id, limit=10, offset=3
    )
    assert response[PLAYER]["items"][0]["name"] == "Song"


@pytest.mark.parametrize(
    ("data", "command", "args"),
    [
        ({"action": "play", "item": 5}, "player_queues/play_index", {"index": 5}),
        (
            {"action": "move", "item": "q4", "shift": -2},
            "player_queues/move_item",
            {"queue_item_id": "q4", "pos_shift": -2},
        ),
        ({"action": "remove", "item": "q4"}, "player_queues/delete_item", {"item_id_or_index": "q4"}),
        ({"action": "resume"}, "player_queues/resume", {}),
    ],
)
async def test_edit_queue(
    hass: HomeAssistant, music_assistant_client: MagicMock, data, command, args
) -> None:
    """Each edit as Music Assistant's own command."""
    await setup_integration_from_fixtures(hass, music_assistant_client)
    await hass.services.async_call(DOMAIN, "edit_queue", {ATTR_ENTITY_ID: PLAYER, **data}, blocking=True)
    sent = music_assistant_client.send_command.call_args
    assert sent.args == (command,)
    assert {k: v for k, v in sent.kwargs.items() if k != "queue_id"} == args


async def test_an_edit_needs_its_item(
    hass: HomeAssistant, music_assistant_client: MagicMock
) -> None:
    await setup_integration_from_fixtures(hass, music_assistant_client)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "edit_queue", {ATTR_ENTITY_ID: PLAYER, "action": "remove"}, blocking=True
        )


@pytest.mark.parametrize(
    ("schema", "command", "setting"),
    [
        (100, "player_queues/dont_stop_the_music", "dont_stop_the_music_enabled"),
        (101, "player_queues/autoplay", "autoplay_enabled"),
    ],
)
async def test_dont_stop_the_music(
    hass: HomeAssistant,
    music_assistant_client: MagicMock,
    schema: int,
    command: str,
    setting: str,
) -> None:
    """The command the server knows: Autoplay, from Music Assistant 2.11."""
    music_assistant_client.server_info.schema_version = schema
    await setup_integration_from_fixtures(hass, music_assistant_client)
    await hass.services.async_call(
        DOMAIN, "set_dont_stop_the_music", {ATTR_ENTITY_ID: PLAYER, "enabled": False}, blocking=True
    )
    sent = music_assistant_client.send_command.call_args
    assert sent.args == (command,)
    assert {k: v for k, v in sent.kwargs.items() if k != "queue_id"} == {setting: False}


@pytest.mark.parametrize(("schema", "everything"), [(85, {}), (86, {"limit": 0})])
async def test_podcast_episodes_and_the_party_link(
    hass: HomeAssistant,
    music_assistant_client: MagicMock,
    schema: int,
    everything: dict[str, int],
) -> None:
    """On the only server when none is named, with every episode of a server that pages them."""
    music_assistant_client.server_info.schema_version = schema
    await setup_integration_from_fixtures(hass, music_assistant_client)
    music_assistant_client.send_command.side_effect = [
        [{"uri": "spotify://podcast_episode/9", "name": "Ep"}],
        "https://party.example/join",
    ]
    episodes = await hass.services.async_call(
        DOMAIN,
        "get_podcast_episodes",
        {"uri": "spotify://podcast/abc"},
        blocking=True,
        return_response=True,
    )
    assert music_assistant_client.send_command.call_args_list[0] == call(
        "music/podcasts/podcast_episodes",
        item_id="abc",
        provider_instance_id_or_domain="spotify",
        **everything,
    )
    assert episodes["episodes"][0]["name"] == "Ep"
    link = await hass.services.async_call(DOMAIN, "get_party_url", {}, blocking=True, return_response=True)
    assert link == {"url": "https://party.example/join"}
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "get_podcast_episodes", {"uri": "spotify://album/abc"}, blocking=True, return_response=True
        )


async def test_a_server_failure_is_an_error(
    hass: HomeAssistant, music_assistant_client: MagicMock
) -> None:
    """Music Assistant refusing a command fails the action with a Home Assistant error."""
    await setup_integration_from_fixtures(hass, music_assistant_client)
    music_assistant_client.send_command.side_effect = RuntimeError("gone")
    with pytest.raises(HomeAssistantError, match="party/url"):
        await hass.services.async_call(DOMAIN, "get_party_url", {}, blocking=True, return_response=True)
    with pytest.raises(HomeAssistantError, match="player_queues/resume"):
        await hass.services.async_call(
            DOMAIN, "edit_queue", {ATTR_ENTITY_ID: PLAYER, "action": "resume"}, blocking=True
        )


async def test_a_named_server_and_none_loaded(
    hass: HomeAssistant, music_assistant_client: MagicMock
) -> None:
    """A named server is used; with none named and none loaded, the action says to name one."""
    entry = await setup_integration_from_fixtures(hass, music_assistant_client)
    music_assistant_client.send_command.return_value = "https://party.example/join"
    link = await hass.services.async_call(
        DOMAIN,
        "get_party_url",
        {ATTR_CONFIG_ENTRY_ID: entry.entry_id},
        blocking=True,
        return_response=True,
    )
    assert link == {"url": "https://party.example/join"}

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    music_assistant_client.send_command.reset_mock()
    for action, data in (
        ("get_party_url", {}),
        ("get_podcast_episodes", {"uri": "spotify://podcast/abc"}),
    ):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(DOMAIN, action, data, blocking=True, return_response=True)
    music_assistant_client.send_command.assert_not_called()


def test_only_a_name_is_searched_for() -> None:
    """A uri names one exact item; only a name may be searched for."""
    assert may_search_by_name("Abbey Road")
    assert not may_search_by_name("sendspin_source://audio_source/abc123")
    assert not may_search_by_name("spotify://track/1")
    assert not may_search_by_name("https://example.com/stream.mp3")


async def test_an_unplayable_uri_is_not_searched_for(
    hass: HomeAssistant, music_assistant_client: MagicMock
) -> None:
    """A live input Music Assistant can't play is an error, never a name search.

    The search would play whatever matched the uri's text.
    """
    music_assistant_client.server_info.schema_version = 33
    await setup_integration_from_fixtures(hass, music_assistant_client)
    music_assistant_client.music.verify_item_uri = AsyncMock(return_value=False)
    music_assistant_client.music.get_item_by_name = AsyncMock()
    music_assistant_client.send_command.reset_mock()

    with pytest.raises(HomeAssistantError, match="Could not resolve"):
        await hass.services.async_call(
            DOMAIN,
            MusicAssistantService.PLAY_MEDIA,
            {
                ATTR_ENTITY_ID: PLAYER,
                MusicAssistantServiceArgument.MEDIA_ID: "sendspin_source://audio_source/gone",
            },
            blocking=True,
        )
    assert music_assistant_client.music.get_item_by_name.call_count == 0
    assert not any(
        c.args and c.args[0] == "player_queues/play_media"
        for c in music_assistant_client.send_command.call_args_list
    )
