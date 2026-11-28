"""Build the trial catalog from explicit channel IDs and probed video feeds."""
from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit
from urllib.request import urlopen

from harvester.inject import _make_stream_entry
from harvester.models import ParsedStream, StreamStatus
from harvester.tester import test_streams

ROOT = Path(__file__).resolve().parent.parent
STREAM_INDEX = "https://iptv-org.github.io/api/streams.json"
IDENTITIES = ROOT / "deploy/channel-identities.json"


class SourceFeed(NamedTuple):
    feed_id: str | None
    url: str
    title: str


def _read(path: Path):
    return json.loads(path.read_text())


def _load_index() -> dict[str, list[SourceFeed]]:
    with urlopen(STREAM_INDEX, timeout=30) as response:
        rows = json.load(response)
    urls = defaultdict(list)
    identities = defaultdict(set)
    for row in rows:
        channel = row.get("channel")
        if channel:
            identities[row["url"]].add(channel)
    for row in rows:
        channel = row.get("channel")
        url = row["url"]
        parsed = urlsplit(url)
        if (
            channel and len(identities[url]) == 1
            and parsed.scheme in ("https", "http") and parsed.hostname
            and not parsed.username and not parsed.password
            and not row.get("referrer") and not row.get("user_agent")
        ):
            title = " ".join((row.get("title") or "").split())
            urls[channel].append(SourceFeed(row.get("feed"), url, title))
    if not urls:
        raise RuntimeError("The stream index did not return usable channel IDs")
    return urls


def _candidate_labels(
    identities: list[dict], index: dict[str, list[SourceFeed]]
) -> dict[str, dict[str, str]]:
    candidates = {}
    for row in identities:
        channel_name = row["name"].strip()
        labels = dict.fromkeys(row.get("verified_urls", []), channel_name)
        for feed in index.get(row["iptv_org"], []):
            if "feeds" not in row or feed.feed_id in row["feeds"]:
                labels[feed.url] = feed.title or labels.get(feed.url, channel_name)
        candidates[row["id"]] = labels
    return candidates


def _label_stream(stream: dict, title: str) -> dict:
    quality = "Full HD" if stream["name"] == "FHD" else stream["name"]
    description = f"{quality} · HTTP feed" if urlsplit(stream["url"]).scheme == "http" else quality
    return {**stream, "name": title, "description": description}


def _snapshot(identities: list[dict], working: dict, candidates: dict[str, dict[str, str]]) -> dict[Path, dict]:
    files = {}
    catalog = []
    by_genre = defaultdict(list)
    for row in identities:
        channel_id = row["id"]
        meta_path = Path(f"meta/tv/{channel_id}.json")
        stream_path = Path(f"stream/tv/{channel_id}.json")
        meta = _read(ROOT / meta_path)["meta"]
        if meta["name"] != row["name"] or meta["id"] != channel_id:
            raise ValueError(f"Channel identity does not match metadata for {channel_id}")
        labels = candidates[channel_id]
        verified = [working[url] for url in labels if url in working]
        verified.sort(key=lambda result: (not result.url.startswith("https://"), result.url))
        streams = [
            _label_stream(_make_stream_entry(result.model_dump()), labels[result.url])
            for result in verified
        ]
        meta["streams"] = streams
        files[meta_path] = {"meta": meta}
        files[stream_path] = {"streams": streams}
        if streams:
            catalog.append(meta)
            by_genre[meta["genre"]].append(meta)
    files[Path("catalog/tv/all.json")] = {"metas": catalog}
    for path in (ROOT / "catalog/tv/all").glob("genre=*.json"):
        genre = path.stem.removeprefix("genre=")
        files[path.relative_to(ROOT)] = {"metas": by_genre[genre]}
    return files


async def refresh(timeout: float, concurrency: int, output: Path) -> dict:
    identities = _read(IDENTITIES)
    candidates = _candidate_labels(identities, _load_index())
    probe_urls = dict.fromkeys(url for urls in candidates.values() for url in urls)
    results = await test_streams(
        [ParsedStream(url=url) for url in probe_urls], timeout=timeout, concurrency=concurrency,
    )
    working = {
        result.url: result for result in results
        if result.status == StreamStatus.WORKING and result.codecs.video
    }
    if not working:
        raise RuntimeError("No confirmed video feeds. No catalog was written.")

    files = _snapshot(identities, working, candidates)
    playable = {c["id"] for c in files[Path("catalog/tv/all.json")]["metas"]}
    listed = {c["id"] for c in _read(ROOT / "catalog/tv/all.json")["metas"]}
    labels = {row["id"]: row["name"] for row in identities}
    report = {
        "inventory_channels": len(identities),
        "candidate_urls": len(probe_urls),
        "working_video_urls": len(working),
        "playable_channels": len(playable),
        "newly_playable": sorted(labels[c] for c in playable - listed),
        "hidden_from_catalog": sorted(labels[c] for c in listed - playable if c in labels),
        "channels_without_candidates": sorted(labels[c] for c, urls in candidates.items() if not urls),
        "channels_with_failed_probes": sorted(
            labels[c] for c, urls in candidates.items() if urls and c not in playable
        ),
    }
    for path, payload in files.items():
        destination = output / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(payload, separators=(",", ":")))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data/refresh")
    parser.add_argument("--timeout", type=float, default=8)
    parser.add_argument("--concurrency", type=int, default=6)
    args = parser.parse_args()
    if args.output.resolve() == ROOT:
        parser.error("Use a separate output directory for the staged catalog")
    print(json.dumps(asyncio.run(refresh(args.timeout, args.concurrency, args.output)), indent=2))


if __name__ == "__main__":
    main()
