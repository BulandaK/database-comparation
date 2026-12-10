"""CLI poziom 3/4: 12 lub 24 scenariusze, indeksy i plany odczytów.

Uwaga: reset kasuje wyłącznie dedykowane dane projektu w cards_bench.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from .backends import BACKENDS as SQL_MONGO_BACKENDS, ROOT
from .level4_partner import Postgres4Backend, Redis4Backend

BACKENDS = {**SQL_MONGO_BACKENDS, "postgresql": Postgres4Backend, "redis": Redis4Backend}
from .benchmark import SCENARIOS, SCENARIOS_3, run_scenario
from .data import params, catalog_sha256, catalog_path
from .explain_reports import save_explains, write_plan_summary

load_dotenv(ROOT / '.env')


def engines_arg(text):
    names=[x.strip().lower() for x in text.split(',') if x.strip()]
    if not names or len(names)!=len(set(names)) or any(x not in BACKENDS for x in names):
        raise argparse.ArgumentTypeError('Silniki: mysql,mongodb,postgresql,redis')
    return names


def sizes_arg(text):
    try:
        sizes=[int(x) for x in text.split(',')]
        if not sizes or len(set(sizes))!=len(sizes):raise ValueError('brak rozmiarów lub powtórzenia')
        for n in sizes:params(n)
        return sizes
    except (ValueError,TypeError) as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def modes_arg(text):
    items=[x.strip().lower() for x in text.split(',') if x.strip()]
    if not items or len(set(items))!=len(items) or any(x not in ('baseline','optimized') for x in items):
        raise argparse.ArgumentTypeError('Indeksy: baseline,optimized')
    return items


def warm_up(backend, level):
    """Przykładowe zapytania bez pomiaru, powtarzane po każdej zmianie indeksów."""
    backend.fetch_offer(1)
    backend.list_seller(1,20)
    backend.count_filtered(1,5000,20000)
    if level==4:
        from .data import tpl_set
        backend.cheapest_active(5000,20000,20)
        backend.list_owner(1,20)
        backend.list_set_templates(tpl_set(1),20)


def run(args):
    from .reports import make_reports
    scenarios=SCENARIOS if args.level==4 else SCENARIOS_3
    modes=args.index_modes if args.level==4 else ['baseline']
    output=Path(args.output) if args.output else ROOT/'wyniki'/datetime.now().strftime('pomiar_%Y%m%d_%H%M%S')
    output.mkdir(parents=True,exist_ok=True)
    csv_path=output/'pomiary.csv'
    columns=['silnik','rozmiar_owned_cards','indeksy','scenariusz','crud','opis','proba',
             'czas_ms','liczba_rekordow','weryfikacja','uwagi']
    meta={
      'poziom':args.level,'engines':args.engines,'sizes':args.sizes,'index_modes':modes,
      'repeats':args.repeats,'batch_size':args.batch_size,'scenarios':len(scenarios),
      'katalog':str(catalog_path()),'katalog_sha256':catalog_sha256(),
      'versions':{},
      'platform':platform.platform(),'python':sys.version.split()[0],
      'utc_generated':datetime.now(timezone.utc).isoformat(),
      'note':('Czas operacji z klienta Python, z transferem i commit dla SQL. '
              'Ładowanie, tworzenie indeksów, EXPLAIN, weryfikacja i reset poza pomiarem. '
              'Kolejność baseline -> optimized, z rozgrzewką; możliwy efekt cache. '
              'PK/FK/UNIQUE SQL, _id MongoDB i podstawowe ZSET Redis pozostają w baseline. '
              'Redis nie ma natywnego EXPLAIN: raport Redis dokumentuje plan aplikacji. '
              'Redis AOF everysec ma inna gwarancje trwalosci niz SQL COMMIT.'),
    }
    (output/'metadane.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
    plans=[]
    with csv_path.open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=columns,delimiter=';')
        writer.writeheader()
        for n in args.sizes:
            print(f'\n=== Rozmiar: {n:,} egzemplarzy, oferty: {n//5:,} ===',flush=True)
            for name in args.engines:
                print(f'\n[{name}] Łączenie i RESET dedykowanej cards_bench...',flush=True)
                backend=BACKENDS[name]()
                try:
                    if hasattr(backend, 'server_version'):
                        meta['versions'][name] = backend.server_version()
                        (output/'metadane.json').write_text(
                            json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
                    backend.reset()
                    start_load=time.monotonic()
                    backend.load(n,args.batch_size)
                    print(f'[{name}] Załadowano w {time.monotonic()-start_load:.1f} s (poza pomiarem).',flush=True)
                    for mode in modes:
                        print(f'\n[{name}] Wariant indeksów: {mode}',flush=True)
                        backend.set_index_mode(mode)
                        index_dir=output/'plany'/str(n)/name/mode
                        index_dir.mkdir(parents=True,exist_ok=True)
                        (index_dir/'indeksy.json').write_text(json.dumps(
                            backend.list_index_metadata(),indent=2,ensure_ascii=False,default=str),encoding='utf-8')
                        warm_up(backend,args.level)
                        if args.level==4 and not args.no_explain:
                            plans.extend(save_explains(output,n,mode,name,backend.explain_reads()))
                        for sc in scenarios:
                            for trial in range(1,args.repeats+1):
                                rec=run_scenario(backend,sc,n,trial)
                                rec['indeksy']=mode
                                writer.writerow(rec);f.flush()
                                print(f'  {mode:<9} {sc.code} {trial}/{args.repeats}: '
                                      f'{rec["czas_ms"]:.3f} ms  [OK]',flush=True)
                finally:
                    backend.close()
    write_plan_summary(output,plans)
    summary=make_reports(csv_path)
    print(f'\nKONIEC: {csv_path}\nPodsumowanie: {summary}\nWykresy i plany: {output}',flush=True)


def main():
    p=argparse.ArgumentParser(description='Karty: MySQL, MongoDB, PostgreSQL, Redis - zakres 3.0/4.0')
    sub=p.add_subparsers(dest='action',required=True)
    for name in ('smoke','run'):
        a=sub.add_parser(name,help='Wykonaj testy kontrolne' if name=='smoke' else 'Pełny benchmark')
        a.add_argument('--level',type=int,choices=(3,4),default=4)
        a.add_argument('--engines',type=engines_arg,default=['mysql','mongodb','postgresql','redis'])
        a.add_argument('--index-modes',type=modes_arg,default=['baseline','optimized'])
        a.add_argument('--batch-size',type=int,default=1000)
        a.add_argument('--no-explain',action='store_true',help='Nie generuj planów zapytań')
        a.add_argument('--output',type=str)
        if name=='smoke':
            a.add_argument('--size',type=int,default=5000)
        else:
            a.add_argument('--sizes',type=sizes_arg,default=[10000,100000,1000000])
            a.add_argument('--repeats',type=int,default=3)
    a=sub.add_parser('list',help='Wypisz wszystkie scenariusze CRUD z opisem')
    a.add_argument('--level',type=int,choices=(3,4),default=4)
    a=sub.add_parser('compare',help='Połącz różne pomiary czterech silników z tym samym katalogiem')
    a.add_argument('--folders',nargs='+',required=True,help='Foldery zawierające pomiary.csv')
    a.add_argument('--output',type=Path)
    a=sub.add_parser('charts',help='Utwórz ponownie wykresy na podstawie pomiary.csv')
    a.add_argument('--csv',type=Path,required=True)
    args=p.parse_args()
    if args.action=='list':
        rows=SCENARIOS if args.level==4 else SCENARIOS_3
        for sc in rows:
            print(f'{sc.code:>2}  {sc.operation:<6} {sc.description:<66} {sc.affected}')
        print(f'Razem: {len(rows)} scenariuszy')
        return
    if args.action=='compare':
        from .compare_results import compare_runs
        print('Zestawienie:',compare_runs(args.folders,args.output));return
    if args.action=='charts':
        from .reports import make_reports
        print('Zapisano:',make_reports(args.csv));return
    if args.action=='smoke':
        params(args.size)
        args.sizes=[args.size];args.repeats=1
    if args.repeats<1 or args.batch_size<1:p.error('repeats i batch-size muszą być > 0')
    run(args)

if __name__=='__main__':main()
