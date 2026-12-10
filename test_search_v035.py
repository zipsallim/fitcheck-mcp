import os,json,unittest
from unittest.mock import patch
from test_final import s,ENV
from test_kr import response

class V035Tests(unittest.TestCase):
    def setUp(self): s.COUNTS.clear();s.SOURCE_CACHE.clear()
    def bearing(self,**kwargs):
        return s.search_web_parts('bearing',market='kr',purpose='price',inner_diameter_mm=8,outer_diameter_mm=22,bearing_width_mm=7,bearing_seal='double_rubber',**kwargs)
    def test_known_size_retries_and_ranks(self):
        wrong=[{'url':'https://www.devicemart.co.kr/goods/view?no=11','title':'608ZZ 8x22x7'}]
        right=[{'url':'https://www.devicemart.co.kr/goods/view?no=22','title':'608-2RS'}, {'url':'https://www.ebearing.co.kr/goods/goods_view.php?goodsNo=123','title':'608DDU'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response(wrong),response(right),response([])]) as m:
            r=self.bearing(); self.assertEqual(m.call_count,3);self.assertIn('608-2RS',r['query']); self.assertIn('608DDU',r['attempts'][-1]['query']);self.assertEqual(r['spec_hint_hits'],2); self.assertEqual(r['results'][0]['spec_match_hint'],'title_match');self.assertEqual(r['results'][-1]['spec_match_hint'],'unconfirmed')
    def test_unknown_size_no_fake_model(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])):
            r=s.search_web_parts('bearing',market='kr',inner_diameter_mm=7,outer_diameter_mm=19,bearing_width_mm=6,bearing_seal='double_rubber',mode='tavily')
            self.assertIn('7x19x6',r['query']);self.assertIn('고무',r['query']);self.assertNotIn('608',r['query'])
    def test_private_confirmation_not_bypassed(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=AssertionError):
            self.assertEqual(self.bearing(public_part_number='PRIVATE123')['status'],'invalid_public_model')
    def test_compact_search(self):
        rows=[{'url':f'https://www.devicemart.co.kr/goods/view?no={i}','title':'608-2RS '+('긴 제목 '*45),'content':'긴 발췌 '*600} for i in range(1,11)]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response(rows)):
            r=self.bearing(mode='tavily',max_results=10);self.assertLessEqual(s._json_chars(r),5000);self.assertTrue(r['result_list_truncated']);self.assertTrue(all(x['source_id'] for x in r['results']))
    def test_compact_evidence_preserves_late_price(self):
        url='https://www.devicemart.co.kr/goods/view?no=22';sid=s._remember_source(url)
        body=('메뉴 안내\n'*1500)+'판매가 1,100원\n최소 주문 1개\n배송비 2,700원\n규격 8mm'
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':url,'raw_content':body}])):
            r=s.read_source_evidence(sid,'tavily',purpose='commerce');self.assertLessEqual(s._json_chars(r),5000);self.assertTrue(r['text_preview_truncated']);self.assertIn('1,100원',r['evidence_excerpts']['price'][0]['text']);self.assertGreater(r['evidence_excerpts']['price'][0]['offset'],6000)
    def test_clearance_optional_max(self):
        d=dict(H_min=5,H_max=5.04,S_min=4.96,S_max=4.98,C_req_min=.02)
        r=s.verify_engineering('clearance',json.dumps(d));self.assertEqual(r['status'],'pass');self.assertFalse(r['max_clearance_checked'])
        d['C_req_max']=.05;r=s.verify_engineering('clearance',json.dumps(d));self.assertEqual(r['status'],'fail');self.assertTrue(r['max_clearance_checked'])
    def test_clearance_min_still_required(self):
        r=s.verify_engineering('clearance',json.dumps(dict(H_min=5,H_max=5.04,S_min=4.96,S_max=4.98)))
        self.assertIn('C_req_min',r['missing_fields'])
    def test_failed_extraction_retains_id(self):
        url='https://www.devicemart.co.kr/goods/view?no=22';sid=s._remember_source(url)
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])):
            r=s.read_source_evidence(sid,'tavily');self.assertEqual(r['status'],'source_unavailable');self.assertEqual(r['source_id'],sid)
