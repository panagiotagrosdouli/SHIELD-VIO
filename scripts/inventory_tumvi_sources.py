"""Read-only inventory of official TUM-VI 512x512 EuRoC export metadata.

No sequence archives, images, IMU or ground-truth samples are downloaded.
A published MD5 is metadata, not verification of the archive bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

OFFICIAL_PAGE = "https://cvg.cit.tum.de/data/datasets/visual-inertial-dataset"
INDEXES = (
    # These first two hosts were observed as exact HTTPS redirects from the official origins.
    "https://cdn2.vision.in.tum.de/tumvi/exported/euroc/512_16/",
    "https://cvg.cit.tum.de/tumvi/exported/euroc/512_16/",
    "https://cdn3.vision.in.tum.de/tumvi/exported/euroc/512_16/",
    "https://vision.in.tum.de/tumvi/exported/euroc/512_16/",
)
FAMILIES = {"room": 6, "corridor": 5, "magistrale": 6, "outdoors": 8, "slides": 3}
EXPECTED = {f"{family}{i}": family for family, n in FAMILIES.items() for i in range(1, n + 1)}
ARCHIVE = re.compile(r"\.(?:tar\.gz|tar\.xz|tar|tgz|zip)$", re.I)
MAX_METADATA_BYTES = 2 * 1024 * 1024


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def permitted(url):
    p = urlsplit(url)
    return (p.scheme == "https" and p.netloc in {urlsplit(i).netloc for i in INDEXES}
            and p.path.startswith(urlsplit(INDEXES[0]).path)
            and not p.query and not p.fragment)


class MetadataRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not permitted(newurl) or ARCHIVE.search(urlsplit(newurl).path):
            p = urlsplit(newurl)
            raise ValueError(f"unapproved metadata redirect to {p.scheme}://{p.netloc}{p.path}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_metadata(url):
    if not permitted(url) or ARCHIVE.search(urlsplit(url).path):
        raise ValueError("only official index and metadata retrieval allowed")
    with build_opener(MetadataRedirectHandler()).open(url, timeout=30) as response:
        if not permitted(response.geturl()) or ARCHIVE.search(urlsplit(response.geturl()).path):
            raise ValueError("unexpected metadata redirect")
        data = response.read(MAX_METADATA_BYTES + 1)
    if len(data) > MAX_METADATA_BYTES:
        raise ValueError("metadata response too large")
    return data


def parse_index(index_url, data):
    parser = Links()
    parser.feed(data.decode("utf-8"))
    links = {}
    for href in parser.hrefs:
        url = urljoin(index_url, href)
        if not permitted(url):
            continue
        name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
        if not name or "/" in name or "\\" in name:
            continue
        if name in links and links[name] != url:
            raise ValueError(f"ambiguous index filename: {name}")
        links[name] = url
    result = []
    for sequence, family in sorted(EXPECTED.items()):
        token = re.compile(r"(?<![A-Za-z0-9])" + re.escape(sequence) + r"(?![A-Za-z0-9])")
        archives = [name for name in links if ARCHIVE.search(name) and token.search(name)]
        if len(archives) != 1:
            raise ValueError(f"{sequence}: expected exactly one archive, found {archives}")
        name = archives[0]
        stem = ARCHIVE.sub("", name)
        md5 = [sidecar for sidecar in (name + ".md5", stem + ".md5") if sidecar in links]
        if len(md5) != 1:
            raise ValueError(f"{sequence}: expected exactly one published MD5 sidecar")
        result.append({"sequence": sequence, "family": family, "archive_name": name,
                       "archive_url": links[name], "md5_url": links[md5[0]],
                       "ground_truth_coverage": "full" if family == "room" else "start_and_end",
                       "ground_truth_intervals_verified": False, "archive_bytes_verified": False,
                       "split": None})
    return result


def parse_md5(data, archive):
    text = data.decode("ascii").strip()
    match = re.fullmatch(r"([0-9a-fA-F]{32})\s+\*?([^\r\n]+)", text)
    if match is None or match[2].removeprefix("./") != archive:
        raise ValueError("published MD5 does not identify the expected archive")
    return match[1].lower()


def inventory(fetch=fetch_metadata):
    errors = []
    for index in INDEXES:
        try:
            data = fetch(index)
            rows = parse_index(index, data)
            for row in rows:
                sidecar = fetch(row["md5_url"])
                row["published_md5"] = parse_md5(sidecar, row["archive_name"])
                row["md5_sidecar_sha256"] = hashlib.sha256(sidecar).hexdigest()
            return {"schema_version": "SHIELD_VIO_TUMVI_SOURCE_INVENTORY_V1",
                    "official_page": OFFICIAL_PAGE, "index_url": index,
                    "index_sha256": hashlib.sha256(data).hexdigest(),
                    "sequences": rows, "sequence_count": len(rows),
                    "archive_resolution": [512, 512], "image_bit_depth": 16,
                    "license": "CC BY 4.0", "archive_bytes_verified": False,
                    "split_registry_frozen": False, "test_partition_loaded": False,
                    "confirmatory": False, "metadata_only": True}
        except (OSError, ValueError, UnicodeError) as exc:
            errors.append({"index": index, "error": str(exc)})
    raise RuntimeError(json.dumps({"official_index_unavailable_or_invalid": errors}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = inventory()
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "sequences"}, indent=2))


if __name__ == "__main__":
    main()
