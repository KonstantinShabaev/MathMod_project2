import unittest
from bonus_network import network_rows
from task4_stops import DATES,WINDOWS
class TestNetworkBonus(unittest.TestCase):
    def test_fixed_denominator(self):
        a,b=WINDOWS[0][1:]; ts=list(range(a,b+1,600)); good=[(t,'r') for t in ts]
        events={DATES[0]:{('a','b'):good},DATES[1]:{('c','d'):good}}
        stops={s:{'stop_lat':'59.9','stop_lon':'30.3'} for s in 'abcd'}
        rows,summary=network_rows(events,stops)
        for d in DATES:
            r=next(r for r in summary if r['date']==d and r['window']==WINDOWS[0][0] and r['scope']=='all_feed')
            self.assertEqual(r['corridors'],2); self.assertEqual(r['active_corridors'],1); self.assertAlmostEqual(r['timely_share'],.5)
    def test_empty(self):
        with self.assertRaises(ValueError): network_rows({d:{} for d in DATES},{})
if __name__=='__main__': unittest.main()
