"""Jedno archiwum danych + formatów dla osoby robiącej PostgreSQL/Redis."""
from __future__ import annotations
import argparse,zipfile
from pathlib import Path
from .data import ROOT
from .export import export

def main():
 p=argparse.ArgumentParser();p.add_argument('--size',type=int,default=10000)
 a=p.parse_args();folder=export(a.size)
 dest=ROOT/'shared'/f'PRZEKAZ_KOLEGA_{a.size}.zip'
 files=list(folder.rglob('*'))+[ROOT/'shared/catalog/cards_catalog.json',
       ROOT/'shared/catalog/sources_manifest.json',ROOT/'shared/catalog/cards_catalog.csv',
       ROOT/'sql/mysql.sql',ROOT/'sql/postgresql.sql',ROOT/'README.md']
 with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for f in files:
   if f.is_file():z.write(f,f.relative_to(ROOT))
 print('GOTOWE:',dest)
if __name__=='__main__':main()
