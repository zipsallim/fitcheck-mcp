import unittest, os
from unittest.mock import Mock, patch
from test_final import ENV, s

def response(rows):
    r=Mock(); r.raise_for_status.return_value=None; r.json.return_value={'results':rows}; return r

class KRTests(unittest.TestCase):
    def setUp(self): s.COUNTS.clear(); s.SOURCE_CACHE.clear()
    def test_korean_search(self):
        r=response([{'url':'https://www.devicemart.co.kr/goods/view?no=123','title':'M3 bolt'}])
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=r) as m:
            out=s.search_web_parts('bolt',diameter_mm=3,length_mm=35,market='kr',purpose='price',mode='tavily')
            body=m.call_args.kwargs['json']; self.assertIn('M3 x 35mm',body['query']); self.assertIn('볼트',body['query']); self.assertIn('devicemart.co.kr',body['include_domains']); self.assertNotIn('pololu.com',body['include_domains']); self.assertTrue(out['results'][0]['source_id'])
    def test_exact_model(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])) as m:
            s.search_web_parts('geared_motor',voltage_v=4.5,manufacturer='tamiya',public_part_number='72005',public_model_confirmed=True,mode='tavily')
            b=m.call_args.kwargs['json']; self.assertIn('tamiya "72005"',b['query']); self.assertNotIn('4.5',b['query']); self.assertIn('tamiya.com',b['include_domains'])
    def test_seller_scope(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])) as m:
            s.search_web_parts('bolt',market='kr',seller='devicemart',mode='tavily'); self.assertEqual(m.call_args.kwargs['json']['include_domains'],['devicemart.co.kr'])
            self.assertEqual(s.search_web_parts('bolt',market='global',seller='devicemart')['status'],'invalid_input')
    def test_distinct_sku(self):
        rows=[{'url':'https://www.devicemart.co.kr/goods/view?no='+n} for n in ('12','13','12')]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response(rows)):
            out=s.search_web_parts('bolt',market='kr',mode='tavily'); self.assertEqual(len(out['results']),2); self.assertNotEqual(out['results'][0]['source_id'],out['results'][1]['source_id'])
    def test_extract_sku(self):
        u='https://www.devicemart.co.kr/goods/view?no=12'; sid=s._remember_source(u)
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':u,'raw_content':'M3 35mm 100원'}])) as m:
            self.assertEqual(s.read_source_evidence(sid,'tavily')['status'],'source_text_retrieved'); self.assertEqual(m.call_args.kwargs['json']['urls'],[u])
    def test_extract_wrong_sku(self):
        sid=s._remember_source('https://www.devicemart.co.kr/goods/view?no=12')
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':'https://www.devicemart.co.kr/goods/view?no=13','raw_content':'wrong'}])):
            self.assertEqual(s.read_source_evidence(sid,'tavily')['status'],'source_unavailable')
    def test_private_query_denied(self):
        for path in ('/goods/view?no=12&token=x','/goods/view?no=abc','/order/cart','/member/login','/goods/../checkout','/goods/%2e%2e/cart','/goods/view?session=12','/redirect?no=12'):
            self.assertIsNone(s._remember_source('https://www.devicemart.co.kr'+path),path)
        self.assertIsNone(s._remember_source('https://evil.devicemart.co.kr/goods/view?no=12'))
    def test_wrong_domain(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([{'url':'https://evil.com/12'}])):
            self.assertEqual(s.search_web_parts('bolt',market='kr',mode='tavily')['status'],'no_verified_domain_results')
if __name__=='__main__': unittest.main()
