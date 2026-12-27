import os
os.environ.setdefault('DATABASE_URL', 'sqlite:///./test_techwire.db')
os.environ['OFFLINE_MODE'] = '1'
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend import push
from backend.db import Session, migrate
from backend.morning_brief import build, edition, prune, select, zone

migrate()
IST = zone('Asia/Calcutta')
NOW = datetime(2026, 12, 28, 2, 0, tzinfo=timezone.utc)  # 07:30 in India
SUMMARY = ' '.join(['The project describes exactly what changed for developers who use it today.'] * 4)


def story(n, title, *, tech='Rust', source='rust-blog', severity='medium', seen=NOW - timedelta(hours=8), published='2026-12-27', **extra):
    return {'id': f'b{n}', 'release_id': f'r{n}', 'type': 'update', 'technology': tech, 'source_id': source, 'title': title,
            'summary': SUMMARY, 'why_it_matters': '', 'next_action': '', 'source_label': '', 'source_url': f'https://x.test/{n}',
            'fictional': False, 'topic': 'Backend & APIs', 'published_at': published, 'first_seen_at': seen.isoformat(),
            'score': 50, 'intelligence': {'rule_version': 'ai-evidence-v2', 'severity': severity, 'confidence': 'high'}, **extra}


def stories():
    techs = ['Rust', 'Go', 'Python', 'Redis', 'Docker', 'MySQL', 'React', 'Kafka']
    return ([story(i, f'{tech} improves its {word} handling', tech=tech) for i, (tech, word) in
             enumerate(zip(techs, 'memory socket string cluster layer index render topic'.split()))]
            + [story(20 + i, f'{name} API adds {word} for coding agents', tech=name, source='vercel-changelog') for i, (name, word) in
               enumerate(zip(['Vercel', 'Cursor', 'Ollama', 'vLLM', 'Supabase', 'GitHub', 'NVIDIA'],
                             'tracing search batching caching storage review routing'.split()))]
            + [story(40, 'Introducing Claude Opus 9', tech='Anthropic', source='anthropic-news', severity='unknown')])


def test_edition_changes_at_six_local_time():
    assert edition(datetime(2026, 12, 28, 0, 29, tzinfo=timezone.utc), IST)[0] == date(2026, 12, 27)
    day, closes = edition(datetime(2026, 12, 28, 0, 30, tzinfo=timezone.utc), IST)
    assert day == date(2026, 12, 28) and closes == datetime(2026, 12, 28, 0, 30, tzinfo=timezone.utc)
    assert zone('../../etc/passwd') is timezone.utc and zone('Nope/Zone', 330).utcoffset(None) == timedelta(minutes=330)


def test_brief_is_finite_ai_first_and_led_by_the_launch():
    day, closes = edition(NOW, IST)
    chosen = select(stories(), day, closes)
    assert len(chosen) == 10
    assert [item['part'] for item in chosen] == ['ai'] * 5 + ['more'] * 5
    assert chosen[0]['title'] == 'Introducing Claude Opus 9'


def test_brief_leaves_out_weak_late_and_repeated_stories():
    day, closes = edition(NOW, IST)
    rejected = [story(1, 'How Acme uses Rust to cut costs'), story(2, '1.2.3'), story(3, 'Rust fixes a linker fault…'),
                story(4, 'Rust fixes a borrow checker fault', seen=NOW), story(5, 'Rust fixes an old fault', published='2026-12-20'),
                story(6, 'Rust fixes a sample fault', fictional=True), story(7, 'Rust fixes a thin fault', summary='Short.')]
    assert select(rejected, day, closes) == []
    same = [story(1, 'Go fixes CVE-2026-12345 in its parser', tech='Go'), story(2, 'Parser flaw CVE-2026-12345 fixed in Go', tech='Go')]
    assert len(select(same, day, closes)) == 1
    quiet = [story(1, 'Go improves its scheduler', tech='Go', seen=NOW - timedelta(hours=40), published='2026-12-26')]
    assert select(quiet, day, closes)[0]['earlier'] is True
    assert select(quiet, day, closes, previous={'r1'}) == []


def test_edition_is_stable_and_does_not_repeat_yesterday():
    ident, items = f'brief-{uuid4().hex}', stories()
    first = build(ident, items, set(), IST, NOW)
    assert first['date'] == '2026-12-28' and first['next_at'].startswith('2026-12-29T06:00')
    edited = [item | {'id': 'edited', 'title': 'Claude Opus 9 is available'} if item['release_id'] == 'r40' else item for item in items]
    later = build(ident, edited + [story(90, 'Introducing Claude Opus 10', tech='Anthropic', source='anthropic-news')], set(), IST, NOW)
    assert [x['release_id'] for x in later['items']] == [x['release_id'] for x in first['items']]
    assert later['items'][0]['title'] == 'Claude Opus 9 is available'
    withdrawn = build(ident, [item for item in items if item['release_id'] != 'r40'], set(), IST, NOW)
    assert withdrawn['count'] == 9
    tomorrow = build(ident, items, set(), IST, NOW + timedelta(days=1))
    assert not {x['release_id'] for x in tomorrow['items']} & {x['release_id'] for x in first['items']}
    prune(NOW + timedelta(days=9))
    with Session() as db:
        assert not db.execute(text('SELECT 1 FROM morning_briefs WHERE installation_id=:id'), {'id': ident}).first()


@pytest.fixture
def clear():
    with Session.begin() as db:
        db.execute(text('DELETE FROM push_subscriptions'))
        db.execute(text('DELETE FROM push_alerts'))


def subscribe(n=1, hour=7, launches=False, tz='Asia/Calcutta', at=NOW - timedelta(days=1)):
    endpoint = f'https://fcm.googleapis.com/fcm/send/{n}'
    push.subscribe(f'reader-{n}', endpoint, 'p' * 40, 'a' * 20, tz, hour, launches, at)
    return endpoint


def deliver_into(sent, status=201):
    def deliver(subscription, message, ttl):
        sent.append((subscription['endpoint'], message))
        return status
    return deliver


def test_only_real_push_services_are_contacted():
    assert push.allowed_endpoint('https://fcm.googleapis.com/fcm/send/abc')
    assert push.allowed_endpoint('https://wns2-pn1p.notify.windows.com/w/?token=x')
    for url in ('http://fcm.googleapis.com/x', 'https://169.254.169.254/latest', 'https://fcm.googleapis.com.evil.test/x',
                'https://user@fcm.googleapis.com/x', 'https://fcm.googleapis.com:8443/x', 'https://evilnotify.windows.com.test/'):
        assert not push.allowed_endpoint(url), url


def test_one_brief_notification_each_local_morning(clear):
    subscribe(1), subscribe(2, tz='America/New_York')
    sent, run = [], lambda now, status=201: push.run(stories, lambda ident: set(), now, deliver_into(sent, status))
    run(NOW - timedelta(hours=1))
    assert sent == []
    assert run(NOW)['briefs'] == 1 and run(NOW + timedelta(minutes=1))['briefs'] == 0
    assert sent[0][0].endswith('/1') and sent[0][1]['url'] == '/?brief=1'
    assert sent[0][1]['body'] == 'Introducing Claude Opus 9 and 9 more stories'


def test_subscribing_after_the_hour_starts_tomorrow_and_outage_is_not_sent_late(clear):
    sent = []
    subscribe(1, at=NOW)
    push.run(stories, lambda ident: set(), NOW + timedelta(minutes=5), deliver_into(sent))
    subscribe(2)
    push.run(stories, lambda ident: set(), NOW + timedelta(hours=5), deliver_into(sent))
    assert sent == []


def test_failed_sends_retry_and_gone_browsers_are_removed(clear):
    endpoint, sent = subscribe(1), []
    push.run(stories, lambda ident: set(), NOW, deliver_into(sent, 503))
    assert push.run(stories, lambda ident: set(), NOW + timedelta(minutes=1), deliver_into(sent))['briefs'] == 1
    push.run(stories, lambda ident: set(), NOW + timedelta(days=1), deliver_into(sent, 410))
    push.run(lambda: stories() + [story(77, 'Go adds a faster parser', tech='Go', seen=NOW + timedelta(hours=20), published='2026-12-28')],
             lambda ident: set(), NOW + timedelta(days=1, minutes=1), deliver_into(sent, 410))
    with Session() as db:
        assert not db.execute(text('SELECT 1 FROM push_subscriptions WHERE endpoint=:e'), {'e': endpoint}).first()


def test_launch_alerts_are_opt_in_limited_and_quiet_at_night(clear):
    noon = NOW + timedelta(hours=5)
    fresh = [story(60 + i, f'Introducing Claude Opus {i + 5}', tech='Anthropic', source='anthropic-news',
                   seen=noon - timedelta(minutes=9), published='2026-12-28') for i in range(3)]
    old = story(70, 'Introducing Claude Opus 4', tech='Anthropic', source='anthropic-news', seen=noon, published='2026-12-20')
    subscribe(1, launches=True), subscribe(2)
    sent = []
    run = lambda now: push.run(lambda: fresh + [old], lambda ident: set(), now, deliver_into(sent))
    assert run(noon)['alerts'] == 2 and run(noon + timedelta(minutes=1))['alerts'] == 0
    assert all(end.endswith('/1') and message['url'].startswith('/?story=b6') for end, message in sent)
    with Session.begin() as db:
        db.execute(text('DELETE FROM push_alerts'))
    night = datetime(2026, 12, 28, 17, 30, tzinfo=timezone.utc)
    assert push.run(lambda: [story(80, 'Introducing Claude Opus 8', tech='Anthropic', source='anthropic-news', seen=night,
                                   published='2026-12-28')], lambda ident: set(), night, deliver_into(sent))['alerts'] == 0


def test_api_subscription_lifecycle_and_deletion(clear, monkeypatch):
    from backend.main import app
    monkeypatch.setenv('VAPID_PUBLIC_KEY', 'public')
    with TestClient(app) as client:
        headers = {'X-Installation-ID': 'push-reader'}
        assert client.get('/v1/push/config').json() == {'public_key': 'public'}
        assert client.get('/sw.js').headers['cache-control'] == 'no-cache'
        body = {'endpoint': 'https://fcm.googleapis.com/fcm/send/z', 'keys': {'p256dh': 'p' * 40, 'auth': 'a' * 20},
                'timezone': 'Asia/Kolkata', 'brief_hour': 8, 'launches': True}
        assert client.put('/v1/push/subscription', headers=headers, json=body).status_code == 200
        assert client.put('/v1/push/subscription', headers=headers, json=body | {'endpoint': 'https://10.0.0.1/x'}).status_code == 422
        assert client.put('/v1/push/subscription', headers=headers, json=body | {'brief_hour': 3}).status_code == 422
        count = lambda: Session().execute(text('SELECT count(*) FROM push_subscriptions')).scalar()
        client.post('/v1/push/unsubscribe', headers={'X-Installation-ID': 'someone-else'}, json={'endpoint': body['endpoint']})
        assert count() == 1
        brief = client.get('/v1/brief?tz=Asia/Kolkata&offset=330', headers=headers)
        assert brief.status_code == 200 and set(brief.json()) == {'date', 'items', 'count', 'next_at'}
        client.delete('/v1/me', headers=headers)
        assert count() == 0


def test_real_encryption_produces_a_valid_push_request(monkeypatch):
    import base64
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization as s
    encode = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
    key = lambda: ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setenv('VAPID_PRIVATE_KEY', encode(key().private_numbers().private_value.to_bytes(32, 'big')))
    browser = encode(key().public_key().public_bytes(s.Encoding.X962, s.PublicFormat.UncompressedPoint))
    seen = {}

    def post(url, data=None, headers=None, **kwargs):
        seen.update(url=url, data=data, headers=headers)
        return type('Reply', (), {'status_code': 201, 'text': '', 'reason': '', 'headers': {}})()
    monkeypatch.setattr('requests.post', post)
    status = push.send({'endpoint': 'https://fcm.googleapis.com/fcm/send/q', 'p256dh': browser, 'auth': encode(b'0' * 16)},
                       {'title': 'secret words'}, 60)
    assert status == 201 and b'secret words' not in seen['data']
    assert any(name.lower() == 'authorization' and value.startswith('vapid t=') for name, value in seen['headers'].items())
