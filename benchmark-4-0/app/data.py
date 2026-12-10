"""Deterministyczne 12 tabel wspólne dla MySQL, MongoDB, PostgreSQL, Redis.

Nazwy i właściwości wzorów pochodzą z migawki shared/catalog/cards_catalog.json.
Użytkownicy, posiadanie, ceny, historia i transakcje są SYNTETYCZNE.
"""
from __future__ import annotations
import json, os, hashlib, random
from datetime import datetime, timedelta
from itertools import islice
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / 'shared/catalog/cards_catalog.json'
DT = '2026-11-17 10:00:00'
TEST_START = 9_000_000_000
RESERVED_OWNED = 1000
CATEGORIES = [(1,'Pokemon'),(2,'My Little Pony'),(3,'K-pop'),(4,'Yu-Gi-Oh!')]
CATEGORY_NAMES = dict(CATEGORIES)
CATEGORY_IDS = {name:id for id,name in CATEGORIES}
SQL_FIELDS = {
 'card_categories':('category_id','name'),
 'card_sets':('set_id','category_id','set_name'),
 'card_templates':('template_id','set_id','card_name','card_number','rarity'),
 'card_properties':('property_id','template_id','property_name','property_value'),
 'users':('user_id','username','email'),
 'owned_cards':('owned_id','template_id','owner_id','card_condition','acquired_at'),
 'collections':('collection_id','user_id','collection_name','created_at'),
 'collection_items':('collection_item_id','collection_id','owned_id'),
 'favorites':('favorite_id','user_id','template_id'),
 'sale_offers':('offer_id','owned_id','seller_id','price_grosze','status','created_at'),
 'offer_price_history':('history_id','offer_id','old_price_grosze','new_price_grosze','changed_at'),
 'transactions':('transaction_id','offer_id','buyer_id','final_price_grosze','bought_at'),
}

def catalog_path():
 return Path(os.environ.get('KARTY_CATALOG',str(DEFAULT_CATALOG))).expanduser().resolve()

@lru_cache(maxsize=3)
def _catalog_from_path(path):
 p=Path(path)
 if not p.exists():
  raise FileNotFoundError(f'Nie ma katalogu kart: {p}\nUruchom: python -m app.sources fetch (wymaga internetu).')
 data=json.loads(p.read_text(encoding='utf-8'))
 cards=data.get('cards', [])
 if len(cards)<400:
  raise ValueError(f'Katalog ma tylko {len(cards)} wzorów; benchmark wymaga min. 400. Uruchom fetch.')
 # Stabilny wybór: pierwsze 2000 pozycji, już przeplatane kategoriami przy pobieraniu.
 cards=cards[:2000]
 sets={}
 for c in cards:
  key=(c['category'],c['set_name'])
  if key not in sets:
   sets[key]=len(sets)+1
 enriched=[]
 for i,c in enumerate(cards,1):
  row=dict(c)
  row['template_id']=i
  row['set_id']=sets[(c['category'],c['set_name'])]
  enriched.append(row)
 return tuple(enriched),sets

def _get():return _catalog_from_path(str(catalog_path()))
def catalog_sha256():return hashlib.sha256(catalog_path().read_bytes()).hexdigest()
@lru_cache(maxsize=32)
def params(n:int):
 if n<5000:raise ValueError('Minimum 5000 owned_cards, by wykonać D3/U3.')
 count=len(_get()[0]); need=min(2000,max(400,n//200))
 if count<need:raise ValueError(f'Katalog ma {count} kart; dla rozmiaru {n} potrzeba {need}. Pobierz więcej źródeł.')
 return {'users':max(100,n//100),'templates':need,'owned':n,'offers':n//5}

@lru_cache(maxsize=4096)
def card_record(template_id:int):return _get()[0][template_id-1]
def tpl_set(template_id:int):return card_record(template_id)['set_id']
def tpl_cat(template_id:int):return CATEGORY_IDS[card_record(template_id)['category']]
def set_name(template_id:int):return card_record(template_id)['set_name']
def template_name(template_id:int):return card_record(template_id)['card_name']
def template_properties(template_id:int)->dict[str,str]:return dict(card_record(template_id).get('properties') or {})
def owned_tpl(owned_id:int,n:int):return (owned_id-1)%params(n)['templates']+1
def owned_user(owned_id:int,n:int):return (owned_id-1)%params(n)['users']+1

def offer_row(offer_id:int,n:int,owned_id:int|None=None)->dict:
 oid=offer_id if owned_id is None else owned_id
 tid=owned_tpl(oid,n)
 status='sold' if offer_id%20==0 else 'cancelled' if offer_id%10==0 else 'active'
 return {'offer_id':offer_id,'owned_id':oid,'seller_id':owned_user(oid,n),
  'price_grosze':1000+(offer_id*37)%40000,'status':status,
  'created_at':DT,'template_id':tid,'category_id':tpl_cat(tid),
  'card_name':template_name(tid),'set_name':set_name(tid)}

def test_offer_rows(n,amount):
 if amount>RESERVED_OWNED:raise ValueError('Za mało zarezerwowanych egzemplarzy.')
 for i in range(1,amount+1):
  row=offer_row(TEST_START+i,n,owned_id=n+i);row['status']='active';yield row

def test_favorite_rows(n,amount):
 p=params(n); used={}
 for i in range(1,amount+1):
  u=(i-1)%p['users']+1;k=(i-1)//p['users']
  baselines={((u*7+j*11)%p['templates'])+1 for j in range(2)}
  template=(200+k)%p['templates']+1
  while template in baselines or template in used.setdefault(u,set()):
   template=template%p['templates']+1
  used[u].add(template)
  yield {'favorite_id':9_500_000_000+i,'user_id':u,'template_id':template}

def expected_filtered(n,category_id,low,high):
 return sum(1 for i in range(1,params(n)['offers']+1)
  if (r:=offer_row(i,n))['category_id']==category_id and r['status']=='active'
  and low<=r['price_grosze']<=high)

def expected_seller(n,seller_id,limit):
 return [i for i in range(1,params(n)['offers']+1) if owned_user(i,n)==seller_id][:limit]

def _users(count):
 from faker import Faker
 fake=Faker('pl_PL');fake.seed_instance(20261202)
 for i in range(1,count+1):
  first=fake.first_name();last=fake.last_name()
  # Id zapewnia unikalność; domena example.test nie należy do prawdziwego użytkownika.
  username=f'user_{i:07d}_{first[:10]}'.replace(' ','_')
  yield {'user_id':i,'username':username[:80], 'email':f'collector_{i:07d}@example.test'}

def _date(i:int):
 return (datetime(2024,1,1)+timedelta(days=(i*17)%930,seconds=(i*7919)%86400)).strftime('%Y-%m-%d %H:%M:%S')

def iter_tables(n):
 p=params(n); cards,sets=_get()
 yield 'card_categories',({'category_id':cid,'name':name} for cid,name in CATEGORIES)
 yield 'card_sets',({'set_id':sid,'category_id':CATEGORY_IDS[cat], 'set_name':sn}
  for (cat,sn),sid in sets.items())
 yield 'card_templates',({'template_id':i,'set_id':c['set_id'],'card_name':c['card_name'][:150],
  'card_number':c['card_number'][:50],'rarity':c.get('rarity','Unknown')[:60]}
  for i,c in enumerate(cards[:p['templates']],1))
 def props():
  pid=0
  for tid in range(1,p['templates']+1):
   for name,value in template_properties(tid).items():
    pid+=1
    yield {'property_id':pid,'template_id':tid,'property_name':name[:80],'property_value':str(value)}
 yield 'card_properties', props()
 yield 'users',_users(p['users'])
 yield 'owned_cards',({'owned_id':i,'template_id':owned_tpl(i,n),'owner_id':owned_user(i,n),
  'card_condition':['Mint','Near Mint','Good'][i%3],'acquired_at':_date(i)}
  for i in range(1,n+RESERVED_OWNED+1))
 yield 'collections',({'collection_id':i,'user_id':i,'collection_name':f'Kolekcja {i}',
  'created_at':_date(i)} for i in range(1,p['users']+1))
 yield 'collection_items',({'collection_item_id':j,'collection_id':owned_user(j*10,n),
  'owned_id':j*10} for j in range(1,n//10+1))
 yield 'favorites',({'favorite_id':(u-1)*2+k+1,'user_id':u,
  'template_id':((u*7+k*11)%p['templates'])+1}
  for u in range(1,p['users']+1) for k in range(2))
 yield 'sale_offers',(offer_row(i,n) for i in range(1,p['offers']+1))
 yield 'offer_price_history',({'history_id':i//10,'offer_id':i,
  'old_price_grosze':offer_row(i,n)['price_grosze']+500,
  'new_price_grosze':offer_row(i,n)['price_grosze'],'changed_at':_date(i)}
  for i in range(10,p['offers']+1,10))
 yield 'transactions',({'transaction_id':i//20,'offer_id':i,
  'buyer_id':(owned_user(i,n)%p['users'])+1,
  'final_price_grosze':offer_row(i,n)['price_grosze'],'bought_at':_date(i)}
  for i in range(20,p['offers']+1,20))

def batched(iterator,size=1000):
 it=iter(iterator)
 while batch:=list(islice(it,size)):
  yield batch
