import os
from datetime import datetime, timedelta, timezone

from app.services.storage_policy import cleanup_old_temp_files, directory_size


def make_old(path):
    old = (datetime.now(timezone.utc) - timedelta(hours=48)).timestamp()
    os.utime(path, (old, old))

def test_directory_size_counts_nested_files(tmp_path):
    nested = tmp_path / "theme" / "videos"
    nested.mkdir(parents=True)
    (nested / "clip.bin").write_bytes(b"12345")
    assert directory_size(tmp_path) == 5

def test_cleanup_only_removes_old_files_inside_temp_directories(tmp_path):
    temp = tmp_path / "theme" / "source" / "temp"
    videos = tmp_path / "theme" / "source" / "videos"
    temp.mkdir(parents=True)
    videos.mkdir(parents=True)
    old_temp, recent_temp, real_video = temp / "old.tmp", temp / "recent.tmp", videos / "video.mp4"
    old_temp.write_bytes(b"old")
    recent_temp.write_bytes(b"new")
    real_video.write_bytes(b"video")
    make_old(old_temp)
    make_old(real_video)
    assert cleanup_old_temp_files(tmp_path, older_than_hours=24, dry_run=True) == {"dry_run": True, "files": 1, "bytes": 3}
    assert old_temp.exists()
    result = cleanup_old_temp_files(tmp_path, older_than_hours=24, dry_run=False)
    assert result["files"] == 1
    assert not old_temp.exists()
    assert recent_temp.exists() and real_video.exists()
