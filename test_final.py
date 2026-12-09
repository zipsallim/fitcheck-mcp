"""Offline unit tests. If MCP SDK unavailable, stub only decorator/registration; network always mocked."""
import os, sys, types, unittest, json
from unittest.mock import patch, Mock
try:
    import mcp.server.fastmcp
except ImportError:
    class FastMCP:
        def __init__(self,*args,**kwargs): pass
        def tool(self): return lambda f:f
    for n in ('mcp','mcp.server','mcp.server.fastmcp'):
        sys.modules[n]=types.ModuleType(n)
    sys.modules['mcp.server.fastmcp'].FastMCP=FastMCP
import server as s
import lookup

ENV={'FITCHECK_WEB_ENABLED':'1','FITCHECK_EXTRACT_ENABLED':'1','FITCHECK_TAVILY_ENABLED':'1','FITCHECK_EXA_ENABLED':'1','FITCHECK_FIRECRAWL_ENABLED':'0','FITCHECK_SERPER_ENABLED':'0','TAVILY_API_KEY':'dummy','EXA_API_KEY':'dummy','FITCHECK_LIVE_LOOKUP':'0'}
class FinalTests(unittest.TestCase):
    def setUp(self):
        s.COUNTS.clear(); s.SOURCE_CACHE.clear()
    def test_disabled(self):
        with patch.dict(os.environ,{'FITCHECK_WEB_ENABLED':'0'}),patch.object(s.httpx,'post',side_effect=AssertionError):
            self.assertEqual(s.search_web_parts('bearing')['status'],'web_search_disabled')
            self.assertEqual(s.read_source_evidence('a'*24)['status'],'extraction_disabled')
    def test_private_model(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=AssertionError):
            self.assertEqual(s.search_web_parts('bearing',public_part_number='ABC123')['status'],'invalid_public_model')
            self.assertEqual(s.search_web_parts('bearing',public_part_number='https://example.org/1',public_model_confirmed=True)['status'],'invalid_public_model')
    def test_invalid_inputs(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=AssertionError):
            self.assertEqual(s.search_web_parts('bearing',diameter_mm=float('nan'))['status'],'invalid_input')
            self.assertEqual(s.search_web_parts('bearing',max_results=20)['status'],'invalid_input')
    def test_domain(self):
        for bad in ['http://skf.com/a','https://skf.com.evil.com/a','https://skf.com@evil.com/a','https://skf.com:444/a','https://evil.com/a']:
            self.assertIsNone(s._safe_url(bad,s.MECHANICAL))
        self.assertIsNotNone(s._safe_url('https://www.skf.com/product/a',s.MECHANICAL))
    def test_search_fallback_and_dedupe(self):
        r1=Mock();r1.raise_for_status.return_value=None;r1.json.return_value={'results':[{'url':'https://evil.com/a','title':'bad'},{'url':'https://www.skf.com/a','title':'A','content':'text'}]}
        r2=Mock();r2.raise_for_status.return_value=None;r2.json.return_value={'results':[{'url':'https://www.skf.com/a','title':'duplicate'},{'url':'https://www.nsk.com/b','title':'B','highlights':['text']}]}
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[r1,r2]) as m:
            r=s.search_web_parts('bearing',diameter_mm=8,mode='compare',max_results=5)
            self.assertEqual(r['status'],'web_search_completed');self.assertEqual(len(r['results']),2);self.assertEqual(m.call_count,2)
            self.assertTrue(all(x['source_id'] for x in r['results']))
            self.assertNotIn('dummy',str(r)); self.assertIn('8mm diameter',m.call_args_list[0].kwargs['json']['query'])
    def test_extract_id_only(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=AssertionError):
            self.assertEqual(s.read_source_evidence('https://www.skf.com/a')['status'],'invalid_source_id')
            self.assertEqual(s.read_source_evidence('a'*24)['status'],'source_expired_or_missing')
            self.assertIsNone(s._remember_source('https://www.skf.com/a?token=abc'))
    def test_extract_success(self):
        u='https://www.skf.com/a';sid=s._remember_source(u)
        r=Mock();r.raise_for_status.return_value=None;r.json.return_value={'results':[{'url':u,'raw_content':'rating 12 N'}]}
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=r) as m:
            d=s.read_source_evidence(sid,'tavily');self.assertEqual(d['status'],'source_text_retrieved');self.assertEqual(d['text'],'rating 12 N');self.assertEqual(m.call_args.kwargs['json']['urls'],[u])
    def test_extract_mismatch(self):
        sid=s._remember_source('https://www.skf.com/a');r=Mock();r.raise_for_status.return_value=None;r.json.return_value={'results':[{'url':'https://evil.com/x','raw_content':'x'}]}
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=r):
            self.assertEqual(s.read_source_evidence(sid,'tavily')['status'],'source_unavailable')
    def test_bolt(self):
        r=s._verify_engineering('bolt_stack',{'L_min':25,'S_max':26.3,'e':1});self.assertEqual(r['status'],'fail');self.assertEqual(r['values']['margin'],'-2.3')
    def test_clearance(self):
        r=s._verify_engineering('clearance',dict(H_min=5,H_max=5.04,S_min=5.02,S_max=5.06,C_req_min=0.01,C_req_max=0.1));self.assertEqual(r['status'],'fail');self.assertEqual(r['values']['C_min'],'-0.06')
    def test_gear(self):
        self.assertEqual(s._verify_engineering('gear_ratio',dict(rpm_in=12000,ratio=75))['values']['rpm_out'],'160')
        self.assertEqual(s._verify_engineering('gear_ratio',dict(rpm_in=12000,ratio=0))['status'],'invalid_or_missing_input')
    def test_current(self):
        d=dict(required_cont=.8,required_peak=1.6,rated_cont=1.2,rated_peak=1.5);self.assertEqual(s._verify_engineering('driver_current',d)['status'],'fail')
        d['rated_peak']=2;self.assertEqual(s._verify_engineering('driver_current',d)['status'],'hold_peak_conditions')
        d['rated_cont']=1.7;self.assertEqual(s._verify_engineering('driver_current',d)['status'],'pass')
    def test_purchase(self):
        r=s._verify_engineering('purchase',dict(needed=26,owned=2,pack_size=10,min_packs=1,unit_price_per_pack=3,budget=10));self.assertEqual(r['values']['packs'],3);self.assertEqual(r['values']['surplus'],6);self.assertEqual(r['values']['subtotal'],'9');self.assertNotIn('total',r['values'])
        self.assertEqual(s._verify_engineering('purchase',dict(needed=1,owned=1,pack_size=10,min_packs=2,unit_price_per_pack=3))['values']['packs'],0)
    def test_bearing(self):
        r=s._verify_engineering('bearing_life',dict(C=3000,P=1000,rpm=1000,kind='ball'));self.assertEqual(r['values']['L10_hours'],'450')
    def test_power(self):
        self.assertEqual(s._verify_engineering('power_supply',dict(voltage_min=9,voltage_max=12.6,driver_min=0,driver_max=11))['status'],'fail')
    def test_missing_nan(self):
        self.assertEqual(s._verify_engineering('bolt_stack',dict(L_min=25,S_max=1))['status'],'invalid_or_missing_input')
        self.assertEqual(s._verify_engineering('bolt_stack',dict(L_min='NaN',S_max=1,e=1))['status'],'invalid_or_missing_input')
    def test_price_tiers(self):
        with patch.dict(os.environ,{'FITCHECK_LIVE_LOOKUP':'0'}):
            r=lookup.quote('2990',6);self.assertEqual(r['snapshot_unit_price_usd'],5.47);self.assertEqual(r['snapshot_subtotal_usd'],'32.82');self.assertIsNone(r['unit_price_usd'])
            self.assertEqual(lookup.lookup('1101')['theoretical_stall_current_a'],1.6)
    def test_cap(self):
        with patch.dict(s.CAPS,{'tavily':1}):
            self.assertTrue(s._reserve('tavily'));self.assertFalse(s._reserve('tavily'))
    def test_public_bolt(self):
        r=s.verify_engineering('bolt_stack',json.dumps(dict(L_min=25,S_max=26.3,e=1)))
        self.assertEqual(r['values']['margin'],'-2.3')
    def test_public_bearing(self):
        r=s.verify_engineering('bearing_life',json.dumps(dict(C=3000,P=1000,rpm=1000,kind='ball')))
        self.assertEqual(r['values']['L10_hours'],'450')
    def test_public_invalid_format(self):
        self.assertEqual(s.verify_engineering('bolt_stack',{})['status'],'invalid_or_missing_input')
        self.assertEqual(s.verify_engineering('bolt_stack','not json')['reason'],'invalid JSON string')
        self.assertEqual(s.verify_engineering('bolt_stack','{}')['missing_fields'],['L_min','S_max','e'])
        self.assertEqual(s.verify_engineering('bearing_life','{"C":3000,"P":1000,"rpm":1000,"kind":"ball","extra":1}')['reason'],'unknown field; use exact keys')
    def test_bearing_dimensions(self):
        r=Mock();r.raise_for_status.return_value=None;r.json.return_value={'results':[]}
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=r) as m:
            result=s.search_web_parts('bearing',inner_diameter_mm=8,outer_diameter_mm=22,bearing_width_mm=7,mode='tavily')
            q=m.call_args.kwargs['json']['query']
            for fragment in ['8mm inner diameter','22mm outer diameter','7mm bearing width']:
                self.assertIn(fragment,q)
            self.assertEqual(result['query'],q)
            self.assertEqual(s.search_web_parts('bearing',inner_diameter_mm=22,outer_diameter_mm=8)['status'],'invalid_input')
if __name__=='__main__': unittest.main()
