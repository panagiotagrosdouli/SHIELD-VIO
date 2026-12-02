#!/usr/bin/env python3
"""Download one HTTPS dataset asset only when a registered SHA-256 is supplied."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    parsed = urllib.parse.urlparse(args.url)
    expected = args.sha256.lower().strip()
    if parsed.scheme != 'https' or len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected):
        parser.error('URL must use HTTPS and --sha256 must be 64 hexadecimal characters')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_name(args.output.name + '.partial')
    request = urllib.request.Request(args.url, headers={'User-Agent': 'SHIELD-VIO dataset acquisition'})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, partial.open('wb') as stream:
            shutil.copyfileobj(response, stream)
            final_url = response.geturl()
        if urllib.parse.urlparse(final_url).scheme != 'https':
            raise ValueError(f'HTTPS download redirected to a non-HTTPS URL: {final_url}')
        observed = sha256(partial)
        if observed != expected:
            raise ValueError(f'SHA-256 mismatch: expected {expected}, got {observed}; partial retained at {partial}')
        partial.replace(args.output)
        manifest = {
            'asset': args.output.name, 'source_url': args.url, 'final_url': final_url,
            'sha256': observed, 'verified_against_registered_sha256': True,
            'retrieved_utc': datetime.now(timezone.utc).isoformat(),
        }
        args.output.with_suffix(args.output.suffix + '.provenance.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(manifest, indent=2))
        return 0
    except Exception:
        if partial.exists() and partial.stat().st_size == 0:
            partial.unlink()
        raise

if __name__ == '__main__':
    raise SystemExit(main())
