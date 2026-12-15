import unittest,io
from types import SimpleNamespace
from gtfs_tools import StopTime
from passenger_access import name_limits,read_access,event_sets,regular
from task4_diagnostics import ranks,spearman,sensitivity

class TestAccess(unittest.TestCase):
    def test_names(self):
        for n in ('Парк (посадки и высадки нет)','Сенная (посадки/высадки нет)'):
            self.assertEqual(name_limits(n),(True,True))
        self.assertEqual(name_limits('Ул., ВЫСАДКА'),(True,False))
        self.assertEqual(name_limits('Ул., ПОСАДКА'),(False,True))
        self.assertEqual(name_limits('Ул. (посадки нет)'),(True,False))
        self.assertEqual(name_limits('Трамвайный парк'),(False,False))
    def test_codes(self):
        for v in ('','0',None): self.assertTrue(regular(v))
        for v in ('1','2','3','7'): self.assertFalse(regular(v))
    def test_raw_access(self):
        text='trip_id,stop_sequence,stop_id,pickup_type,drop_off_type\nt,1,a,1,0\nt,2,b,0,3\nt,3,a,,\n'
        p,d,c=read_access(SimpleNamespace(_open=lambda _:io.StringIO(text)))
        self.assertEqual(p,{('t',1,'a')}); self.assertEqual(d,{('t',2,'b')}); self.assertEqual(c['raw_rows'],3)
    def test_missing_fields(self):
        p,d,c=read_access(SimpleNamespace(_open=lambda _:io.StringIO('trip_id,stop_sequence,stop_id\nt,1,a\n')))
        self.assertFalse(p or d); self.assertEqual(c['pickup_type_present'],0)
    def test_event_filter(self):
        stops={s:{'stop_name':s} for s in 'abc'}; stops['c']['stop_name']='c, ВЫСАДКА'
        f=SimpleNamespace(expand_frequencies=False,stops=stops,trips={'t':{'route_id':'r'},'u':{'route_id':'r'}},active_trips=lambda d:['t','u'],stop_times={'t':[StopTime('a',1,0,0),StopTime('b',2,60,60),StopTime('c',3,120,120),StopTime('a',4,180,180)],'u':[StopTime('a',1,10,10),StopTime('b',2,70,70)]})
        raw,allowed,audit=event_sets(f,None,({('t',1,'a')},{('t',3,'c')},{}))
        self.assertEqual(raw['a','b'],[(0,'r'),(10,'r')]); self.assertEqual(allowed,{('a','b'):[(10,'r')]}); self.assertEqual(sum(r['excluded_events'] for r in audit.values()),3)
    def test_ranks(self):
        self.assertEqual(ranks([4,1,1,9]),[3,1.5,1.5,4]); self.assertAlmostEqual(spearman([1,2,3],[3,2,1]),-1); self.assertIsNone(spearman([1,1],[1,2]))
    def test_sensitivity(self):
        from task4_stops import PERIODS
        d,w,*_=PERIODS[0]; base=dict(date=d,window=w,district='Адмиралтейский',stop_id='a',corridor_count=1,departures=5,probability_over_10=.2)
        new=dict(base,departures=3,probability_over_10=.4)
        row=sensitivity([base],[new])[0]; self.assertAlmostEqual(row['common_delta_pp'],20)
