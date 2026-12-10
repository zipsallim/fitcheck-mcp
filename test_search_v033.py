import os, unittest
from unittest.mock import patch
from test_final import s, ENV
from test_kr import response

class SearchV033Tests(unittest.TestCase):
    def setUp(self): s.COUNTS.clear(); s.SOURCE_CACHE.clear()
    def test_wrong_models_do_not_stop_auto(self):
        wrong=[{'url':f'https://www.devicemart.co.kr/goods/view?no={n}','title':'Tamiya 72004'} for n in (11,12,13)]
        right=[{'url':'https://www.modelsale.com/mobile/poprec/detail.php?no=TA72005','title':'타미야 72005'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response(wrong),response(right)]) as m:
            r=s.search_web_parts('geared_motor',manufacturer='tamiya',public_part_number='72005',public_model_confirmed=True,market='kr',purpose='price')
            self.assertEqual(m.call_count,2); self.assertEqual(r['results'][0]['model_match_hint'],'title_or_url_match'); self.assertEqual(r['exact_model_title_or_url_hits'],1)
            self.assertIn('타미야',r['attempts'][0]['query']); self.assertEqual(r['attempts'][1]['query'],'tamiya "72005"'); self.assertEqual(r['attempts'][-1]['status'],'disabled')
            self.assertFalse(any('serper.dev' in c.args[0] for c in m.call_args_list))
    def test_exact_model_official_first(self):
        rows=[{'url':'https://pololu.com/product/74','title':'Tamiya 72005'}, {'url':'https://www.tamiya.com/english/products/72005/index.html','title':'72005 gearbox'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response(rows)) as m:
            r=s.search_web_parts('geared_motor',manufacturer='tamiya',public_part_number='72005',public_model_confirmed=True,purpose='specifications',voltage_v=4.5)
            self.assertEqual(m.call_count,1); self.assertEqual(r['results'][0]['domain_group'],'tamiya.com'); self.assertNotIn('4.5',r['query']); self.assertIn('elapsed_ms',r)
    def test_diversity(self):
        a=[{'url':f'https://www.devicemart.co.kr/goods/view?no={n}','title':'M3x35 bolt'} for n in (11,12,13)]
        b=[{'url':'https://www.icbanq.com/P12345','title':'M3x35 bolt'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response(a),response(b)]) as m:
            r=s.search_web_parts('bolt',market='kr',diameter_mm=3,length_mm=35,purpose='price'); self.assertEqual(m.call_count,2); self.assertEqual(len({x['domain_group'] for x in r['results']}),2)
    def test_single_exact_seller_early_stop(self):
        rows=[{'url':'https://www.devicemart.co.kr/goods/view?no=12','title':'Tamiya 72005'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response(rows)) as m:
            s.search_web_parts('geared_motor',manufacturer='tamiya',public_part_number='72005',public_model_confirmed=True,market='kr',seller='devicemart'); self.assertEqual(m.call_count,1)
    def test_public_option_allowlist(self):
        for u in ['https://kr.misumi-ec.com/vona2/detail/221000236253?HissuCode=SNSS-M3X35-FT','https://www.modelsale.com/modelsale/poprec/detail.php?idx1=1&idx2=8&idx3=3&idx4=4&no=TA72005','https://www.kamazon.kr/shop/shopdetail.html?branduid=12288827']:
            self.assertIsNotNone(s._remember_source(u),u)
            self.assertIsNone(s._remember_source(u+'&token=abc'))
        self.assertIsNone(s._remember_source('https://kr.misumi-ec.com/vona2/detail/221000236253?HissuCode=private%20abc'))
    def test_late_evidence(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'; sid=s._remember_source(u)
        raw='unrelated navigation\n'*700+'판매가 1,100원\n최소 주문 10개\n배송비 3,000원\n두께 0.5mm'
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':u,'raw_content':raw}])):
            r=s.read_source_evidence(sid,'tavily'); self.assertTrue(r['truncated']); self.assertIn('1,100원',r['evidence_excerpts']['price'][0]['text']); self.assertIn('최소 주문',r['evidence_excerpts']['order'][0]['text']); self.assertGreater(r['evidence_excerpts']['price'][0]['offset'],6000)
    def test_exa_highlights_not_page(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'; sid=s._remember_source(u)
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':u,'highlights':['1,000원']}])) as m:
            r=s.read_source_evidence(sid,'exa'); self.assertEqual(r['status'],'source_unavailable'); self.assertTrue(m.call_args.kwargs['json']['text'])
    def test_washer_thickness(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])) as m:
            s.search_web_parts('washer',diameter_mm=3,width_mm=.5,market='kr',purpose='price',mode='tavily'); self.assertIn('M3 평와셔',m.call_args.kwargs['json']['query'].replace(' 두께 0.5mm','')); self.assertIn('0.5mm',m.call_args.kwargs['json']['query'])
if __name__=='__main__': unittest.main()
