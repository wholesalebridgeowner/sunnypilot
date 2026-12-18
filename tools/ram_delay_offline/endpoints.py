"""Print non-identifying startup and endpoint summaries for private qlog files."""
import sys
from pathlib import Path
import capnp
import zstandard as z

def read(path, schema):
    cache = saved = None
    build = "unknown"
    samples = []
    with open(path, "rb") as stream, z.ZstdDecompressor().stream_reader(stream) as reader:
        for e in schema.Event.read_multiple_bytes(reader.read()):
            if e.which() == "initData":
                build = e.initData.gitCommit[:8]
                for p in e.initData.params.entries:
                    if p.key == "LagdValueCache" and p.value:
                        cache = float(p.value)*1000
                    if p.key == "LiveDelay" and p.value:
                        with schema.Event.from_bytes(p.value) as last:
                            saved = last.liveDelay.lateralDelayEstimate*1000
            if e.which() == "liveDelay" and e.valid:
                d = e.liveDelay
                samples.append((1000*d.lateralDelay, 1000*d.lateralDelayEstimate,
                                1000*d.lateralDelayEstimateStd, d.validBlocks, str(d.status)))
    def fmt(v):
        return '-' if v is None else f'{v:.2f}'
    print(Path(path).stem, build, fmt(cache), fmt(saved), len(samples),
          *([fmt(samples[0][0]), *(fmt(x) for x in samples[-1][:3]), *samples[-1][3:]] if samples else []))

if __name__ == "__main__":
    schema = capnp.load(str(Path(sys.argv[1]).resolve()))
    print("file build cache saved n first last estimate sd blocks status")
    for f in sys.argv[2:]:
        read(f, schema)
