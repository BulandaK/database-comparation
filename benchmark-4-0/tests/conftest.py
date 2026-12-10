import json
import pytest
from app import data

@pytest.fixture(autouse=True)
def mini_catalog(monkeypatch,tmp_path):
 cards=[]
 for i in range(1,501):
  category=['Pokemon','My Little Pony','K-pop','Yu-Gi-Oh!'][(i-1)%4]
  cards.append({'category':category,'set_name':f'Seria {category}', 'card_name':'Radiant Eevee' if i==1 else f'Karta testowa {i}',
   'card_number':f'X{i:05d}', 'rarity':'Unknown', 'source':'test_fixture',
   'source_id':f'test:{i}', 'kind':'test_only', 'properties':{'Type':'Test','HP':'90'}})
 catalog=tmp_path/'cards.json';catalog.write_text(json.dumps({'cards':cards}))
 monkeypatch.setenv('KARTY_CATALOG',str(catalog))
 data._catalog_from_path.cache_clear()
 yield
 data._catalog_from_path.cache_clear()
