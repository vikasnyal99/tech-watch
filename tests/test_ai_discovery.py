import json
from datetime import datetime, timezone, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import backend.ai_discovery as discovery
import backend.db as db


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    engine = create_engine('sqlite:///' + str(tmp_path / 'test.db'))
    session = sessionmaker(bind=engine)
    monkeypatch.setattr(db, 'engine', engine)
    monkeypatch.setattr(discovery, 'engine', engine)
    monkeypatch.setattr(discovery, 'Session', session)
    db.migrate()
    return session


def test_slots_are_idempotent_and_costs_include_search(isolated):
    stamp = datetime(2026, 11, 29, 8, 30, tzinfo=timezone.utc)
    ident = discovery.reserve_run(stamp)
    assert ident
    assert discovery.reserve_run(stamp + timedelta(hours=1)) is None
    body = {'usage': {'input_tokens': 8000, 'output_tokens': 1500}, 'output': [{'type': 'web_search_call'}]}
    discovery.settle_run(ident, body=body)
    with isolated() as session:
        run = session.execute(text('SELECT * FROM ai_discovery_runs')).mappings().one()
        budget = session.execute(text('SELECT * FROM ai_budget_months')).mappings().one()
    assert run['spent_microusd'] == 11750
    assert budget['spent_microusd'] == 11750
    assert budget['reserved_microusd'] == 0
    assert run['search_calls'] == 1


def test_discovery_runs_only_at_eight_and_fourteen_ist():
    assert discovery.discovery_due(datetime(2026, 11, 29, 2, 30, tzinfo=timezone.utc))
    assert discovery.discovery_due(datetime(2026, 11, 29, 8, 30, tzinfo=timezone.utc))
    assert not discovery.discovery_due(datetime(2026, 11, 29, 7, 59, tzinfo=timezone.utc))
    assert not discovery.discovery_due(datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    assert discovery.slot_for(datetime(2026, 11, 29, 8, 30, tzinfo=timezone.utc)).startswith('2026-11-29T08:30')


def test_manual_sweep_has_its_own_slot_and_budget_reservation(isolated):
    stamp = datetime(2026, 11, 29, 11, 45, tzinfo=timezone.utc)
    ident = discovery.reserve_run(stamp, manual=True)
    assert ident
    with isolated() as session:
        row = session.execute(text('SELECT slot,reserved_microusd FROM ai_discovery_runs')).one()
    assert row.slot.endswith('-manual')
    assert row.reserved_microusd == 240_000
    discovery.settle_run(ident, error='timeout')
    with isolated() as session:
        assert session.execute(text('SELECT spent_microusd FROM ai_discovery_runs')).scalar_one() == 240_000


def test_aws_security_bulletin_plain_heading_and_date_are_extracted():
    from backend.discovery_intake import extract_official
    today = datetime.now(timezone.utc).date()
    html = (f'<title>CVE-2026-12345 - AWS component bulletin</title><main>'
            f'<p>Bulletin ID: 2026-123-AWS Publication Date: {today:%m/%d/%Y} 10:00 AM PST</p>'
            '<p>The component contains a security issue affecting authenticated users. '
            'AWS has released a patched version and recommends upgrading immediately.</p></main>')
    title, excerpt, published = extract_official(html, 'aws-security')
    assert title == 'CVE-2026-12345 - AWS component bulletin'
    assert 'patched version' in excerpt
    assert published == today.isoformat()


def test_aws_whats_new_extracts_visible_publication_date():
    from backend.discovery_intake import extract_official
    today = datetime.now(timezone.utc).date()
    html = (f'<main><h1>Announcing a new developer feature</h1>'
            f'<div class="wn-body">Posted on: {today:%b} {today.day}, {today:%Y}</div>'
            '<p>The official announcement describes a new developer feature and '
            'explains its availability and use for engineering teams in detail.</p></main>')
    title, excerpt, published = extract_official(html, 'aws-news')
    assert published == today.isoformat()
    assert 'developer feature' in title and 'engineering teams' in excerpt


def test_discovery_budget_and_unknown_usage_are_conservative(isolated, monkeypatch):
    monkeypatch.setattr(discovery, 'DISCOVERY_CAP', discovery.RESERVATION)
    stamp = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
    ident = discovery.reserve_run(stamp)
    discovery.settle_run(ident, error='timeout')
    assert discovery.reserve_run(stamp + timedelta(hours=6)) is None
    with isolated() as session:
        assert session.execute(text('SELECT spent_microusd FROM ai_discovery_runs')).scalar_one() == discovery.RESERVATION


def test_candidates_are_only_recorded_not_published(isolated):
    ident = discovery.reserve_run(datetime(2026, 11, 29, 12, tzinfo=timezone.utc))
    story = {key: '' for key in discovery.FIELDS}
    story.update(title='Example release', source_url='https://example.com/news', technology='Example')
    body = {'status': 'completed', 'output': [{'content': [{'type': 'output_text', 'text': json.dumps({'stories': [story]})}]}]}
    discovery.save_candidates(ident, body)
    with isolated() as session:
        assert session.execute(text('SELECT count(*) FROM ai_discovery_candidates')).scalar_one() == 1
        assert session.execute(text('SELECT count(*) FROM tech_briefs')).scalar_one() == 0
        assert session.execute(text('SELECT count(*) FROM processing_jobs')).scalar_one() == 0


def test_bedrock_discovery_uses_iam_transport_without_openai_key(isolated, monkeypatch):
    import backend.bedrock_transport as transport
    monkeypatch.setenv('AI_ENABLED', '1')
    monkeypatch.setenv('AI_PROVIDER', 'bedrock')
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('OPENAI_DISCOVERY_API_KEY', raising=False)
    monkeypatch.delenv('OFFLINE_MODE', raising=False)
    calls = []
    def request(payload, timeout):
        calls.append(payload)
        return {'status': 'completed', 'usage': {'input_tokens': 100, 'output_tokens': 20},
                'output': [{'type': 'web_search_call'}, {'type': 'message', 'content': [
                    {'type': 'output_text', 'text': json.dumps({'stories': []})}]}]}
    monkeypatch.setattr(transport, 'create_response', request)
    monkeypatch.setattr(discovery, 'MODEL', 'global.openai.gpt-6-luna')
    assert discovery.run_discovery(datetime(2026, 12, 2, 2, 30, tzinfo=timezone.utc)) == 'succeeded'
    assert calls[0]['model'] == 'global.openai.gpt-6-luna'
    assert calls[0]['tools'][0]['external_web_access'] is False


@pytest.mark.parametrize('status,spent', [(401, 0), (500, discovery.RESERVATION)])
def test_refused_key_does_not_exhaust_discovery_budget(isolated, monkeypatch, status, spent):
    import httpx
    monkeypatch.setenv('AI_ENABLED', '1')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    for name in ('AI_PROVIDER', 'OFFLINE_MODE'):
        monkeypatch.delenv(name, raising=False)
    request = httpx.Request('POST', 'https://api.openai.com/v1/responses')
    monkeypatch.setattr(discovery.httpx, 'post', lambda *a, **kw: httpx.Response(status, request=request))
    assert discovery.run_discovery(datetime(2026, 12, 2, 2, 30, tzinfo=timezone.utc)) == 'failed'
    with isolated() as session:
        run = session.execute(text('SELECT spent_microusd,error FROM ai_discovery_runs')).one()
        budget = session.execute(text('SELECT spent_microusd,reserved_microusd FROM ai_budget_months')).one()
    assert tuple(run) == (spent, f'HTTPStatusError:{status}')
    assert tuple(budget) == (spent, 0)
