import os, unittest
from unittest.mock import patch
from test_final import s, ENV
from test_kr import response
from test_integrated_v033 import call, offer, group

class V036Tests(unittest.TestCase):
    def setUp(self): s.COUNTS.clear(); s.SOURCE_CACHE.clear()
    def test_mixed_search_separate_scopes(self):
        spec=[{'url':'https://www.devicemart.co.kr/goods/view?no=1','title':'608-2RS'}, {'url':'https://www.icbanq.com/P1234','title':'608-2RS'}, {'url':'https://www.eleparts.co.kr/goods/view/12','title':'608-2RS'}]
        market=[{'url':'https://www.coupang.com/vp/products/123?itemId=42','title':'608-2RS 베어링 10개'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response(spec),response(market)]) as m:
            r=s.search_web_parts('bearing',market='kr',purpose='price',shopping_scope='mixed',inner_diameter_mm=8,outer_diameter_mm=22,bearing_width_mm=7,bearing_seal='double_rubber')
            self.assertEqual(m.call_count,2); self.assertIn('devicemart.co.kr',m.call_args_list[0].kwargs['json']['include_domains']);self.assertIn('coupang.com',m.call_args_list[1].kwargs['json']['includeDomains']);self.assertNotIn('aliexpress.com',m.call_args_list[1].kwargs['json']['includeDomains']);self.assertEqual({x['channel'] for x in r['results']},{'specialist','marketplace'})
    def test_marketplace_only_and_overseas_explicit(self):
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',return_value=response([])) as m:
            s.search_web_parts('bolt',market='kr',shopping_scope='marketplace',mode='tavily');self.assertNotIn('devicemart.co.kr',m.call_args.kwargs['json']['include_domains']);self.assertNotIn('aliexpress.com',m.call_args.kwargs['json']['include_domains']);s.search_web_parts('bolt',market='kr',seller='aliexpress',mode='tavily');self.assertEqual(m.call_args.kwargs['json']['include_domains'],['aliexpress.com'])
    def test_exact_model_mixed(self):
        spec=[{'url':'https://www.devicemart.co.kr/goods/view?no=1','title':'608ZZ'},{'url':'https://www.icbanq.com/P1234','title':'608-2RS'}];market=[{'url':'https://www.coupang.com/vp/products/123','title':'608-2RS'}]
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=[response(spec),response(market)]):
            r=s.search_web_parts('bearing',market='kr',shopping_scope='mixed',purpose='price',public_part_number='608-2RS',public_model_confirmed=True,max_results=2);self.assertTrue(all(x['model_match_hint']=='title_or_url_match' for x in r['results']))
    def test_market_urls(self):
        for u in ['https://www.coupang.com/vp/products/123?itemId=2&vendorItemId=3','https://item.gmarket.co.kr/Item?goodscode=123','https://itempage3.auction.co.kr/DetailView.aspx?itemno=A123','https://www.11st.co.kr/products/123','https://smartstore.naver.com/shop/products/123','https://prod.danawa.com/info/?pcode=123','https://www.aliexpress.com/item/123.html']:
            self.assertIsNotNone(s._remember_source(u),u)
    def test_private_market_urls_rejected(self):
        for u in ['https://www.coupang.com/vp/products/123?session=abc','https://www.coupang.com/vp/products/123?itemId=2&itemId=3','https://www.coupang.com/cart','https://evil.coupang.com/vp/products/123','https://smartstore.naver.com/shop/products/123?token=abc']:
            self.assertIsNone(s._remember_source(u),u)
    def test_options_not_merged(self):
        a='https://www.coupang.com/vp/products/123?itemId=2'; b=a.replace('=2','=3');self.assertNotEqual(s._source_identity(a),s._source_identity(b));self.assertNotEqual(s._remember_source(a),s._remember_source(b))
    def test_mobile_duplicate(self):
        self.assertEqual(s._source_identity('https://www.devicemart.co.kr/goods/view?no=123'),s._source_identity('https://m.devicemart.co.kr/goods/view/123'))
    def test_free_shipping_overbuy(self):
        r=call('purchase_plan',dict(currency='KRW',groups=[group('bolt',9,[offer('a','A',1000)])],shipping_by_group={'A':3000},free_shipping_by_group={'A':{'threshold':10000,'verified':True,'evidence_ids':['E01']}}));self.assertEqual(r['total'],'10000');self.assertEqual(r['shipping'],'0');self.assertEqual(r['selected'][0]['order_packs'],10)
    def test_free_shipping_combined(self):
        r=call('purchase_plan',dict(currency='KRW',groups=[group('bolt',6,[offer('a','A',1000)]),group('nut',4,[offer('b','A',1000)])],shipping_by_group={'A':3000},free_shipping_by_group={'A':{'threshold':10000,'verified':True,'evidence_ids':['E01']}}));self.assertEqual(r['total'],'10000');self.assertEqual(r['shipping'],'0')
    def test_unknown_threshold_rejected(self):
        r=call('purchase_plan',dict(currency='KRW',groups=[group('bolt',9,[offer('a','A',1000)])],shipping_by_group={'A':3000},free_shipping_by_group={'A':{'threshold':10000,'verified':False,'evidence_ids':['E01']}}));self.assertEqual(r['status'],'invalid_or_missing_input')
    def test_no_confirmed_offer(self):
        r=call('purchase_plan',dict(currency='KRW',groups=[group('bolt',49,[offer('a','A',66,order_unit_ok=False)])],shipping_by_group={'A':2700}));self.assertEqual(r['status'],'hold_missing_offers');self.assertIsNone(r['total'])
