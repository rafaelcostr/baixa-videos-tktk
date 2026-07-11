import hashlib

from app.services.dedup import compute_file_hash, compute_url_hash


def test_compute_file_hash_uses_sha256(tmp_path):
    content = b"media-os-test"
    path = tmp_path / "clip.bin"
    path.write_bytes(content)

    assert compute_file_hash(path) == hashlib.sha256(content).hexdigest()


def test_compute_url_hash_is_stable_and_strips_outer_spaces():
    url = "https://example.com/video/123"

    assert compute_url_hash(f"  {url}  ") == compute_url_hash(url)
    assert compute_url_hash(url) != compute_url_hash(url + "?quality=hd")
