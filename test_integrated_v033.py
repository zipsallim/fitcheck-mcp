import json, unittest
from test_final import s

def call(op,d): return s.verify_engineering(op,json.dumps(d))
def offer(id,sg,price,pack=1,moq=1,tiers=None,**kw):
    return dict(id=id,currency='KRW',technical_ok=True,identity_ok=True,price_ok=True,order_unit_ok=True,vat_included=True,available_ok=True,evidence_ids=['E01'],shipping_group=sg,pack_size=pack,min_packs=moq,tiers=tiers or [dict(min_packs=1,price_per_pack=price)])|kw

def plan(groups,fees,budget=20000): return call('purchase_plan',dict(currency='KRW',groups=groups,shipping_by_group=fees,budget=budget))
def group(id,needed,offers,owned=0): return dict(id=id,needed=needed,owned=owned,offers=offers)
class Integration(unittest.TestCase):
    def test_batch(self):
        r=call('batch',{'checks':[{'id':'b','operation':'bolt_stack','data':{'L_min':25,'S_max':26.3,'e':1}},{'id':'c','operation':'clearance','data':{'H_min':5,'H_max':5.04,'S_min':5.02,'S_max':5.06,'C_req_min':0,'C_req_max':.1}},{'id':'g','operation':'gear_ratio','data':{'rpm_in':12000,'ratio':75}}]})
        self.assertEqual(r['status'],'batch_completed');self.assertEqual([x['result']['status'] for x in r['checks']],['fail','fail','calculated']);self.assertEqual(r['checks'][2]['result']['values']['rpm_out'],'160');self.assertRegex(r['execution_id'],r'^[a-f0-9]{16}$')
    def test_batch_error_and_recursion(self):
        self.assertEqual(call('batch',{'checks':[{'id':'x','operation':'batch','data':{}}]})['status'],'invalid_or_missing_input')
        r=call('batch',{'checks':[{'id':'x','operation':'bolt_stack','data':{}}]});self.assertEqual(r['checks'][0]['result']['status'],'invalid_or_missing_input')
    def test_nominal_battery(self):
        r=call('battery_series',{'cell_count':3,'nominal_cell_v':1.5});self.assertEqual(r['values']['nominal_pack_v'],'4.5');self.assertEqual(r['status'],'calculated')
    def test_battery_range(self):
        r=call('battery_series',dict(cell_count=3,nominal_cell_v=1.5,cell_min_v=1,cell_max_v=1.6,device_min_v=1.5,device_max_v=4.5));self.assertEqual(r['status'],'fail');self.assertEqual(r['values']['upper_margin'],'-0.3')
    def test_invalid_battery(self):
        self.assertEqual(call('battery_series',dict(cell_count=0,nominal_cell_v=1.5))['status'],'invalid_or_missing_input')
        self.assertEqual(call('battery_series',dict(cell_count=3,nominal_cell_v=1.5,cell_max_v=1.6))['status'],'invalid_or_missing_input')
    def test_shipping_optimization(self):
        r=plan([group('bolt',4,[offer('a','A',100),offer('b','B',200)]),group('nut',8,[offer('c','C',50),offer('d','B',70)])],{'A':3000,'B':2500,'C':3000})
        self.assertEqual(r['total'],'3860');self.assertEqual([x['offer_id'] for x in r['selected']],['b','d']);self.assertEqual(r['shipping'],'2500')
    def test_pack_and_moq(self):
        r=plan([group('washer',36,[offer('a','A',400,pack=10,moq=5)])],{'A':3000});self.assertEqual(r['selected'][0]['order_packs'],5);self.assertEqual(r['selected'][0]['purchased_units'],50);self.assertEqual(r['total'],'5000')
    def test_discount_overbuy(self):
        r=plan([group('motor',4,[offer('a','A',1000,tiers=[dict(min_packs=1,price_per_pack=1000),dict(min_packs=5,price_per_pack=700)])])],{'A':0});self.assertEqual(r['selected'][0]['order_packs'],5);self.assertEqual(r['total'],'3500')
    def test_first_tier_above_demand(self):
        r=plan([group('bolt',4,[offer('a','A',100,tiers=[dict(min_packs=5,price_per_pack=100)])])],{'A':0});self.assertEqual(r['selected'][0]['order_packs'],5);self.assertEqual(r['total'],'500')
    def test_unknown_cost(self):
        r=plan([group('washer',36,[offer('a','A',400,price_ok=False)])],{'A':0});self.assertEqual(r['status'],'hold_missing_offers');self.assertIsNone(r['total'])
    def test_unknown_shipping(self):
        r=plan([group('washer',36,[offer('a','A',400)])],{'A':None});self.assertEqual(r['status'],'hold_missing_offers')
    def test_wrong_currency_and_unsafe(self):
        r=plan([group('driver',3,[offer('a','A',400,currency='USD'),offer('b','A',400,technical_ok=False),offer('c','A',400,vat_included=False)])],{'A':0});self.assertEqual(len(r['excluded']),3);self.assertIsNone(r['total'])
    def test_stock_unconfirmed(self):
        r=plan([group('a',1,[offer('b','A',1,available_ok=False)])],{'A':0});self.assertEqual(r['status'],'hold_missing_offers')
    def test_owned(self):
        r=plan([group('bolt',4,[],owned=4)],{});self.assertEqual(r['total'],'0');self.assertEqual(r['selected'][0]['order_packs'],0)
    def test_overbudget(self):
        r=plan([group('bolt',4,[offer('a','A',1000)])],{'A':3000},budget=5000);self.assertEqual(r['status'],'over_budget');self.assertEqual(r['budget_margin'],'-2000')
    def test_invalid_nested(self):
        self.assertEqual(plan([group('a',1,[offer('b','A',-1)])],{'A':0})['status'],'invalid_or_missing_input')
        self.assertEqual(plan([group('a',1,[offer('b','A',1,pack=0)])],{'A':0})['status'],'invalid_or_missing_input')
    def test_space_limit(self):
        g=[group(f'g{i}',1,[offer(f'a{i}_{j}','A',1) for j in range(8)]) for i in range(6)]
        r=plan(g,{'A':0});self.assertEqual(r['status'],'hold_search_space')
    def test_no_network(self):
        from unittest.mock import patch
        with patch.object(s.httpx,'post',side_effect=AssertionError):
            self.assertEqual(call('battery_series',dict(cell_count=2,nominal_cell_v=1.5))['status'],'calculated')
            self.assertEqual(plan([group('b',1,[offer('a','A',1)])],{'A':0})['status'],'calculated')
if __name__=='__main__':unittest.main()
