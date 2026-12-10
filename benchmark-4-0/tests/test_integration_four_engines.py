"""Offline regression tests for the unified team project (no Docker required)."""
from pathlib import Path
import csv
import json
from app import cli
from app.benchmark import SCENARIOS, run_scenario
from app.level4_partner import Postgres4Backend, Redis4Backend
from app.data import SQL_FIELDS
from app.explain_reports import save_explains, write_plan_summary
from test_scenarios import FakeBackend


def test_four_adapters_and_24_scenarios():
    assert set(cli.BACKENDS) == {'mysql', 'mongodb', 'postgresql', 'redis'}
    assert len(SCENARIOS) == 24
    assert {s.code[0] for s in SCENARIOS} == set('CRUD')
    assert all(sum(x.code[0] == letter for x in SCENARIOS) == 6 for letter in 'CRUD')
    required = ('insert_collections', 'fetch_collection', 'delete_collections',
                'insert_price_history', 'fetch_history', 'delete_price_history',
                'insert_owned', 'fetch_owned', 'delete_owned', 'cheapest_active',
                'list_owner', 'list_set_templates', 'update_owned_conditions',
                'restore_owned_conditions', 'rename_collections', 'restore_collection_names',
                'update_offer_both', 'set_index_mode', 'list_index_metadata', 'explain_reads')
    for klass in (Postgres4Backend, Redis4Backend):
        assert all(callable(getattr(klass, name, None)) for name in required)


def test_all_24_scenarios_independent_of_engine_for_four_names():
    for engine in ('mysql', 'mongodb', 'postgresql', 'redis'):
        obj = FakeBackend(5000)
        obj.engine = engine
        for sc in SCENARIOS:
            record = run_scenario(obj, sc, 5000, trial=1)
            assert record['silnik'] == engine
            assert record['weryfikacja'] == 'OK'


def test_postgres_schema_has_same_twelve_tables():
    from app.level4_partner import Postgres4Backend
    path = Path(__file__).parents[1] / 'sql/postgresql.sql'
    text = path.read_text().lower()
    for name in SQL_FIELDS:
        assert f'create table if not exists {name}' in text


def test_explain_export_accepts_postgres_plan_list_and_redis_manual_plan(tmp_path):
    post = save_explains(tmp_path, 5000, 'optimized', 'postgresql', {
        'R1': {
            'query': 'SELECT 1',
            'plan_type': 'postgresql_explain_analyze',
            'plan': [{'Plan': {'Node Type': 'Index Scan', 'Index Name': 'idx_test', 'Plan Rows': 1}}],
        },
    })
    redis = save_explains(tmp_path, 5000, 'baseline', 'redis', {
        'R1': {'query': ['HMGET'], 'plan': {'stage': 'APP_MANUAL_PLAN'},
               'plan_type': 'redis_manual_command_plan'},
    })
    write_plan_summary(tmp_path, post + redis)
    csv_path = tmp_path / 'plany_podsumowanie.csv'
    with csv_path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f, delimiter=';'))
    assert len(rows) == 2
    assert 'Index Scan' in rows[0]['etapy']
    assert 'idx_test' in rows[0]['uzyte_indeksy']
    assert rows[1]['typ_planu'] == 'redis_manual_command_plan'


def test_redis_has_padded_numeric_id_tie_break():
    assert Redis4Backend._member(9) < Redis4Backend._member(10)
    assert Redis4Backend._member(14_000_000_001) < Redis4Backend._member(14_000_000_002)
