import unittest,json,os
from unittest.mock import patch
from test_final import s,ENV
from test_kr import response

BOLT={'id':'B','category':'bolt','needed':50,'owned':10,'diameter_mm':3,'length_mm':35,'bolt_head':'socket'}
NUT={'id':'N','category':'nut','needed':100,'owned':20,'diameter_mm':3}
WASHER={'id':'W','category':'washer','needed':100,'diameter_mm':3,'width_mm':0.5}
BEARING={'id':'R','category':'bearing','needed':12,'public_part_number':'608-2RS','public_model_confirmed':True,'bearing_seal':'double_rubber','inner_diameter_mm':8,'outer_diameter_mm':22,'bearing_width_mm':7}
# Synthetic fixtures using known reported page fields for B, deliberately explicit synthetic
# entries for the other items. They are NOT live quotes or real candidate recommendations.
FIXTURES=[('https://www.devicemart.co.kr/goods/view?no=1241303','SCM 유두머리 렌치볼트 M3*35',66,2700,8620),('https://www.devicemart.co.kr/goods/view?no=101','M3 육각너트',30,2700,1000),('https://www.devicemart.co.kr/goods/view?no=102','평와셔 내경 3mm 두께 0.5mm',35,2700,1000),('https://www.icbanq.com/P1234','608-2RS 볼베어링 8x22x7',1500,3000,1000)]

def record(f,complete=True):
    u,title,price,ship,stock=f
    text=f'{title}\n판매가 {price}원 (VAT 포함)\n배송비 {ship:,}원 (VAT 포함)\n구매가능수량 {stock:,}개\n'
    if complete:text+='판매 단위: 1개\n최소 주문 수량: 1개\n'
    return {'status':'source_text_partial','source_url':u,'text':text,'provider':'exa','retrieved_at_utc':'2026-12-10T18:00:00Z','attempts':[{'provider':'exa','status':'partial_evidence'}]}

def rows_for(query,domains):
    index=0 if '볼트' in query else 1 if '너트' in query else 2 if '와셔' in query or '와샤' in query else 3
    f=FIXTURES[index]
    if any(s.urlsplit(f[0]).hostname.endswith(d) for d in domains):return [{'url':f[0],'title':f[1],'content':f[1],'provider':'tavily'}]
    if 'coupang.com' in domains:
        # Similar but explicitly wrong or option-ambiguous listing.
        titles=['M3*35 무두 렌치볼트','M3 사각너트','M3~M24 평와셔','608ZZ/608DDU 베어링']
        return [{'url':f'https://www.coupang.com/vp/products/{900+index}','title':titles[index],'content':'최저 100원','provider':'exa'}]
    return []

def fake_call(provider,key,query,domains,n):return rows_for(query,domains)
def fake_read(sid,provider='auto',purpose='commerce'):
    u=s.SOURCE_CACHE[sid][1]
    f=next((f for f in FIXTURES if f[0]==u),None)
    return record(f) if f else {'status':'source_unavailable','attempts':[]}

def run(items,budget=50000,scope='mixed'):
    return json.loads(s.plan_kr_purchase(json.dumps({'items':items,'budget':budget,'shopping_scope':scope},ensure_ascii=False)))
def unpack(out):
    return [{**i,'candidates':[dict(zip(out['candidate_columns'],c)) for c in i['candidates']]} for i in out['items']]

class PurchaseV037(unittest.TestCase):
    def setUp(self):s.COUNTS.clear();s.SOURCE_CACHE.clear()
    def test_four_items_end_to_end(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call) as m,patch.object(s,'_read_source_evidence',side_effect=fake_read):
            out=run([BOLT,NUT,WASHER,BEARING]);self.assertEqual(out['status'],'batch_discovery_completed');print('v037 synthetic integrated chars:',s._json_chars(out));self.assertLess(s._json_chars(out),6000)
            self.assertEqual([i['missing'] for i in out['items']],[40,80,100,12]); self.assertEqual(m.call_count,12)
            self.assertEqual(out['scenario']['status'],'documented_quote_candidate');self.assertEqual(float(out['scenario']['total']),37640);self.assertIsNone(out['scenario']['confirmed_total'])
            self.assertEqual(len(out['scenario']['selected']),4)
            for item in unpack(out):self.assertTrue(item['candidates'][0]['source_id']);self.assertTrue(item['candidates'][0]['url']);self.assertTrue(item['candidates'][0]['normalized_excerpt'])
    def test_actual_wire_search_and_extract(self):
        f=FIXTURES[0]
        def post(url,**kw):
            if url.endswith('/search'):
                ds=kw['json'].get('includeDomains',kw['json'].get('include_domains',[]));return response(rows_for(kw['json']['query'],ds))
            u=kw['json']['urls'][0];return response([{'url':u,'raw_content':record(f,False)['text'],'text':record(f,False)['text']}])
        with patch.dict(os.environ,ENV),patch.object(s.httpx,'post',side_effect=post):
            o=run([{**BOLT,'needed':49,'owned':0}]);c=unpack(o)[0]['candidates'][0];self.assertEqual(c['url'],f[0]);self.assertEqual(c['displayed_or_vat_price'],66);self.assertIsNone(c['pack_size']);self.assertEqual(o['scenario']['status'],'conditional_complete');self.assertEqual(float(o['scenario']['total']),5934);self.assertIsNone(o['scenario']['confirmed_total'])
    def test_no_paid_or_private_calls(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=AssertionError) as m:
            for obj in [{**BOLT,'note':'private'},{**BOLT,'public_part_number':'PERSONAL123'},{**BOLT,'owned':-1},{**BOLT,'diameter_mm':float('nan')},{**BOLT,'id':'private address text'}]:self.assertEqual(run([obj])['status'],'invalid_input')
            self.assertEqual(m.call_count,0)
    def test_no_purchase_for_owned(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=AssertionError):
            o=run([{**BOLT,'owned':50}]);self.assertEqual(o['scenario']['status'],'no_purchase_required')
    def test_wrong_shape_and_mixed_seal(self):
        self.assertEqual(s._p37_match(BOLT,'M3*35 무두 렌치볼트'),'excluded');self.assertEqual(s._p37_match(BOLT,'M3*35 접시머리 렌치볼트'),'excluded')
        self.assertEqual(s._p37_match(BEARING,'608ZZ/608DDU 베어링'),'variant_review');self.assertEqual(s._p37_match(BEARING,'608ZZ 베어링'),'excluded');self.assertEqual(s._p37_match(BEARING,'NSK 608DDU 볼베어링'),'title_match')
    def test_exact_washer_not_nominal(self):
        self.assertNotEqual(s._p37_match(WASHER,'M3 와셔 3.2x9x1'),'title_match');self.assertEqual(s._p37_match(WASHER,'평와셔 3x7x0.5'),'title_match')
    def test_market_option_price_not_bound(self):
        f=('https://www.coupang.com/vp/products/123','M3~M24 평와셔 10개',100,3500,100)
        row={'url':f[0],'title':f[1]};t,flags,_=s._p37_terms(WASHER,row,record(f));self.assertIsNone(t['price']);self.assertIn('option_or_spec_unconfirmed',flags)
    def test_different_header_not_bound(self):
        f=FIXTURES[0];t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},record(FIXTURES[1]));self.assertIsNone(t['price'])
    def test_tier_overbuy(self):
        f=FIXTURES[0];r=record(f);r['text']+='수량별 단가 VAT 포함\n1~49개 262원\n50개 이상 139원\n';t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);self.assertEqual(t['tiers'],[[1,49,262.0],[50,None,139.0]])
        item={'id':'B','missing':49,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]};o=s._p37_scenario([item],20000);self.assertEqual(o['selected'][0]['packs'],50);self.assertEqual(float(o['item_subtotal']),6950)
    def test_no_assumed_shipping_zero(self):
        f=FIXTURES[0];r=record(f);r['text']=r['text'].replace('배송비 2,700원 (VAT 포함)\n','');t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);o=s._p37_scenario([{'id':'B','missing':40,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]}],50000);self.assertIsNone(o['total']);self.assertIsNone(o['shipping_estimate'])
    def test_stock_caps_quantity(self):
        f=FIXTURES[0];r=record(f);r['text']=r['text'].replace('8,620개','20개');t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);o=s._p37_scenario([{'id':'B','missing':40,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]}],50000);self.assertEqual(o['status'],'no_priced_scenario')
    def test_provider_error_keeps_other_items(self):
        def call(p,k,q,d,n):
            if '너트' in q:raise s.httpx.ReadTimeout('mock')
            return fake_call(p,k,q,d,n)
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=call),patch.object(s,'_read_source_evidence',side_effect=fake_read):
            o=run([BOLT,NUT]);self.assertEqual(o['scenario']['status'],'conditional_partial');self.assertEqual(o['scenario']['unresolved_items'],['N']);self.assertIsNone(o['scenario']['total']);self.assertEqual(len(o['scenario']['selected']),1)
    def test_public_product_only(self):
        for u in ['https://www.coupang.com/cart','https://www.coupang.com/vp/products/123?session=abc','https://prod.danawa.com/info/?pcode=1','https://www.devicemart.co.kr/goods/catalog?code=123','https://evil.com/product/1']:
            self.assertIsNone(s._p37_product(u))
    def test_explicit_scope(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call) as m,patch.object(s,'_read_source_evidence',side_effect=fake_read):
            run([BOLT],scope='marketplace');self.assertTrue(all('devicemart.co.kr' not in c.args[3] and 'aliexpress.com' not in c.args[3] for c in m.call_args_list))
    def test_separate_shipping_not_false_group(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call),patch.object(s,'_read_source_evidence',side_effect=fake_read):
            o=run([BOLT,NUT]);self.assertEqual(float(o['scenario']['shipping_estimate']),5400)
    def test_price_unknown_vat_condition(self):
        f=FIXTURES[0];r=record(f);r['text']=r['text'].replace('66원 (VAT 포함)','60원');t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);self.assertEqual(t['vat'],'unknown');self.assertEqual(t['price'],60);o=s._p37_scenario([{'id':'B','missing':49,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]}],20000);self.assertEqual(float(o['item_subtotal']),3234);self.assertIsNone(o['confirmed_total'])
    def test_partial_extraction_no_pack_still_usable(self):
        f=FIXTURES[0];t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},record(f,False));self.assertEqual(t['price'],66);self.assertIn('pack_unconfirmed',flags)
    def test_extraction_disabled_not_fabricated(self):
        with patch.dict(os.environ,{**ENV,'FITCHECK_EXTRACT_ENABLED':'0'}),patch.object(s,'_call',side_effect=fake_call):
            o=run([BOLT]);self.assertEqual(o['scenario']['status'],'no_priced_scenario');self.assertTrue(unpack(o)[0]['candidates'][0]['source_id']);self.assertIsNone(unpack(o)[0]['candidates'][0]['displayed_or_vat_price'])

    def test_explicit_group_shipping(self):
        def read(sid,provider='auto',purpose='commerce'):
            r=fake_read(sid,provider,purpose)
            if 'text' in r:r['text']+='동일 판매처 상품 묶음배송\n'
            return r
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call),patch.object(s,'_read_source_evidence',side_effect=read):
            o=run([BOLT,NUT]);self.assertEqual(float(o['scenario']['shipping_estimate']),2700)
    def test_verified_threshold_overbuy(self):
        f=(FIXTURES[0][0],FIXTURES[0][1],1000,3000,100)
        r=record(f);r['text']+='상품금액 VAT 포함 10,000원 이상 무료배송\n'
        t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);self.assertTrue(t['threshold_verified'])
        o=s._p37_scenario([{'id':'B','missing':9,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]}],20000);self.assertEqual(o['selected'][0]['packs'],10);self.assertEqual(float(o['total']),10000)
    def test_unspecified_threshold_not_zero(self):
        f=(FIXTURES[0][0],FIXTURES[0][1],1000,3000,100)
        r=record(f);r['text']+='10,000원 이상 무료배송\n'
        t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);self.assertFalse(t['threshold_verified']);self.assertIn('free_shipping_scope_unconfirmed',flags)
        o=s._p37_scenario([{'id':'B','missing':10,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]}],20000);self.assertEqual(float(o['total']),13000)
    def test_generic_option_widget_preserves_price_but_conditional(self):
        f=FIXTURES[0];r=record(f);r['text']+='옵션 선택\n';t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);self.assertEqual(t['price'],66);self.assertIn('option_widget_review',flags)
    def test_mixed_size_price_not_bound(self):
        f=(FIXTURES[0][0],'육각렌치볼트 M3x35/M3x40',66,2700,100);t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},record(f));self.assertIsNone(t['price'])
    def test_private_budget_never_sent(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call) as m,patch.object(s,'_read_source_evidence',side_effect=fake_read):
            run([BOLT],budget=12345678);self.assertTrue(all('12345678' not in call.args[2] and '50개' not in call.args[2] for call in m.call_args_list))
    def test_different_provider_failure_still_keeps_candidate(self):
        def read(sid,provider='auto',purpose='commerce'):
            raise RuntimeError('secret should never appear')
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call),patch.object(s,'_read_source_evidence',side_effect=read):
            o=run([BOLT]);self.assertEqual(unpack(o)[0]['candidates'][0]['retrieval_status'],'source_unavailable');self.assertNotIn('secret should never appear',str(o))

    def test_devicemart_multiline_layout(self):
        f=FIXTURES[0];r=record(f,False);r['text']=f[1]+"\n상품번호\n1241303\n판매가 (VAT 별도/포함)\n60 원 (66원)\n구매가능수량\n8,620 개\n유료배송 : 일반택배 2,700원(vat포함)\n무료배송 : 배송비 제외 상품결제액 66,000원(vat포함) 이상\n제주 도서산간 3,000원 추가 운임\n"
        t,flags,_=s._p37_terms(BOLT,{'url':f[0],'title':f[1]},r);self.assertEqual(t['price'],66);self.assertEqual(t['shipping'],2700);self.assertEqual(t['stock'],8620);self.assertEqual(t['extra_shipping'],3000);self.assertIsNone(t['pack']);self.assertIn('pack_unconfirmed',flags)
    def test_icbanq_multiline_tiers(self):
        u='https://www.icbanq.com/P018968534';title='608-2RSH SKF';r={'status':'source_text_partial','text':title+'\n내경 8mm 외경 22mm 폭 7mm\n소비자가\n8,060 원\n(vat 포함)\n8,866원\n최소구매수량\n1개\n수량별 단가\n1 ~ 9개 8,060 원\n10 ~ 19개 7,160 원\n20개 이상~ 6,390 원\n'}
        t,flags,_=s._p37_terms(BEARING,{'url':u,'title':title},r);self.assertEqual(t['tiers'],[[1,9,8866.0],[10,19,7876.0],[20,None,7029.0]])
        item={'id':'R','missing':12,'candidates':[{'source_id':'abc','terms':t,'missing_conditions':flags}]};o=s._p37_scenario([item],30000);self.assertEqual(float(o['item_subtotal']),94512);self.assertIsNone(o['total'])
    def test_market_canonical_url(self):
        self.assertEqual(s._p37_product('https://item.gmarket.co.kr/Item?goodsCode=123&utm_source=x'),'https://item.gmarket.co.kr/Item?goodscode=123')
        self.assertIsNone(s._p37_product('https://item.gmarket.co.kr/Item?goodsCode=123&token=secret'))
    def test_unit_price_ceiling(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call),patch.object(s,'_read_source_evidence',side_effect=fake_read):
            o=run([{**BOLT,'unit_price_max':60}]);self.assertEqual(o['scenario']['status'],'no_priced_scenario')

    def test_public_tool_compact_text(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call),patch.object(s,'_read_source_evidence',side_effect=fake_read):
            text=s.plan_kr_purchase(json.dumps({'items':[BOLT,NUT,WASHER,BEARING],'budget':50000}));self.assertIsInstance(text,str);self.assertLess(len(text),6000);self.assertNotIn('\n  ',text);self.assertEqual(json.loads(text)['status'],'batch_discovery_completed')
    def test_generic_bearing_model_without_dims(self):
        x={k:v for k,v in BEARING.items() if k not in ('inner_diameter_mm','outer_diameter_mm','bearing_width_mm')};self.assertIn('608DDU',s._p37_queries(x)[2]);self.assertEqual(s._p37_match(x,'NSK 608DDU 베어링'),'title_match')
    def test_flag_dictionary_roundtrip(self):
        with patch.dict(os.environ,ENV),patch.object(s,'_call',side_effect=fake_call),patch.object(s,'_read_source_evidence',side_effect=lambda sid,**kw:record(FIXTURES[0],False)):
            o=run([BOLT]);flags=unpack(o)[0]['candidates'][0]['missing_conditions'];self.assertIn('pack_unconfirmed',[o['flag_codes'][k] for k in flags])

if __name__=='__main__':unittest.main()
