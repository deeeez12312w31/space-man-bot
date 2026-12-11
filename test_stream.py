"""Check the phone stream decoder without a phone.

Takes an HEVC .mp4 (length-prefixed NALs + hvcC, the same layout the phone's
screen server sends), wraps each frame the way /stream.bin does, feeds it
through StreamDecoder in small random chunks, and runs the vision code on the
decoded frames.

    python test_stream.py <hevc.mp4>
"""
import base64
import json
import random
import sys

import av

import vision
from phone import StreamDecoder


def main() -> None:
    src = av.open(sys.argv[1])
    vs = src.streams.video[0]
    hvcc = bytes(vs.codec_context.extradata)

    msgs = bytearray()
    cfg = json.dumps({"codec": "hvc1", "description": base64.b64encode(hvcc).decode()}).encode()
    msgs += (len(cfg) + 1).to_bytes(4, "big") + b"\x03" + cfg
    n_pk = 0
    for pk in src.demux(vs):
        if pk.size == 0:
            continue
        data = bytes(pk)
        t = b"\x00" if pk.is_keyframe else b"\x01"
        msgs += (len(data) + 1).to_bytes(4, "big") + t + data
        n_pk += 1

    decoded = []
    boards = []

    def on_frame(img):
        img = img.to_ndarray(format="bgr24")
        decoded.append(img.shape)
        if len(decoded) % 30 == 0:
            boards.append(vision.analyse(img))

    dec = StreamDecoder(on_frame)
    pos = 0
    rnd = random.Random(1)
    while pos < len(msgs):
        n = rnd.randint(500, 70000)
        dec.feed(bytes(msgs[pos:pos + n]))
        pos += n

    print(f"packets sent: {n_pk}, frames decoded: {len(decoded)}, size: {decoded[0] if decoded else None}")
    settled = [b for b in boards if b.ceiling_up and b.astro_col is not None]
    print(f"boards analysed: {len(boards)}, with ceiling+astronaut found: {len(settled)}")


if __name__ == "__main__":
    main()

