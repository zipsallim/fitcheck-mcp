import os
import asyncio
from functools import wraps, partial
from contextvars import ContextVar
from threading import BoundedSemaphore
from concurrent.futures import ThreadPoolExecutor, wait
import json
import math
import re
import hashlib
import itertools
import logging
import uuid
import time
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from threading import Lock
import httpx
from mcp.server.fastmcp import FastMCP
from lookup import lookup, quote, search_drivers, part_id, BASE

mcp = FastMCP('FitCheck Parts Lookup', host='0.0.0.0', port=int(os.getenv('PORT','8000')), stateless_http=True, json_response=True, streamable_http_path='/mcp')

def get_part_specs(part_number: str) -> dict:
    """Look up numeric Pololu ID; return provenance."""
    return lookup(part_number)

def get_part_price(part_number: str, quantity: int = 1) -> dict:
    """Pololu price lookup; historical prices separately labeled."""
    return quote(part_number, quantity)

@mcp.tool()
def search_parts(voltage_v: float, continuous_a: float, peak_a: float, motor_count: int) -> dict:
    """Screen the small local driver catalog, not a market-wide search."""
    return search_drivers(voltage_v, continuous_a, peak_a, motor_count)

@mcp.tool()
def get_datasheet_link(part_number: str) -> dict:
    """Return Pololu resource page, not a retrieved PDF."""
    pid = part_id(part_number)
    return {'status':'link_only_unverified','resource_page':f'{BASE}/product/{pid}/resources','warning':'PDF not retrieved; verify actual datasheet and revision.'}

Category = Literal['dc_motor','geared_motor','stepper_motor','servo_motor','motor_driver','bearing','bolt','nut','washer','sensor','battery','coupling','gear','linear_guide','encoder','power_supply','microcontroller','connector','belt','pulley','lead_screw','ball_screw','switch','relay','fuse','resistor','capacitor','transistor','mosfet','regulator','actuator','shaft','spring','pneumatic_cylinder','solenoid_valve','acrylic_sheet']
Purpose = Literal['discovery','specifications','price','datasheet']
Mode = Literal['auto','compare','tavily','exa','serper','firecrawl']
ELECTRONICS = ('digikey.com','mouser.com','lcsc.com','pololu.com','dfrobot.com','ti.com','st.com','onsemi.com','microchip.com','analog.com','nxp.com','infineon.com','toshiba.semicon-storage.com','rohm.com','meanwell.com','panasonic.com','omron.com','arduino.cc','sparkfun.com','adafruit.com')
MECHANICAL = ('skf.com','nsk.com','ntnamericas.com','misumi-ec.com','misumiusa.com','nmbtc.com','mcmaster.com','igus.com','thk.com','hiwin.com','orientalmotor.com','kippusa.com','sdp-si.com','smcworld.com','festo.com','khkgears.net','misumi.co.kr','norelem.com','ntn-snr.com','ntnglobal.com','ezo-brg.co.jp')
MOTORS = ('pololu.com','dfrobot.com','orientalmotor.com','maxongroup.com','faulhaber.com','nidec.com','digikey.com','mouser.com','omron.com','sparkfun.com','adafruit.com','ti.com','tamiya.com','tme.com')
MECH_CATS = {'bearing','bolt','nut','washer','coupling','gear','linear_guide','belt','pulley','lead_screw','ball_screw','shaft','spring','pneumatic_cylinder','solenoid_valve','acrylic_sheet'}
MOTOR_CATS = {'dc_motor','geared_motor','stepper_motor','servo_motor','encoder','actuator'}
KR_SELLERS = {'devicemart': ('devicemart.co.kr',), 'icbanq': ('icbanq.com',), 'eleparts': ('eleparts.co.kr',), 'misumi': ('misumi.co.kr','kr.misumi-ec.com'), 'modelsale': ('modelsale.com',), 'kamazon': ('kamazon.kr',), 'boltkorea': ('boltkorea.co.kr',), 'ebearing': ('ebearing.co.kr',), 'speedmall': ('speedmall.co.kr',)}
# Marketplace scope is explicit and separate from specialist sellers. No private carts or account URLs.
KR_MARKETPLACES = {'coupang': ('coupang.com',), 'gmarket': ('gmarket.co.kr',), 'auction': ('auction.co.kr',), 'elevenst': ('11st.co.kr',), 'naver_shopping': ('shopping.naver.com','smartstore.naver.com','brand.naver.com'), 'danawa': ('danawa.com',)}
OVERSEAS_MARKETPLACES = {'aliexpress': ('aliexpress.com',)}
ShoppingScope = Literal['specialist','marketplace','mixed']
KR_SELLERS.update(KR_MARKETPLACES)
KR_SELLERS.update(OVERSEAS_MARKETPLACES)
KR_BRANDS = {'tamiya':'타미야','pololu':'폴루루','misumi':'미스미','nsk':'NSK','ntn':'NTN','skf':'SKF','nmb':'NMB'}
KR_DOMAINS = tuple(dict.fromkeys(d for ds in KR_SELLERS.values() for d in ds))
Market = Literal['global','kr']
Seller = Literal['any','devicemart','icbanq','eleparts','misumi','modelsale','kamazon','boltkorea','ebearing','speedmall','coupang','gmarket','auction','elevenst','naver_shopping','danawa','aliexpress']
BoltHead = Literal['unspecified','socket','button','countersunk','hex']
BearingSeal = Literal['unspecified','double_rubber','double_metal','open']
EvidencePurpose = Literal['general','commerce','specifications']
KR_MECH_SELLERS = ('misumi','boltkorea','ebearing','speedmall','devicemart','eleparts','icbanq')
KR_ELECTRONIC_SELLERS = ('devicemart','icbanq','eleparts','misumi','modelsale','kamazon')
Manufacturer = Literal['unspecified','tamiya','pololu','skf','nsk','ntn','nmb','misumi','ti','dfrobot','arduino','omron','meanwell','panasonic','thk','hiwin','ezo']
KR_TERMS = {'dc_motor':'DC 모터','geared_motor':'기어드 모터','stepper_motor':'스테핑 모터','servo_motor':'서보 모터','motor_driver':'모터 드라이버','bearing':'볼베어링','bolt':'볼트','nut':'너트','washer':'와셔','acrylic_sheet':'아크릴 판','shaft':'축','battery':'건전지','coupling':'커플링','sensor':'센서','gear':'기어','belt':'벨트','pulley':'풀리','linear_guide':'리니어 가이드','microcontroller':'마이크로컨트롤러','power_supply':'전원 공급기'}
KR_TERMS.update({'encoder':'엔코더','connector':'커넥터','lead_screw':'리드 스크류','ball_screw':'볼 스크류','switch':'스위치','relay':'릴레이','fuse':'퓨즈','resistor':'저항','capacitor':'커패시터','transistor':'트랜지스터','mosfet':'MOSFET','regulator':'레귤레이터','actuator':'액추에이터','spring':'스프링','pneumatic_cylinder':'공압 실린더','solenoid_valve':'솔레노이드 밸브'})
KEYS = {'tavily':'TAVILY_API_KEY','exa':'EXA_API_KEY','serper':'SERPER_API_KEY','firecrawl':'FIRECRAWL_API_KEY'}
# In-process caps are supplementary only; provider free-plan balance is authoritative.
CAPS = {'tavily': 800, 'exa': 2000, 'serper': 2000, 'firecrawl': 300}
COUNTS = {}
import csv
import io

SOURCE_CACHE = {}
SOURCE_TTL = 1800
SOURCE_CAP = 512
EVIDENCE_CACHE_DIR = os.getenv('FITCHECK_EVIDENCE_CACHE_DIR', '/tmp').strip() or '/tmp'
EVIDENCE_CACHE_FILE = os.path.join(EVIDENCE_CACHE_DIR, 'fitcheck_source_cache.json')
CACHE_PERSISTENCE_NOTICE = 'Cache survives only within the same filesystem; a configured non-/tmp path does not prove a mounted persistent volume. Redeployment persistence is unverified.'
# Only public search-result URLs with no query or a narrowly allowed numeric product query may be extracted.
ALL_DOMAINS = tuple(set(ELECTRONICS + MECHANICAL + MOTORS + KR_DOMAINS))
LOCK = Lock()

# Bounded network isolation: a slow provider must never block the MCP event loop.
_NETWORK_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix='fitcheck-net')
_NETWORK_SLOTS = BoundedSemaphore(4)
_PURCHASE_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix='fitcheck-purchase')
_PURCHASE_SLOTS = BoundedSemaphore(8)
_DEADLINE = ContextVar('fitcheck_deadline', default=None)
_PURCHASE_SECONDS = 17.0
