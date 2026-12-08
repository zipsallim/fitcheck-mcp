import unittest
from unittest.mock import patch
import lookup

class TestLookup(unittest.TestCase):
    def test_reject_arbitrary_url(self):
        for bad in ['https://example.com','../1','2135?x=1','1234567']:
            with self.assertRaises(ValueError): lookup.part_id(bad)
    def test_offline(self):
        with patch.dict('os.environ',{'FITCHECK_LIVE_LOOKUP':'0'}):
            with patch.object(lookup,'fetch',side_effect=AssertionError('unexpected network')):
                self.assertEqual(lookup.lookup('2130')['continuous_a_per_channel'],1.2)
                self.assertIsNone(lookup.quote('2130',2)['unit_price_usd'])
                self.assertEqual(lookup.lookup('999999')['status'],'unavailable')
    def test_screen(self):
        r=lookup.search_drivers(6,.8,1.6,4)['candidates']
        self.assertNotIn('2135',[p['part_number'] for p in r])
        self.assertEqual(next(p for p in r if p['part_number']=='2130')['boards_needed'],2)
        self.assertEqual(next(p for p in r if p['part_number']=='2990')['current_screen'],'within_continuous_rating')
    def test_parse(self):
        html='<h1>DRV8833</h1><p>Pololu item #: 2130</p><table><tr><th>Price break</th><th>Unit price (US$)</th></tr><tr><td>1</td><td>10.95</td></tr></table><table><tr><td>Continuous output current per channel:</td><td>1.2 A<sup>2</sup></td></tr></table>'
        r=lookup.parse_page(html,'2130'); self.assertEqual(r['price_tiers_usd'][0]['unit_price_usd'],10.95); self.assertEqual(r['specifications']['Continuous output current per channel'],'1.2 A')
        with self.assertRaises(ValueError): lookup.parse_page(html,'2135')
    def test_robots_fail_closed(self):
        with patch.dict('os.environ',{'FITCHECK_LIVE_LOOKUP':'1'}), patch.object(lookup,'fetch',side_effect=RuntimeError):
            lookup.CACHE.clear(); self.assertEqual(lookup.lookup('2130')['status'],'snapshot')

if __name__=='__main__': unittest.main()
