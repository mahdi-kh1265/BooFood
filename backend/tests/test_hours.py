import unittest
from hours import opening,validate_schedule

class HoursTests(unittest.TestCase):
    def setUp(self):self.loc={'id':'synthetic','hours_checked_at':'2026-12-09'}
    def state(self,periods,day='2026-12-14',time='18:00',minutes=60,exceptions=None,loc=None):
        return opening(loc or self.loc,periods,exceptions or {},{'local_date':day,'local_time':time,'meal_minutes':minutes})
    def test_unknown_and_closed(self):
        self.assertEqual(self.state([],loc={'id':'synthetic','hours_checked_at':None}),'unknown')
        self.assertEqual(self.state([]),'closed')
    def test_full_meal_and_break(self):
        self.assertEqual(self.state([(17*60,20*60)]),'open')
        self.assertEqual(self.state([(17*60,18*60+30)]),'closed')
        self.assertEqual(self.state([(17*60,18*60+30),(18*60+31,22*60)]),'closed')
        self.assertEqual(self.state([(17*60,18*60+30),(18*60+30,22*60)]),'open')
    def test_week_boundary_and_overnight(self):
        periods=[(6*1440+22*60,10080),(0,2*60)]
        self.assertEqual(self.state(periods,'2026-12-13','23:30',120),'open')
        self.assertEqual(self.state(periods,'2026-12-13','23:30',180),'closed')
    def test_holiday_override(self):
        ex={('synthetic','2026-12-14'):{'closed':1,'intervals_json':None}}
        self.assertEqual(self.state([(0,10080)],exceptions=ex),'closed')
        ex={('synthetic','2026-12-14'):{'closed':0,'intervals_json':'[[1020,1200]]'}}
        self.assertEqual(self.state([],exceptions=ex),'open')
    def test_validation(self):
        for bad in [[[-1,100]],[[0,10081]],[[100,0]],[[0,True]]]:
            with self.assertRaises(ValueError):validate_schedule(bad)
