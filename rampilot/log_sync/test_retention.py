import ast
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from system.loggerd import rlog_archive as archive


class Retention(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.root = Path(tmp.name) / 'realdata'
    self.root.mkdir()
    self.segment = '0000046b--889ba481cb--75'
    self.fn = self.segment + '/rlog.zst'
    self.src = self.root / self.fn
    self.src.parent.mkdir()
    self.src.write_bytes(b'compressed telemetry')
    (self.src.parent / 'fcamera.hevc').write_bytes(b'video')

  def test_rotation(self):
    archive.retain(str(self.root), self.segment)
    archive.retain(str(self.root), self.segment)
    path = Path(archive.archived(str(self.root), self.fn))
    self.assertTrue(path.samefile(self.src))
    shutil.rmtree(self.src.parent)
    self.assertEqual(path.read_bytes(), b'compressed telemetry')
    self.assertEqual(list(path.parent.iterdir()), [path])
    self.assertIsNone(archive.archived(str(self.root), '../' + self.fn))
    self.assertIsNone(archive.archived(str(self.root), self.segment + '/fcamera.hevc'))

  def test_expiry(self):
    archive.retain(str(self.root), self.segment)
    with patch.object(time, 'time', return_value=time.time() + 7*86400 + 1):
      archive.prune(str(self.root))
    self.assertFalse(list(archive.archive(str(self.root)).iterdir()))
    self.assertTrue(self.src.exists())

  def test_budget(self):
    os.utime(self.src, (time.time()-10, time.time()-10))
    archive.retain(str(self.root), self.segment)
    new = self.segment[:-1] + '6'
    (self.root / new).mkdir()
    dest = self.root / new / 'rlog.zst'
    dest.write_bytes(b'x')
    with patch.object(archive, 'MAX_BYTES', max(dest.stat().st_blocks*512, 1)):
      archive.retain(str(self.root), new)
    self.assertIsNone(archive.archived(str(self.root), self.fn))
    self.assertTrue(archive.archived(str(self.root), new + '/rlog.zst'))

  def test_symlink(self):
    self.src.unlink()
    self.src.symlink_to('fcamera.hevc')
    archive.retain(str(self.root), self.segment)
    self.assertIsNone(archive.archived(str(self.root), self.fn))

  def test_athena(self):
    # Exercise the actual dispatch functions without importing hardware dependencies.
    tree = ast.parse(Path('system/athena/athenad.py').read_text())
    names = {'strip_zst_extension', 'listDataDirectory', 'scan_dir', 'uploadFilesToUrls', 'parked_only_blocked'}
    funcs = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in names]
    for f in funcs:
      f.decorator_list = []
    jobs = []
    paths = SimpleNamespace(log_root=lambda: str(self.root), log_root_external=lambda: str(self.root / 'no_mount'))
    scope = dict(os=os, time=time, Paths=paths, rlog_archive=archive, listUploadQueue=lambda: [],
                 UploadFile=SimpleNamespace(from_dict=lambda d: SimpleNamespace(**d)),
                 UploadItem=SimpleNamespace, replace=lambda item, **kw: item, asdict=vars,
                 hashlib=__import__('hashlib'), upload_queue=SimpleNamespace(put_nowait=jobs.append),
                 UploadQueueCache=SimpleNamespace(cache=lambda x: None))
    exec('from __future__ import annotations\n' + ast.unparse(ast.Module(body=funcs, type_ignores=[])), scope)
    archive.retain(str(self.root), self.segment)
    shutil.rmtree(self.src.parent)
    self.assertEqual(scope['listDataDirectory'](), [self.fn])
    result = scope['uploadFilesToUrls']([dict(fn=self.fn, url='https://example.invalid/', headers={}, allow_cellular=False, priority=1)])
    self.assertEqual(result['enqueued'], 1)
    self.assertEqual(Path(jobs[0].path).read_bytes(), b'compressed telemetry')

    class State(dict):
      valid = {'deviceState': True}
      recv_time = {'deviceState': time.monotonic()}

    sm = State(deviceState=SimpleNamespace(started=False, networkMetered=False))
    blocked = scope['parked_only_blocked']
    self.assertFalse(blocked(sm, jobs[0]))
    sm['deviceState'].started = True
    self.assertTrue(blocked(sm, jobs[0]))
    sm['deviceState'].started = False
    sm.recv_time['deviceState'] -= 5
    self.assertTrue(blocked(sm, jobs[0]))

  def test_deleter(self):
    import threading
    tree = ast.parse(Path('system/loggerd/deleter.py').read_text())
    func = next(f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == 'deleter_thread')
    lock = self.src.parent / 'rlog.lock'
    lock.touch()
    paths = SimpleNamespace(log_root=lambda: str(self.root), log_root_external=lambda: str(self.root / 'no_mount'))
    scope = dict(threading=threading, time=time, os=os, Path=Path, Paths=paths, shutil=shutil,
                 MIN_BYTES=5*1024**3, MIN_PERCENT=10, DELETE_LAST=[], rlog_archive=archive,
                 get_available_bytes=lambda **kw: 0, get_available_percent=lambda **kw: 15,
                 listdir_by_creation=lambda root: [self.segment], get_preserved_segments=lambda dirs: set(),
                 cloudlog=SimpleNamespace(info=lambda msg: None))
    exec(ast.unparse(func), scope)
    for locked in (True, False):
      stop = threading.Event()
      stop.wait = lambda delay: stop.set()
      scope['deleter_thread'](stop)
      self.assertEqual(self.src.exists(), locked)
      self.assertEqual(bool(archive.archived(str(self.root), self.fn)), not locked)
      if locked:
        lock.unlink()
