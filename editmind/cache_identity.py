"""Content identity for media caches, never filenames alone."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path


def file_digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def render_identity(source, clips, settings):
    return hashlib.sha256(json.dumps({
        'source_sha256': file_digest(source), 'clips': clips,
        'settings': settings, 'version': 1,
    }, sort_keys=True, default=str).encode()).hexdigest()


def cache_valid(cache, identity, media):
    """Enhanced media is allowed only if both recipe AND actual bytes match."""
    return (cache.get('identity') == identity and Path(media).is_file()
            and cache.get('media_sha256') == file_digest(media))
