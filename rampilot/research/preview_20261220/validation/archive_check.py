"""Temporary local copy only. Supply a separate ecbc65503 tree on PYTHONPATH."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from system.loggerd import rlog_archive


def check(read_bytes):
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "realdata"
        records = {}
        for j in range(20):
            name = f"00000000--0000000000--{j}"
            folder = root / name
            folder.mkdir(parents=True)
            data = read_bytes(j)
            assert data
            (folder / "rlog.zst").write_bytes(data)
            (folder / "sample.video").write_bytes(b"synthetic")
            records[name] = sha256(data).digest()
            rlog_archive.retain(str(root), name)
            for p in folder.iterdir():
                p.unlink()
            folder.rmdir()
        for name, digest in records.items():
            saved = Path(rlog_archive.archived(str(root), name + "/rlog.zst"))
            assert sha256(saved.read_bytes()).digest() == digest
        assert len(list(rlog_archive.archive(str(root)).iterdir())) == len(records)
        print("temporary rotation verified", len(records))


if __name__ == "__main__":
    import sys

    root = Path(sys.argv[1])
    check(lambda j: (root / str(77 + j) / "rlog.zst").read_bytes())
