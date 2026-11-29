from editmind.cache_identity import render_identity, cache_valid, file_digest


def test_same_path_new_source_invalidates(tmp_path):
    source=tmp_path/'source';source.write_bytes(b'old')
    a=render_identity(source,[{'start':0,'end':2}],{'audio':1})
    source.write_bytes(b'new')
    assert render_identity(source,[{'start':0,'end':2}],{'audio':1}) != a


def test_cut_and_settings_changes_invalidate(tmp_path):
    source=tmp_path/'source';source.write_bytes(b'source')
    a=render_identity(source,[{'end':2}],{'crop':1})
    assert render_identity(source,[{'end':3}],{'crop':1})!=a
    assert render_identity(source,[{'end':2}],{'crop':0})!=a


def test_mutated_base_requires_matching_bytes(tmp_path):
    media=tmp_path/'base';media.write_bytes(b'enhanced')
    record={'identity':'recipe','media_sha256':file_digest(media)}
    assert cache_valid(record,'recipe',media)
    assert not cache_valid(record,'other',media)
    media.write_bytes(b'corrupted')
    assert not cache_valid(record,'recipe',media)
    assert not cache_valid({},'recipe',media)
