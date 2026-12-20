"""Causal proof that the fresh process exited startup ZUPT before motion."""
import re
from scripts.evaluate_saved_map_relocalization import nearest


def stamp(row):
    return int(row['timestamp_ns'])


def cutoff_from_log(log):
    hits=re.findall(r'\[SHIELD-ZUPT\] bootstrap closed at (\d+\.\d+)',log)
    return round(float(hits[0])*1e9) if len(hits)==1 else None


def ready(cutoff,maps,fresh,now):
    if cutoff is None or now is None or now-cutoff<3_000_000_000 or not fresh: return False
    pairs={stamp(m) for m in maps if m['frame_id']=='map' and cutoff<=stamp(m)<now and stamp(m)<=stamp(fresh[-1])-100_000_000 and nearest(fresh,stamp(m)) is not None}
    return len(pairs)>=3 and max(pairs)-min(pairs)>=1_000_000_000
