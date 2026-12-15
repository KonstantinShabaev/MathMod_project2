import unittest
from stop_metrics import wait_metrics, corridor_events, describe
from types import SimpleNamespace
from gtfs_tools import StopTime

# A priori values in minutes; 60 is the next departure at the window boundary.
CASES=[('regular',[0,10,20,30,40,50,60],0,60,5,0,1),
       ('pairs',[0,1,20,21,40,41,60],0,60,9.05,.45,1),
       ('long_gap',[0,5,10,15,20,50,60],0,60,1100/120,1/3,1),
       ('simultaneous',[0,0,20,20,40,40,60],0,60,10,.5,1),
       ('empty',[],0,10,None,1,0),('single',[10],0,10,5,0,1),
       ('after_window',[15],0,10,10,.5,1),('uncovered',[5],0,10,None,.5,.5),
       ('after_midnight',[1430,1440,1450],1430,1450,5,0,1)]
class TestStopMetrics(unittest.TestCase):
    def test_schedules(self):
        for name,ts,a,b,mean,risk,cov in CASES:
            with self.subTest(name=name):
                m=wait_metrics([t*60 for t in ts],a*60,b*60)
                if mean is None: self.assertIsNone(m.mean_wait_min)
                else: self.assertAlmostEqual(m.mean_wait_min,mean)
                self.assertAlmostEqual(m.probability_over_10,risk)
                self.assertAlmostEqual(m.coverage,cov)
    def test_invalid(self):
        with self.assertRaises(ValueError): wait_metrics([],10,10)
    def test_useful_departure_and_duplicate(self):
        base=wait_metrics([1200],0,1200)
        self.assertEqual(base,wait_metrics([1200,1200],0,1200))
        improved=wait_metrics([600,1200],0,1200)
        self.assertLess(improved.mean_wait_min,base.mean_wait_min)
        self.assertLess(improved.probability_over_10,base.probability_over_10)
    def test_corridors(self):
        def rows(target,t): return [StopTime('A',1,t,t),StopTime(target,2,t+60,t+60)]
        feed=SimpleNamespace(expand_frequencies=False,stops={s:{} for s in 'ABC'},
             trips={str(i):{'route_id':str(i)} for i in range(3)},
             stop_times={'0':rows('B',0),'1':rows('B',600),'2':rows('C',300)},active_trips=lambda d:['0','1','2'])
        e=corridor_events(feed,None)
        self.assertEqual(e,{('A','B'):[(0,'0'),(600,'1')],('A','C'):[(300,'2')]})
        self.assertEqual(describe(e['A','B'],0,1200)['route_count'],2)
        self.assertEqual(corridor_events(feed,None,{'B'}),{})

class TestExhaustiveTask4(unittest.TestCase):
    def test_platform_aggregation_and_missing(self):
        from task4_stops import all_results, DATES, WINDOWS, summarize
        from types import SimpleNamespace
        a,b=WINDOWS[0][1:]; ts=list(range(a,b+1,600))
        st=lambda s:dict(stop_name=s,stop_lat='59.9',stop_lon='30.3')
        f=SimpleNamespace(stops={s:st(s) for s in 'ABCD'},route_name=lambda r:r)
        ds={'A':'Центральный','D':'Центральный'}
        events={DATES[0]:{('A','B'):[(t,'r1') for t in ts],('A','C'):[(t,'r2') for t in range(a,b+1,1200)]},DATES[1]:{('A','B'):[(t,'r1') for t in ts]}}
        rows,p,c=all_results(f,events,ds)
        def get(day,s): return next(r for r in p if r['date']==day and r['window']==WINDOWS[0][0] and r['stop_id']==s)
        self.assertEqual(len(rows),8); self.assertEqual(len(p),8)
        self.assertAlmostEqual(get(DATES[0],'A')['mean_wait_min'],7.5)
        self.assertAlmostEqual(get(DATES[0],'A')['probability_over_10'],.25)
        self.assertIsNone(get(DATES[1],'A')['mean_wait_min']); self.assertAlmostEqual(get(DATES[1],'A')['probability_over_10'],.5)
        self.assertIsNone(get(DATES[0],'D')['probability_over_10']); self.assertEqual(get(DATES[0],'D')['status'],'no_outgoing_corridor_both_days')
        r=next(r for r in summarize(p) if r['district']=='Центральный' and r['date']==DATES[1] and r['window']==WINDOWS[0][0]); self.assertEqual(r['platforms_total'],2); self.assertEqual(r['platforms_no_corridors'],1); self.assertEqual(r['unbounded_wait_platforms'],1); self.assertAlmostEqual(r['risk_mean'],.5)
    def test_illustrations_distinct_and_ranked(self):
        from task4_stops import select_examples, QUOTAS, PERIODS
        from network_graphs import distance_m
        rows=[]
        for j,d in enumerate(QUOTAS):
            for i in range(5):
                for day,w,_,_ in PERIODS:
                    rows.append(dict(stop_id=f'{j}-{i}',next_stop_id='V',date=day,window=w,district=d,lat=59.6+j*.1+i*.002,lon=30.3,departures=(i+1)*4,route_ids='a;b'))
        out=select_examples(rows); self.assertEqual(len(out),8)
        for i,s in enumerate(out):
            for t in out[:i]: self.assertGreaterEqual(distance_m((s['lat'],s['lon']),(t['lat'],t['lon'])),100)
        for d in QUOTAS:
            vals=[r['volume'] for r in out if r['district']==d]; self.assertEqual(vals,sorted(vals))
    def test_quantile(self):
        from task4_stops import quantile
        self.assertIsNone(quantile([], .9)); self.assertEqual(quantile([1,3],.5),2); self.assertEqual(quantile([1],.9),1)

if __name__=='__main__': unittest.main()
