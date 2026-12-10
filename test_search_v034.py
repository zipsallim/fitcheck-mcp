import os, unittest
from unittest.mock import patch
from test_final import s, ENV
from test_kr import response

class SearchV034Tests(unittest.TestCase):
    def setUp(self): s.COUNTS.clear(); s.SOURCE_CACHE.clear()
    def test_wrong_spec_results_do_not_stop(self):
        wrong=[{'url':'https://www.devicemart.co.kr/goods/view?no=11','title':'M3x30 볼트'}, {'url':'https://www.eleparts.co.kr/p/12','title':'M3x50 볼트'}, {'url':'https://kr.misumi-ec.com/vona2/detail/123456789','title':'M3 너트'}]
        right=[{'url':'https://www.speedmall.co.kr/product/AZ2Q9','title':'M3*L35mm 육각렌치볼트'}, {'url':'https://www.boltkorea.co.kr/view.html?code=274','title':'M3 X 35 DIN 912 렌치볼트'}, {'url':'https://kr.misumi-ec.com/vona2/detail/221300250544?HissuCode=KN-251-M3-35-NK','title':'육각렌치볼트 KN-251-M3-35-NK'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response(wrong),response(right)]) as m:
            r=s.search_web_parts('bolt',market='kr',diameter_mm=3,length_mm=35,bolt_head='socket'); self.assertEqual(m.call_count,2); self.assertEqual(r['spec_hint_hits'],3); self.assertTrue(all(x['spec_match_hint']=='title_match' for x in r['results'][:3])); self.assertIn('speedmall.co.kr',m.call_args_list[0].kwargs['json']['include_domains']); self.assertNotIn('modelsale.com',m.call_args_list[0].kwargs['json']['include_domains']); self.assertNotEqual(r['attempts'][0]['query'],r['attempts'][1]['query'])
    def test_retry_same_provider_if_exa_disabled(self):
        with patch.dict(os.environ,{**ENV,'FITCHECK_EXA_ENABLED':'0'}),patch.object(s.httpx,'post',return_value=response([])) as m:
            r=s.search_web_parts('bolt',market='kr',diameter_mm=3,length_mm=35,bolt_head='socket'); self.assertEqual(m.call_count,2); self.assertEqual(r['spec_hint_hits'],0); self.assertNotEqual(m.call_args_list[0].kwargs['json']['query'],m.call_args_list[1].kwargs['json']['query'])
    def test_head_and_length_hints(self):
        for title in ('M3x30 육각렌치볼트','M3x350 육각렌치볼트','M3x35 접시머리 렌치볼트','M3x35 둥근머리 렌치볼트','M30x35 육각렌치볼트','M3x35 너트'):
            self.assertEqual(s._spec_hint({'title':title,'content':''},'bolt',3,35,0,'socket',0,0,0,0),'unconfirmed')
    def test_motor_range_query(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':'https://www.devicemart.co.kr/goods/view?no=12','title':'6V DC 기어드 모터 150rpm'}])) as m:
            r=s.search_web_parts('geared_motor',market='kr',voltage_v=6,rpm_min=100,rpm_max=200,purpose='price',mode='tavily'); self.assertIn('100~200rpm',m.call_args.kwargs['json']['query']); self.assertEqual(r['spec_hint_hits'],1); self.assertNotIn('boltkorea.co.kr',m.call_args.kwargs['json']['include_domains'])
    def test_partial_extraction_fallback(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'; sid=s._remember_source(u)
        with patch.dict(os.environ,{**ENV,'FITCHECK_ADVANCED_EXTRACT_ENABLED':'0'}),patch.object(s.httpx,'post',side_effect=[response([{'url':u,'raw_content':'메뉴 상품명 로그인 고객센터'}]),response([{'url':u,'text':'판매가 17,490원\n최소 주문 1개\n배송비 2,700원'}])]) as m:
            r=s.read_source_evidence(sid,purpose='commerce'); self.assertEqual(m.call_count,2);self.assertEqual(r['provider'],'exa');self.assertEqual(r['status'],'source_text_retrieved');self.assertEqual(r['attempts'][0]['status'],'partial_evidence')
    def test_partial_never_claims_complete(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'; sid=s._remember_source(u)
        with patch.dict(os.environ,{**ENV,'FITCHECK_ADVANCED_EXTRACT_ENABLED':'0'}),patch.object(s.httpx,'post',return_value=response([{'url':u,'raw_content':'메뉴 배송비 2700원'}])):
            r=s.read_source_evidence(sid,purpose='commerce');self.assertEqual(r['status'],'source_text_partial');self.assertFalse(r['coverage']['numeric_price_hint'])
    def test_advanced_opt_in(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'; sid=s._remember_source(u)
        with patch.dict(os.environ,{**ENV,'FITCHECK_ADVANCED_EXTRACT_ENABLED':'1'}),patch.object(s.httpx,'post',side_effect=[response([{'url':u,'raw_content':'메뉴'}]),response([{'url':u,'text':'상품명'}]),response([{'url':u,'raw_content':'판매가 300원\n최소 주문 1개\n배송비 2700원'}])]) as m:
            r=s.read_source_evidence(sid,purpose='commerce');self.assertEqual(m.call_count,3);self.assertEqual(m.call_args.kwargs['json']['extract_depth'],'advanced');self.assertEqual(r['status'],'source_text_retrieved')
    def test_excerpts_late_numeric_price_first(self):
        text='\n'.join(f'가격 메뉴 {i} 안내' for i in range(30))+'\n판매가 17,490원\n배송비 2,700원'
        self.assertIn('17,490원',s._evidence_excerpts(text)['price'][0]['text'])
    def test_new_domains_public_selectors_only(self):
        good=['https://www.boltkorea.co.kr/view.html?code=274','https://www.ebearing.co.kr/goods/goods_view.php?goodsNo=1000076466','https://www.speedmall.co.kr/product/AZ2Q9','https://kr.misumi-ec.com/vona2/detail/221300250544/?list=PageSearchResult']
        for u in good: self.assertIsNotNone(s._remember_source(u),u)
        bad=['https://www.boltkorea.co.kr/view.html?code=274&token=abc','https://www.ebearing.co.kr/goods/goods_view.php?goodsNo=abc','https://evil.speedmall.co.kr/product/AZ2Q9','https://www.speedmall.co.kr/product/AZ2Q9?token=abc','https://www.boltkorea.co.kr/view.html','https://www.ebearing.co.kr/member/login']
        for u in bad:self.assertIsNone(s._remember_source(u),u)
    def test_dedup_improved_snippet(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response([{'url':u,'title':'렌치볼트'}]),response([{'url':u,'title':'M3x35 육각렌치볼트'}]),response([])]):
            r=s.search_web_parts('bolt',market='kr',diameter_mm=3,length_mm=35,bolt_head='socket');self.assertEqual(len(r['results']),1); self.assertEqual(r['spec_hint_hits'],1)
    def test_discovered_model_source_proof(self):
        u='https://www.devicemart.co.kr/goods/view?no=1321190'
        sid=s._remember_source(u,'DFRobot FIT0491 DC Gear Motor')
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])) as m:
            denied=s.search_web_parts('geared_motor',manufacturer='dfrobot',public_part_number='PRIVATE123',public_model_source_id=sid,market='kr',mode='tavily')
            self.assertEqual(denied['status'],'invalid_public_model'); self.assertEqual(m.call_count,0)
            ok=s.search_web_parts('geared_motor',manufacturer='dfrobot',public_part_number='FIT0491',public_model_source_id=sid,market='kr',mode='tavily')
            self.assertEqual(m.call_count,1);self.assertIn('FIT0491',m.call_args.kwargs['json']['query'])
if __name__=='__main__':unittest.main()
