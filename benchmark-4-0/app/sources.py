"""Jednorazowy import katalogów kart z Internetu do migawki JSON.

Nie wywołuje zewnętrznych usług podczas benchmarku.
Domyślnie: TCGdex, YGOPRODeck, lokalny katalog MLP Kayou,
KDAPI (prawdziwe grupy + WYMYŚLONE photocardy, jasno oznaczone),
opcjonalny ręcznie zweryfikowany CSV K-pop.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, time
from collections import defaultdict, Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
MANUAL=ROOT/'data/manual'
OUT=ROOT/'shared/catalog'
POKEMON_SETS=['swsh10.5','sv03.5','sv01','swsh7','base1','sv04']
YGO_URL='https://db.ygoprodeck.com/api/v7/cardinfo.php'
KDAPI_URLS=['https://raw.githubusercontent.com/castdrian/kdapi/dev/data/groups.json',
            'https://raw.githubusercontent.com/castdrian/kdapi/main/data/groups.json']

def http_json(url,timeout=45):
 import requests
 for attempt in range(3):
  try:
   r=requests.get(url,timeout=timeout,headers={'User-Agent':'cards-benchmark-student-project/1.0'})
   r.raise_for_status()
   return r.json()
  except (requests.RequestException,ValueError):
   if attempt==2:raise
   time.sleep(attempt+1)

def row(category,source,source_id,source_url,set_name,card_name,card_number,rarity,props=None,kind='real_catalogued'):
 return {'category':category,'source':source,'source_id':str(source_id),'source_url':source_url,
  'set_name':str(set_name)[:150],'card_name':str(card_name)[:150],
  'card_number':str(card_number)[:50],'rarity':str(rarity or 'Unknown')[:60],
  'properties':{str(k)[:80]:str(v)[:512] for k,v in (props or {}).items() if v is not None and str(v).strip()},
  'kind':kind}

def pokemon(max_cards=850):
 result=[]
 for set_id in POKEMON_SETS:
  if len(result)>=max_cards:break
  url=f'https://api.tcgdex.net/v2/en/sets/{set_id}'
  try:data=http_json(url)
  except Exception as ex:
   print(f'[TCGdex] Nie udało się pobrać {set_id}: {ex}')
   continue
  set_name=data.get('name') or set_id
  for c in data.get('cards',[]):
   cid=c.get('id');name=c.get('name');local_id=c.get('localId') or cid
   if not cid or not name:continue
   props={'Pokemon_set_id':set_id}
   # W podstawowym katalogu setów rarity/HP zwykle nie są dostępne;
   # nie wymyślamy ich. Dla ograniczonej liczby rekordów pytamy o detal.
   rarity=c.get('rarity') or 'Unknown'
   if len(result)<15:
    try:
     details=http_json(f'https://api.tcgdex.net/v2/en/cards/{quote(str(cid))}',timeout=30)
     rarity=details.get('rarity') or rarity
     if details.get('hp') is not None:props['HP']=details['hp']
     for prop,key in [('types','Type'),('stage','Stage'),('illustrator','Illustrator')]:
      if details.get(prop):
       v=details[prop]
       props[key]=','.join(v) if isinstance(v,list) else v
     if details.get('attacks'):
      props['Attacks']=', '.join(x.get('name','') for x in details['attacks'] if isinstance(x,dict))
    except Exception:pass
   result.append(row('Pokemon','TCGdex',cid,f'https://www.tcgdex.net/sets/{set_id}/{local_id}',set_name,name,
                     str(local_id),rarity,props))
   if len(result)>=max_cards:break
  print(f'[TCGdex] {set_name}: katalog razem {len(result)}')
 return result

def yugioh(max_cards=1400):
 result=[]
 step=700
 for offset in range(0,max_cards,step):
  url=f'{YGO_URL}?num={min(step,max_cards-offset)}&offset={offset}'
  try:answer=http_json(url,timeout=90)
  except Exception as ex:
   print(f'[YGOPRODeck] Nie udało się pobrać partii {offset}: {ex}')
   break
  cards=answer.get('data',[]) if isinstance(answer,dict) else []
  for c in cards:
   if not c.get('name') or not c.get('id'):continue
   props={k:str(c[k]) for k in ('type','race','attribute','atk','def','level') if c.get(k) is not None}
   sets=c.get('card_sets') or []
   # Pierwszy rzeczywisty druk z listy albo karta bez zestawu (pomijamy).
   if sets:
    entry=sets[0]
    result.append(row('Yu-Gi-Oh!','YGOPRODeck',str(c['id'])+':'+str(entry.get('set_code','')),
      'https://ygoprodeck.com/card/'+str(c.get('name','')).replace(' ','-').lower()+'/',
      entry.get('set_name','Unassigned'),c['name'],entry.get('set_code',str(c['id'])),
      entry.get('set_rarity','Unknown'),props))
  print(f'[YGOPRODeck] Przeanalizowano partię {offset}, w sumie {len(result)} wydań')
 return result

def mlp_kayou():
 path=MANUAL/'mlp_kayou_verified.csv'
 result=[]
 with path.open(encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):
   result.append(row('My Little Pony','MLP Merch Kayou',r['card_number'],r['source_url'],
      r['set_name'],r['card_name'],r['card_number'],r['rarity'],
      {'Edition':r.get('edition',''), 'Character':r.get('card_name','')}))
 print(f'[MLP Kayou] {len(result)} ręcznie udokumentowanych rzeczywistych wydań')
 return result

def _groups_from_json(obj):
 # Dane KDAPI mogą przychodzić jako lista, dict lub dict zawierający listę.
 if isinstance(obj,list):items=obj
 elif isinstance(obj,dict):
  if all(isinstance(v,dict) for v in obj.values()):items=list(obj.values())
  else:
   items=next((v for v in obj.values() if isinstance(v,list)),[])
 else:items=[]
 names=[]
 for x in items:
  if not isinstance(x,dict):continue
  val=x.get('name') or x.get('groupName') or x.get('stageName')
  if isinstance(val,dict):val=val.get('english') or val.get('en')
  if isinstance(val,str) and 2<=len(val)<=60:names.append(val.strip())
 return list(dict.fromkeys(names))

def kpop():
 groups=[]
 downloaded=False
 for url in KDAPI_URLS:
  try:
   groups=_groups_from_json(http_json(url,timeout=40))
   if groups:
    downloaded=True
    break
  except Exception as ex:print(f'[KDAPI] Pobranie nieudane: {ex}')
 if not groups:
  # Prawdziwe nazwy zespołów; dokładne warianty photocard są wyłącznie symulacją.
  groups=['NCT','ILLIT','TWICE','Stray Kids','aespa','SEVENTEEN','Red Velvet','ITZY']
  print('[K-pop] Fallback: lista znanych grup, brak pobrania KDAPI.')
 # Nie przypisujemy rzeczywistych albumów i członków, jeśli nie mamy ich wiarygodnego katalogu.
 result=[]
 for grp in groups[:25]:
  for v in range(1,9):
   result.append(row('K-pop','KDAPI group + simulated card' if downloaded else 'Curated group name + simulated card',f'{grp}:{v}',
    'https://github.com/castdrian/kdapi','Symulowane photocards / '+grp,
    f'{grp} – symulowany wariant {v}',f'SIM-{v:03d}-{len(result)+1:04d}',
    'Synthetic',{'Group':grp,'Variant':v},kind='synthetic_card_real_group'))
 path=MANUAL/'kpop_verified_cards.csv'
 if path.exists():
  with path.open(encoding='utf-8-sig',newline='') as f:
   for r in csv.DictReader(f):
    if not r.get('source_url') or not r.get('card_name'):continue
    result.append(row('K-pop','User verified photo-card catalog',r.get('source_id') or r['card_number'],
      r['source_url'],r['set_name'],r['card_name'],r['card_number'],r.get('rarity','Unknown'),
      {'Group':r.get('group',''),'Member':r.get('member',''),'Edition':r.get('edition','')},
      kind='real_catalogued'))
 print(f'[K-pop] {len(result)} wzorów; fotokarty symulowane oznaczone `synthetic_card_real_group`.')
 return result

def unique_interleave(raw):
 seen=set(); buckets=defaultdict(deque)
 for r in raw:
  # Potrzebny jest unikat numeru w obrębie setu (ograniczenie SQL).
  key=(r['category'],r['set_name'],r['card_number'])
  if key in seen:continue
  seen.add(key)
  buckets[r['category']].append(r)
 output=[]
 while any(buckets.values()):
  for c in ['Pokemon','My Little Pony','K-pop','Yu-Gi-Oh!']:
   if buckets[c]:output.append(buckets[c].popleft())
 return output

def write_snapshot(cards,mode='fetched'):
 OUT.mkdir(parents=True,exist_ok=True)
 cards=unique_interleave(cards)
 if len(cards)<400:
  raise ValueError(f'Łącznie tylko {len(cards)} kart. Potrzeba minimum 400. Sprawdź dostęp do API.')
 catalog={'format_version':1,'cards':cards}
 p=OUT/'cards_catalog.json';p.write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
 tally=Counter(x['category'] for x in cards);kinds=Counter(x['kind'] for x in cards)
 manifest={'mode':mode,'created_utc':datetime.now(timezone.utc).isoformat(),
  'count':len(cards),'categories':dict(tally),'kinds':dict(kinds),
  'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
  'important':'K-pop variants with kind=synthetic_card_real_group are NOT real photocard releases.',
  'sources':['https://tcgdex.dev/','https://ygoprodeck.com/api-guide/',
   'https://data.mlpmerch.com/kayou-cards/subset/series-1/', 'https://github.com/castdrian/kdapi']}
 (OUT/'sources_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 with (OUT/'cards_catalog.csv').open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.writer(f,delimiter=';');w.writerow(['category','set_name','card_name','card_number','rarity','kind','source','source_url','properties_json'])
  for x in cards:w.writerow([x[k] for k in ('category','set_name','card_name','card_number','rarity','kind','source','source_url')]+[json.dumps(x['properties'],ensure_ascii=False)])
 print('ZAPISANO:',p, '\nZESTAW:',len(cards),dict(tally),'\nTYP:',dict(kinds),'\nSHA256:',manifest['sha256'])
 return p

def main():
 parser=argparse.ArgumentParser(description='Pobierz rzeczywiste katalogi kart i zbuduj wspólną migawkę')
 parser.add_argument('action',choices=['fetch','inspect'])
 parser.add_argument('--pokemon-limit',type=int,default=1100)
 parser.add_argument('--yugioh-limit',type=int,default=2200)
 args=parser.parse_args()
 if args.action=='inspect':
  p=OUT/'sources_manifest.json'
  if not p.exists():parser.error('Najpierw wykonaj fetch')
  manifest=json.loads(p.read_text(encoding='utf-8'))
  print(json.dumps(manifest,ensure_ascii=False,indent=2))
  needed=2000
  print(f'\nGOTOWOSC DO 1 MLN: {"TAK" if manifest.get("count",0)>=needed else "NIE"} ({manifest.get("count",0)}/{needed} wzorow)')
  return
 cards=[]
 cards+=mlp_kayou()
 cards+=pokemon(args.pokemon_limit)
 cards+=yugioh(args.yugioh_limit)
 cards+=kpop()
 write_snapshot(cards)
if __name__=='__main__':main()
