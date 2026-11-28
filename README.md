# USA TV Next (Trial)

Live TV channels across 10 genres: Sports, Entertainment, News, Premium, Kids, Lifestyle, Documentaries, Local, Music, Latino.

Static Stremio addon hosted entirely on GitHub using raw URLs — no server required.

## Install

```
stremio://raw.githubusercontent.com/GabrielDieterly/usa-tv-next/refs/heads/fix/reelz-feed-label/manifest.json
```

[Install via Stremio Web](https://web.stremio.com/#/addons?addon=https%3A%2F%2Fraw.githubusercontent.com%2FGabrielDieterly%2Fusa-tv-next%2Frefs%2Fheads%2Ffix%2Freelz-feed-label%2Fmanifest.json)

## Refresh the trial lineup

Run `uv run --locked python -m harvester.refresh` with `ffprobe` installed.
The channel inventory in `deploy/channel-identities.json` maps the trial's
channel IDs to IPTV-org channel IDs and optional feed IDs. The refresh tests
the matching candidates and stages the catalog, metadata, and stream JSON
under `data/refresh`. Channels without a working matching feed are left out
of Discover and remain in the inventory for the next run.

## Routes

| Stremio Resource | URL Path |
|---|---|
| Manifest | `/manifest.json` |
| Catalog | `/catalog/tv/all.json` |
| Catalog (genre) | `/catalog/tv/all/genre={Genre}.json` |
| Meta | `/meta/tv/{id}.json` |
| Stream | `/stream/tv/{id}.json` |

## Structure

```
manifest.json
catalog/tv/all.json
catalog/tv/all/genre={Genre}.json
meta/tv/ustv-{uuid}.json
stream/tv/ustv-{uuid}.json
public/logo.png
public/background.jpg
public/logos/usa/{channel}.png
public/posters/usa/{channel}.png
```
