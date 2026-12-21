"""Bounded same-volume rlog retention. Never copy video or impede normal rotation."""
import os
import re
import stat
import time
from pathlib import Path

MAX_AGE = 7 * 86400
MAX_BYTES = 6 * 1024**3
SEGMENT = re.compile(r'(?:[0-9a-fA-F]{8}--[0-9a-fA-F]{10}|[0-9]{4}-[0-9]{2}-[0-9]{2}--[0-9]{2}-[0-9]{2}-[0-9]{2})--[0-9]+')


def archive(root: str) -> Path:
  return Path(root).parent / '.ram-rlogs'


def archived(root: str, fn: str) -> str | None:
  segment, sep, name = fn.partition('/')
  if not sep or name != 'rlog.zst' or not SEGMENT.fullmatch(segment):
    return None
  path = archive(root) / (segment + '.zst')
  try:
    info = path.lstat()
    if stat.S_ISREG(info.st_mode) and info.st_size and info.st_mtime >= time.time() - MAX_AGE:
      return str(path)
  except FileNotFoundError:
    pass
  return None


def prune(root: str) -> None:
  folder = archive(root)
  if not folder.is_dir() or folder.is_symlink():
    return
  cutoff = time.time() - MAX_AGE
  files = []
  for path in folder.glob('*.zst'):
    if SEGMENT.fullmatch(path.stem):
      info = path.lstat()
      if stat.S_ISREG(info.st_mode):
        files.append((info.st_mtime, path, max(info.st_size, info.st_blocks * 512)))
  used = 0
  for modified, path, size in sorted(files, reverse=True):
    used += size
    if modified < cutoff or used > MAX_BYTES:
      path.unlink(missing_ok=True)


def retain(root: str, segment: str) -> None:
  if not SEGMENT.fullmatch(segment):
    return
  source = Path(root) / segment / 'rlog.zst'
  try:
    info = source.lstat()
  except FileNotFoundError:
    return
  if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES or info.st_mtime < time.time() - MAX_AGE:
    return
  folder = archive(root)
  folder.mkdir(mode=0o700, exist_ok=True)
  if folder.is_symlink():
    raise OSError('unexpected archive symlink')
  target = folder / (segment + '.zst')
  try:
    os.link(source, target, follow_symlinks=False)
  except FileExistsError:
    if not target.samefile(source):
      raise
  prune(root)
