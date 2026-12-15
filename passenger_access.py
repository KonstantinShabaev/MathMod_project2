"""Passenger access supplement; preserves the team's CleanFeed and raw archive."""
import csv,re
from collections import Counter,defaultdict


def name_limits(name):
    n=name.casefold().replace('ё','е').strip()
    both=bool(re.search(r'посадки\s*(?:и|/)\s*высадки\s+нет|без\s+посадки\s*(?:и|/)\s*высадки',n))
    pickup=both or bool(re.search(r'посадки\s+нет|без\s+посадки|(?:[,\-–(]\s*)(?:только\s+)?высадка\s*\)?$',n))
    drop=both or bool(re.search(r'высадки\s+нет|без\s+высадки|(?:[,\-–(]\s*)(?:только\s+)?посадка\s*\)?$',n))
    return pickup,drop


def regular(value):
    return (value or '').strip() in ('','0')


def read_access(feed):
    """Sparse sets keyed by trip, sequence, stop ID; any conflicting prohibition wins."""
    pickup=set(); drop=set(); stats=Counter()
    with feed._open('stop_times.txt') as f:
        reader=csv.DictReader(f); cols=set(reader.fieldnames or [])
        for field in ('pickup_type','drop_off_type'):
            stats[field+'_present']=int(field in cols)
        for row in reader:
            stats['raw_rows']+=1
            for field,target in [('pickup_type',pickup),('drop_off_type',drop)]:
                value=(row.get(field) or '').strip()
                label=value if value in ('0','1','2','3') else 'blank' if not value else 'invalid'
                stats[field+'_'+label]+=1
                if not regular(value): target.add((row['trip_id'],int(row['stop_sequence']),row['stop_id']))
    return pickup,drop,stats


def event_sets(feed,day,access,scope=None):
    """Return unfiltered and allowed events plus per-origin audit; same cleaning as v2."""
    if feed.expand_frequencies: raise ValueError('Expected CleanFeed, no frequency expansion')
    pickup,drop,_=access
    labels={s:name_limits(r.get('stop_name','')) for s,r in feed.stops.items()}
    nonplatform={s for s,r in feed.stops.items() if (r.get('location_type') or '0').strip()!='0'}
    raw=defaultdict(list); allowed=defaultdict(list); audit=defaultdict(Counter)
    for tid in feed.active_trips(day):
        route=feed.trips[tid]['route_id']; rows=feed.stop_times[tid]
        for a,b in zip(rows,rows[1:]):
            s,v=a.stop_id,b.stop_id
            if s==v or s not in feed.stops or v not in feed.stops or (scope is not None and s not in scope): continue
            t=a.dep if a.dep is not None else a.arr
            if t is None: continue
            raw[s,v].append((t,route)); counts=audit[s]; counts['raw_events']+=1
            reasons=[]
            if labels[s][0]: reasons.append('name_pickup')
            if labels[v][1]: reasons.append('name_dropoff')
            if (tid,a.seq,s) in pickup: reasons.append('field_pickup')
            if (tid,b.seq,v) in drop: reasons.append('field_dropoff')
            if s in nonplatform or v in nonplatform: reasons.append('nonplatform')
            if reasons:
                counts['excluded_events']+=1; counts.update(reasons)
            else:
                allowed[s,v].append((t,route)); counts['allowed_events']+=1
    return dict(raw),dict(allowed),dict(audit)
