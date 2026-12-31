"""Build GreyRoll's bond CE index and sprite from public Chaldea / Atlas data.

    python prepare_bonds.py [--resources PATH] [--cache PATH] [--offline]

Reads active.json and public images only. Assets cached by the local exporter
are reused read-only; newly fetched icons go into the separate build cache.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import io
import json
from pathlib import Path
import threading
import time

from PIL import Image
import requests


ROOT = Path(__file__).resolve().parent
NAMES = ROOT.parent / "sites/qsnnn-connect/strength/report-assets.json.gz"
GRID = 22
SIZE = (150, 68)


def entries(resources):
    active = json.loads((resources / "active.json").read_bytes())["directory"]
    if not active or Path(active).name != active or active in (".", ".."):
        raise ValueError("Invalid public data directory")
    data = resources / active / "data"
    names = json.loads(gzip.decompress(NAMES.read_bytes()))["bonds"]
    catalog = json.loads((ROOT / "public/catalog.json").read_bytes())
    records = {}
    for part in sorted(data.glob("craftEssences.*.json")):
        for ce in json.loads(part.read_bytes()):
            if not ce.get("bondEquipOwner"):
                continue
            owner, eid = str(ce["bondEquipOwner"]), int(ce["id"])
            if owner not in catalog or eid in records or eid <= 0:
                raise ValueError(f"Unexpected or duplicate CE {eid}, owner {owner}")
            # Names are indexed by CE, not servant name: different classes can
            # have the same name, and some servants have two bond CEs.
            name = names.get(str(eid), [ce["name"]])[0]
            url = ce.get("extraAssets", {}).get("equipFace", {}).get("equip", {}).get(str(eid))
            if url and url != f"https://static.atlasacademy.io/JP/EquipFaces/f_{eid}0.png":
                raise ValueError(f"Unexpected public asset URL for {eid}")
            records[eid] = (owner, name, url)
    if not records or len(records) > GRID * GRID or not set(names).issubset(map(str, records)):
        raise ValueError("Missing craft essence data or atlas capacity exceeded")
    return records


def stamp(url, raw):
    return hashlib.sha256(url.encode()).hexdigest() + ":" + hashlib.sha256(raw).hexdigest()


def decode(raw):
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
        if im.size != SIZE:
            raise ValueError("Unexpected EquipFaces dimensions")
        return im.convert("RGBA")


def collect(records, resources, cache, offline):
    sources = (resources / "images/public-v2", resources / "images", cache)
    images = {}
    for eid, (_, _, url) in records.items():
        if not url:
            continue
        for src in sources:
            path = src / f"equip-{eid}.png"
            if not path.is_file():
                continue
            try:
                raw = path.read_bytes()
                if path.with_suffix(".png.sha256").read_text().strip() == stamp(url, raw):
                    images[eid] = decode(raw)
                    break
            except (OSError, ValueError):
                continue
    print(f"Verified {len(images)} cached icons / {len(records)}", flush=True)
    if offline or len(images) == len(records):
        return images

    cache.mkdir(parents=True, exist_ok=True)
    lock, worker = threading.Lock(), threading.local()
    next_request = 0.0

    def download(eid):
        nonlocal next_request
        if not hasattr(worker, "client"):
            worker.client = requests.Session()
        url = records[eid][2]
        for attempt in range(2):
            with lock:
                time.sleep(max(0, next_request - time.monotonic()))
                next_request = time.monotonic() + .25
            try:
                with worker.client.get(url, timeout=(4, 7), allow_redirects=False) as reply:
                    if reply.status_code == 429:
                        seconds = reply.headers.get("Retry-After", "5")
                        with lock:
                            wait = int(seconds) if seconds.isdigit() else 5
                            next_request = max(next_request, time.monotonic() + wait)
                        continue
                    if reply.status_code != 200 and reply.status_code < 500:
                        return None
                    reply.raise_for_status()
                    raw = reply.content
                    im = decode(raw)
            except (requests.RequestException, OSError, ValueError):
                if not attempt:
                    time.sleep(1)
                continue
            path = cache / f"equip-{eid}.png"
            path.write_bytes(raw)
            path.with_suffix(".png.sha256").write_text(stamp(url, raw), encoding="ascii")
            return im
        return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        todo = {pool.submit(download, eid): eid for eid in sorted(records)
                if eid not in images and records[eid][2]}
        for i, task in enumerate(as_completed(todo), 1):
            if (im := task.result()) is not None:
                images[todo[task]] = im
            if i % 50 == 0:
                print(f"Fetched {i} / {len(todo)}; {len(images)} valid", flush=True)
    return images


def build(resources, cache, offline=False):
    records = entries(resources)
    images = collect(records, resources, cache, offline)
    if not images:
        raise RuntimeError("No verified bond icons, keeping previous build")
    w, h = SIZE
    atlas = Image.new("RGBA", (GRID * w, GRID * h))
    index = {}
    count = 0
    for eid, (owner, name, _) in sorted(records.items()):
        icon = None
        if eid in images:
            icon = count
            atlas.paste(images[eid], ((icon % GRID) * w, (icon // GRID) * h))
            count += 1
        index.setdefault(owner, []).append(dict(id=eid, name=name, icon=icon))
    output = ROOT / "public/bonds.webp"
    atlas.save(output, quality=90, method=5)
    (ROOT / "bonds.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    print(f"{len(index)} owners; {len(records)} CEs; {count} icons; {output.stat().st_size} bytes")
    if len(images) < len(records):
        print("Names only:", sorted(records.keys() - images.keys()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resources", type=Path, default=Path("../vendor/fgo-resources"))
    parser.add_argument("--cache", type=Path, default=Path("../outputs/bond-face-cache"))
    parser.add_argument("--offline", action="store_true", help="Read only verified cached icons.")
    build(**vars(parser.parse_args()))
