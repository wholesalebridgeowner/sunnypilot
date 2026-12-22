import os, capnp, zstandard
from pathlib import Path

L = capnp.load(
    str((Path(os.environ["SCHEMA"]) / "log.capnp").resolve()),
    imports=[str(Path(os.environ["SCHEMA"]).resolve())],
).Event


def msgs(p):
    with p.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as r:
        b = r.read()
    yield from L.read_multiple_bytes(b, traversal_limit_in_words=2**28)


def read(filename):
    route, i = Path(filename).name.lstrip("r").split("_")
    yield from msgs(Path(os.environ["RAM_LOG_DIR"]) / route / i / "rlog.zst")
