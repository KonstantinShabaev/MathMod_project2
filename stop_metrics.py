"""Task 4: waiting for any route on a common directed next-stop segment."""
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class WaitMetrics:
    mean_wait_min: float | None
    probability_over_10: float
    coverage: float

def wait_metrics(times, start, end, threshold=600):
    """Seconds from service-day midnight; uniform arrival in [start,end).
    No subsequent departure within the service day means infinite wait.
    Mean is None if some arrivals have no subsequent departure; risk includes them.
    """
    if not all(isfinite(x) for x in (start,end,threshold)) or end <= start or threshold < 0:
        raise ValueError('Invalid window or threshold')
    ts=sorted(set(times)); left=start; integral=long=0.0
    for t in ts[bisect_right(ts,start):]:
        right=min(t,end)
        integral+=(right-left)*((t-left)+(t-right))/2
        long+=max(0,min(right,t-threshold)-left)
        left=right
        if left==end: break
    duration=end-start
    uncovered=end-left
    return WaitMetrics(None if uncovered else integral/duration/60,
                       (long+uncovered)/duration, (left-start)/duration)

def corridor_events(feed, day, scope=None):
    """(boarding stop_id, immediate next stop_id) -> [(departure seconds, route_id)].
    Uses active trips of CleanFeed, no frequency expansion. Same platform, not name.
    Excludes terminal departures and missing/invalid stop IDs; fallback arrival like Feed.
    """
    result=defaultdict(list)
    if feed.expand_frequencies: raise ValueError('Expected CleanFeed with frequencies ignored')
    for tid in feed.active_trips(day):
        route=feed.trips[tid]['route_id']; rows=feed.stop_times[tid]
        for a,b in zip(rows,rows[1:]):
            if a.stop_id==b.stop_id or a.stop_id not in feed.stops or b.stop_id not in feed.stops: continue
            if scope is not None and a.stop_id not in scope: continue
            t=a.dep if a.dep is not None else a.arr
            if t is not None: result[a.stop_id,b.stop_id].append((t,route))
    return dict(result)

def describe(events, start, end):
    inside=[(t,r) for t,r in events if start<=t<end]
    m=wait_metrics((t for t,r in events),start,end)
    return dict(mean_wait_min=m.mean_wait_min,probability_over_10=m.probability_over_10,
                coverage=m.coverage, departures=len(inside), unique_times=len({t for t,r in inside}),
                route_count=len({r for t,r in inside}), route_ids=';'.join(sorted({r for t,r in inside})))
