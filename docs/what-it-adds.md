# What it adds

The fork is the built-in Music Assistant integration's code at a Home Assistant release, plus five actions and one change to `play_media` ([below](#no-name-search-for-a-uri)). Everything else the built-in integration does (media players, library browsing, `search`, `get_library`, `get_queue`, `transfer_queue` and the rest) is unchanged: see [Home Assistant's Music Assistant documentation](https://www.home-assistant.io/integrations/music_assistant/).

The new actions live in one module, [extended.py](../custom_components/music_assistant/extended.py), registered by one line in `services.py`, so the built-in code stays as it is. They use the integration's own connection to Music Assistant, so there's no token to keep in `secrets.yaml`.

| Action | Target | What it does |
| :--- | :--- | :--- |
| `music_assistant.get_queue_items` | A speaker | The whole queue, a page at a time, with what it came from and its shuffle, repeat and Autoplay. The built-in `get_queue` can list items too (its `limit`), but not what the queue came from. |
| `music_assistant.edit_queue` | A speaker | Play an item, move it, remove it, or resume the queue after a live input. |
| `music_assistant.set_dont_stop_the_music` | A speaker | Turns Autoplay (Don't stop the music before Music Assistant 2.11) on or off for the speaker's queue. |
| `music_assistant.get_podcast_episodes` | A Music Assistant server | A podcast's episodes by URI, newest first, with your progress and short show notes. |
| `music_assistant.get_party_url` | A Music Assistant server | The Party plugin's guest link. |

Each is described field by field in the [actions reference](reference/actions.md).

## No name search for a URI

When `play_media` (or `media_player.play_media`) is given an id Music Assistant can't verify, the built-in integration searches for it by name as a last resort. For a URI (`provider://type/id`, or a URL) that search matches the URI's text and plays something unrelated: a live input that's offline, or one played by an id from before its device changed it, starts a random track. The fork skips the search for a URI, so the call fails with "Could not resolve … to playable media item" instead. A plain name ("Abbey Road") is still searched for. The check is `may_search_by_name()` in `extended.py`, called by one guard in `media_player.py`.

## The Party dashboard on a TV

Showing the Party dashboard on a display needs nothing new: the built-in integration already makes each display Music Assistant can cast to a media player. Call `media_player.play_media` on it with content type `dashboard` and media id `party` to show it, and `media_player.turn_off` to take it off. The player's state says what is showing. Use `music_assistant.get_party_url` to get the guest link for a QR code.

## Example

```yaml
action: music_assistant.get_queue_items
target:
  entity_id: media_player.kitchen
data:
  limit: 10
response_variable: queue
```
