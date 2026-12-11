"""How many frames does the decoder hold back? (packets in vs frames out)"""
import time

import phone

stats = {"in": 0, "out": 0, "lags": []}
orig_message = phone.StreamDecoder._message


def counting_message(self, mtype, data):
    if mtype in (0, 1, 2):
        stats["in"] += 1
    before = stats["out"]
    orig_message(self, mtype, data)
    stats["lags"].append(stats["in"] - stats["out"])


orig_store = phone.Phone._store


def counting_store(self, img):
    stats["out"] += 1
    orig_store(self, img)


phone.StreamDecoder._message = counting_message
phone.Phone._store = counting_store

p = phone.Phone(log=print)
p.start_stream()
time.sleep(8)
p.stop()
lags = stats["lags"][-50:]
print(f"packets in {stats['in']}, frames out {stats['out']}, frames held back (recent): min {min(lags)} max {max(lags)}")
