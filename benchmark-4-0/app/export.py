"""Eksport dokładnie tych samych logicznych rekordów do plików CSV/JSONL.
Gotowy wejściowy dataset dla Postgresa, Redisa i niezależnej aplikacji Java.
"""
from __future__ import annotations
import argparse,csv,hashlib,json
from datetime import datetime,timezone
from pathlib import Path
from .data import ROOT, SQL_FIELDS, iter_tables, params, catalog_sha256

def export(size:int,output:Path|None=None):
 params(size)
 root=output or ROOT/'shared/datasets'/f'size_{size}'
 root.mkdir(parents=True,exist_ok=True)
 meta={'size_owned_cards':size,'catalog_sha256':catalog_sha256(), 'created_utc':datetime.now(timezone.utc).isoformat(),
       'format':'CSV utf-8-sig ; header + JSONL utf-8; primary keys are stable', 'tables':{}}
 for name,rows in iter_tables(size):
  path=root/(name+'.csv');jpath=root/(name+'.jsonl');cnt=0
  with path.open('w',newline='',encoding='utf-8-sig') as f, jpath.open('w',encoding='utf-8') as jf:
   w=csv.DictWriter(f,fieldnames=SQL_FIELDS[name],delimiter=';');w.writeheader()
   for r in rows:
    w.writerow({k:r[k] for k in SQL_FIELDS[name]});jf.write(json.dumps({k:r[k] for k in SQL_FIELDS[name]},ensure_ascii=False)+'\n');cnt+=1
  meta['tables'][name]={'rows':cnt,'csv_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
  print(f'{name}: {cnt:,}')
 (root/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Eksport gotowy:',root)
 return root

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--size',type=int,default=10000)
 parser.add_argument('--output',type=Path)
 a=parser.parse_args();export(a.size,a.output)
if __name__=='__main__':main()
