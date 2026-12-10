"""Zapis pełnych planów odczytu i prostych statystyk do dalszej analizy."""
from __future__ import annotations

import csv
import json
from pathlib import Path


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for x in obj.values():yield from _walk(x)
    elif isinstance(obj, list):
        for x in obj:yield from _walk(x)


def save_explains(output: Path, n: int, mode: str, engine: str, data: dict):
    base=output / 'plany' / str(n) / engine / mode
    base.mkdir(parents=True,exist_ok=True)
    summaries=[]
    for code,record in data.items():
        (base/f'{code}.json').write_text(
            json.dumps(record,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        plan=record['plan']
        stages=[]; indexes=[]; rows=[]
        for node in _walk(plan):
            if 'stage' in node:stages.append(str(node['stage']))
            if 'access_type' in node:stages.append(str(node['access_type']))
            if 'Node Type' in node:stages.append(str(node['Node Type']))
            if 'Plan Rows' in node:rows.append(str(node['Plan Rows']))
            if node.get('key') and isinstance(node.get('key'),str):indexes.append(node['key'])
            if node.get('indexName'):indexes.append(str(node['indexName']))
            if node.get('Index Name'):indexes.append(str(node['Index Name']))
            if 'rows_examined_per_scan' in node:rows.append(node['rows_examined_per_scan'])
        stats=plan.get('executionStats',{}) if isinstance(plan,dict) else {}
        summaries.append({
          'rozmiar_owned_cards':n,'silnik':engine,'indeksy':mode,'scenariusz':code,
          'etapy':' | '.join(dict.fromkeys(stages))[:300],
          'uzyte_indeksy':' | '.join(dict.fromkeys(indexes))[:300],
          'docs_examined':stats.get('totalDocsExamined',''),
          'keys_examined':stats.get('totalKeysExamined',''),
          'mysql_rows_per_scan':' | '.join(map(str,rows))[:300],
          'typ_planu': record.get('plan_type','native'),
        })
    return summaries


def write_plan_summary(output:Path,rows:list):
    if not rows:return
    path=output/'plany_podsumowanie.csv'
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter=';')
        writer.writeheader();writer.writerows(rows)
