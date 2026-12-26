import os
import uuid
os.environ['DATABASE_URL']='sqlite:///./test_techwire.db'
from fastapi.testclient import TestClient
from backend.main import app

def test_flow():
    with TestClient(app) as c:
        h={'X-Installation-ID':'test-'+uuid.uuid4().hex}
        assert c.get('/health').json()['mode']=='official-feeds-with-ai-gates'
        assert c.put('/v1/preferences', headers=h, json={}).status_code == 200
        feed=c.get('/v1/feed?section=feed',headers=h).json()['items']
        assert len(feed)==3 and all(x['fictional'] and x['source_url'] is None for x in feed)
        trending=c.get('/v1/feed?section=trending',headers=h).json()['items']
        assert {x['technology'] for x in trending} == {'Kubernetes', 'PHP'}
        assert c.get('/v1/feed?section=ai',headers=h).json()['items'][0]['type']=='model'
        assert not c.get('/v1/feed?section=stack',headers=h).json()['items']
        p=c.get('/v1/preferences',headers=h).json()
        p['follows']=['PHP'];p['onboarded']=True
        assert c.put('/v1/preferences',headers=h,json=p).status_code==200
        stack=c.get('/v1/feed?section=stack',headers=h).json()['items']
        assert len(stack)==1 and stack[0]['technology']=='PHP'
        personal=c.get('/v1/feed?section=feed',headers=h).json()['items']
        assert [x['id'] for x in personal] == [stack[0]['id']]
        # View filters can browse beyond follows without changing saved choices.
        temporary=c.get('/v1/feed?section=feed&technology=Kubernetes',headers=h).json()['items']
        assert len(temporary)==1 and temporary[0]['technology']=='Kubernetes'
        assert {x['technology'] for x in c.get('/v1/feed?section=feed&topic=Kubernetes%20%26%20containers',headers=h).json()['items']} == {'Kubernetes'}
        assert not c.get('/v1/feed?section=stack&technology=Kubernetes',headers=h).json()['items']
        assert c.get('/v1/preferences',headers=h).json()['follows']==['PHP']
        assert {x['technology'] for x in c.get('/v1/feed?section=trending',headers=h).json()['items']} == {'Kubernetes', 'PHP'}
        assert len(c.get('/v1/search?q=Kubernetes',headers=h).json()['stories']) == 1
        p['topics']=['Kubernetes & containers']
        assert c.put('/v1/preferences',headers=h,json=p).status_code==200
        assert {x['technology'] for x in c.get('/v1/feed?section=feed',headers=h).json()['items']} == {'PHP', 'Kubernetes'}
        p['follows']=['PHP','Kubernetes']
        assert c.put('/v1/preferences',headers=h,json=p).status_code==200
        assert {x['technology'] for x in c.get('/v1/feed?section=stack&technology=PHP',headers=h).json()['items']} == {'PHP'}
        assert {x['technology'] for x in c.get('/v1/feed?section=stack',headers=h).json()['items']} == {'PHP','Kubernetes'}
        assert c.put('/v1/bookmarks/demo-php-1',headers=h).status_code==200
        assert len(c.get('/v1/bookmarks',headers=h).json()['items'])==1
        assert c.delete('/v1/bookmarks/demo-php-1',headers=h).status_code==200
        assert not c.get('/v1/bookmarks',headers=h).json()['items']
        assert c.put('/v1/bookmarks/demo-php-1',headers=h).status_code==200
        assert c.delete('/v1/me',headers=h).json()=={'deleted':True}
        assert not c.get('/v1/preferences',headers=h).json()['onboarded']
        assert not c.get('/v1/bookmarks',headers=h).json()['items']
        assert 'TechWatch Privacy Policy' in c.get('/privacy').text
        assert c.post('/admin/ingest-preview',json={'candidates':[]}).status_code==403


def test_new_installation_defaults_can_be_changed_and_empty_values_stay_empty():
    with TestClient(app) as c:
        h = {'X-Installation-ID': 'defaults-' + uuid.uuid4().hex}
        p = c.get('/v1/preferences', headers=h).json()
        assert p['roles'] == ['Software engineer']
        assert p['topics'] == ['Backend & APIs', 'Frontend & Web', 'Cloud infrastructure', 'Security', 'Data & databases']
        assert p['follows'] == ['Python', 'Node.js', 'Java', 'Go', 'AWS', 'Google Cloud', 'Azure', 'Cloudflare', 'Akamai', 'AI models', 'React', 'PostgreSQL', 'Redis', 'MySQL']
        assert p['signals'] == ['Security', 'Breaking changes']
        assert p['alert_delivery'] == 'push'
        catalog = c.get('/v1/catalog').json()
        assert set(p['follows']) <= set(catalog['technologies'])
        assert set(p['topics']) <= set(catalog['topics'])
        p.update(roles=[], topics=[], follows=[], signals=[], alert_delivery='in_app', onboarded=True)
        assert c.put('/v1/preferences', headers=h, json=p).json() == p
        assert c.get('/v1/preferences', headers=h).json() == p
        old = {'roles': [], 'topics': [], 'follows': [], 'signals': [], 'onboarded': True}
        assert c.put('/v1/preferences', headers=h, json=old).json()['alert_delivery'] == 'in_app'
        assert c.get('/v1/preferences', headers=h).json()['roles'] == []


def test_sparse_sections_fill_with_labelled_related_items_without_weakening_filters(monkeypatch):
    from datetime import datetime, timezone, timedelta
    from backend import main
    today = datetime.now(timezone.utc).date()
    def item(index, tech='Other', topic='Backend & APIs', title='Developer release'):
        return {'id': f'item-{index}', 'technology': tech, 'topic': topic, 'type': 'release',
                'title': title, 'summary': 'Official release update for developers.', 'score': 75,
                'published_at': today.isoformat(), 'fictional': False}
    direct_stack = item(0, tech='Python')
    direct_ai = item(1, tech='OpenAI', topic='AI models & APIs', title='AI model release')
    others = [item(i, tech=f'Tool-{i}') for i in range(2, 42)]
    too_old = dict(item(99), published_at=(today - timedelta(days=91)).isoformat())
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: [direct_stack, direct_ai, *others, too_old])
    monkeypatch.setattr(main, 'prefs', lambda ident: main.Preferences(follows=['Python'], topics=['Backend & APIs']))
    with TestClient(app) as c:
        h = {'X-Installation-ID': 'related-fixture'}
        legacy_stack = c.get('/v1/feed?section=stack', headers=h).json()['items']
        assert [x['id'] for x in legacy_stack] == [direct_stack['id']]
        assert not any(x.get('related_fallback') for x in legacy_stack)
        stack = c.get('/v1/feed?section=stack&include_related=true', headers=h).json()['items']
        assert len(stack) == 30 and stack[0]['id'] == direct_stack['id']
        assert all(x.get('related_fallback') for x in stack[1:])
        assert len({x['id'] for x in stack}) == len(stack)
        assert too_old['id'] not in {x['id'] for x in stack}
        ai = c.get('/v1/feed?section=ai&include_related=true', headers=h).json()['items']
        assert [x['id'] for x in ai] == [direct_ai['id']]
        assert not any(x.get('related_fallback') for x in ai)
        filtered = c.get('/v1/feed?section=stack&include_related=true&technology=Python', headers=h).json()['items']
        assert [x['id'] for x in filtered] == [direct_stack['id']]
        filtered_ai = c.get('/v1/feed?section=ai&include_related=true&topic=Backend%20%26%20APIs', headers=h).json()['items']
        assert filtered_ai == []
    monkeypatch.setattr(main, 'prefs', lambda ident: main.Preferences(follows=[], topics=[]))
    with TestClient(app) as c:
        empty_stack = c.get('/v1/feed?section=stack&include_related=true', headers={'X-Installation-ID': 'empty-fixture'}).json()['items']
        assert len(empty_stack) == 30 and all(x.get('related_fallback') for x in empty_stack)


def test_merged_feed_prioritizes_followed_then_labels_topic_and_role_matches(monkeypatch):
    from datetime import datetime, timezone
    from backend import main
    day = datetime.now(timezone.utc).date().isoformat()
    def item(key, technology, topic, score=70):
        return {'id': key, 'technology': technology, 'topic': topic, 'type': 'update',
                'title': key, 'summary': 'Source-backed update.', 'score': score,
                'published_at': day, 'fictional': False}
    followed = item('followed', 'Python', 'Backend & APIs', 30)
    topic = item('topic', 'Other', 'Security', 100)
    role = item('role', 'Other', 'Frontend & Web', 90)
    other = item('other', 'Other', 'Data & databases', 90)
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: [other, role, topic, followed])
    monkeypatch.setattr(main, 'prefs', lambda ident: main.Preferences(follows=['Python'], topics=['Security'], roles=['Software engineer']))
    with TestClient(app) as c:
        h = {'X-Installation-ID': 'merged-feed-test'}
        merged = c.get('/v1/feed?section=stack&personalized_feed=true&include_related=true', headers=h).json()['items']
        assert merged[0]['id'] == 'followed' and not merged[0].get('related_fallback')
        assert {x['id'] for x in merged[1:]} == {'topic', 'role', 'other'}
        assert all(x.get('related_fallback') for x in merged[1:])
        filtered = c.get('/v1/feed?section=stack&personalized_feed=true&include_related=true&technology=Python', headers=h).json()['items']
        assert [x['id'] for x in filtered] == ['followed']
        legacy = c.get('/v1/feed?section=stack&include_related=true', headers=h).json()['items']
        assert legacy[0]['id'] == 'followed' and all(x.get('related_fallback') for x in legacy[1:])


def test_ai_feed_excludes_stale_and_unrelated_stories(monkeypatch):
    from datetime import datetime, timezone, timedelta
    from backend import main
    today = datetime.now(timezone.utc).date()
    def make(ident, title, age, summary='Developer update'):
        return {'id': ident, 'title': title, 'technology': 'GitHub', 'topic': 'CI/CD & Developer tools',
                'type': 'release', 'summary': summary, 'score': 75,
                'published_at': (today - timedelta(days=age)).isoformat(), 'fictional': False}
    fresh = make('fresh', 'GitHub MCP Server 2.3.0', 2)
    stale = make('stale', 'GitHub MCP Server 2.0.0', 91)
    irrelevant = make('irrelevant', 'Laravel security update', 1, 'Credit to OpenAI for the security research.')
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: [fresh, stale, irrelevant])
    monkeypatch.setattr(main, 'prefs', lambda ident: main.Preferences())
    with TestClient(app) as client:
        result = client.get('/v1/feed?section=ai&include_related=true', headers={'X-Installation-ID': 'ai-curation-test'}).json()
    assert [item['id'] for item in result['items']] == ['fresh']


def test_personalized_feed_contains_significant_official_outage_when_not_followed():
    from datetime import datetime, timezone
    from backend import main
    stamp = datetime.now(timezone.utc).date().isoformat()
    event = {'id': 'outage-1', 'title': 'Grafana Cloud outage in Europe', 'technology': 'Grafana Cloud',
             'topic': 'Reliability & observability', 'type': 'incident', 'summary': 'Major regional outage.',
             'score': 75, 'published_at': stamp, 'fictional': False,
             'intelligence': {'rule_version': 'official-status-v2', 'severity': 'medium'}}
    selected = main.merged_personal_feed([event], main.Preferences(follows=['Python'], topics=['Backend & APIs']))
    assert len(selected) == 1 and selected[0]['id'] == 'outage-1' and selected[0]['related_fallback']


def test_personalized_feed_surfaces_big_outage_after_followed_stories():
    from datetime import datetime, timezone
    from backend import main
    stamp = datetime.now(timezone.utc).date().isoformat()
    def item(i):
        return {'id': str(i), 'title': 'Python release', 'technology': 'Python', 'topic': 'Backend & APIs',
                'type': 'release', 'summary': 'A release.', 'score': 75, 'published_at': stamp, 'fictional': False}
    outage = {**item('outage'), 'technology': 'Grafana Cloud', 'topic': 'Reliability & observability',
              'type': 'incident', 'intelligence': {'rule_version': 'official-status-v2', 'severity': 'medium'}}
    result = main.merged_personal_feed([*(item(i) for i in range(8)), outage], main.Preferences(follows=['Python']))
    assert result[5]['id'] == 'outage' and result[5]['related_fallback']


def test_personal_api_responses_are_not_cached_and_large_body_is_rejected():
    with TestClient(app) as client:
        headers = {'X-Installation-ID': 'request-safety-test'}
        response = client.get('/v1/preferences', headers=headers)
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'no-store'
        assert response.headers['x-content-type-options'] == 'nosniff'
        assert response.headers['x-frame-options'] == 'DENY'
        assert response.headers['referrer-policy'] == 'strict-origin-when-cross-origin'
        oversized = client.put('/v1/preferences', headers=headers, content=b'x' * 65537)
        assert oversized.status_code == 413
        assert client.delete('/v1/me', headers=headers).status_code == 200


def test_app_shell_revalidates_after_deployment():
    with TestClient(app) as client:
        response = client.get('/')
        assert response.headers['cache-control'] == 'no-cache'
        conditional = client.get('/', headers={'If-None-Match': response.headers['etag']})
        assert conditional.headers['cache-control'] == 'no-cache'
        assert client.get('/assets/index.html').headers['cache-control'] == 'no-cache'


def test_public_request_limit_applies_to_chunked_body_without_content_length():
    import asyncio
    from backend.request_safety import RequestSafetyMiddleware
    sent = []
    chunks = iter([{'type': 'http.request', 'body': b'a' * 40000, 'more_body': True},
                   {'type': 'http.request', 'body': b'b' * 30000, 'more_body': False}])
    async def inner_app(scope, receive, send):
        raise AssertionError('oversized request must not reach the app')
    async def receive():
        return next(chunks)
    async def send(message):
        sent.append(message)
    scope = {'type': 'http', 'method': 'PUT', 'path': '/v1/preferences', 'headers': []}
    asyncio.run(RequestSafetyMiddleware(inner_app)(scope, receive, send))
    assert sent[0]['status'] == 413


def test_preferences_reject_abnormally_large_lists_and_values():
    with TestClient(app) as client:
        headers = {'X-Installation-ID': 'preference-size-test'}
        assert client.put('/v1/preferences', headers=headers, json={'follows': ['Python'] * 101}).status_code == 422
        assert client.put('/v1/preferences', headers=headers, json={'follows': ['x' * 129]}).status_code == 422
        assert client.put('/v1/preferences', headers=headers, json={'follows': ['Python']}).status_code == 200
        assert client.delete('/v1/me', headers=headers).status_code == 200


def test_explore_counts_match_search_and_include_older_and_cross_technology_stories(monkeypatch):
    from backend import main
    items = [
        {'id': 'a', 'technology': 'Python', 'title': 'Python release', 'summary': 'Update', 'published_at': '2020-01-01', 'fictional': False},
        {'id': 'b', 'technology': 'FastAPI', 'title': 'Python integration', 'summary': 'Update', 'published_at': '2020-01-02', 'fictional': False},
        {'id': 'c', 'technology': 'Go', 'title': 'Go update', 'summary': 'Update', 'published_at': '2020-01-02', 'fictional': False},
        {'id': 'd', 'technology': 'Java', 'title': 'Fiction', 'summary': 'Python', 'published_at': '2020-01-02', 'fictional': True},
    ]
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: [i for i in items if not i['fictional']])
    with TestClient(app) as client:
        data = client.get('/v1/explore').json()['technologies']
        assert data[0] == {'technology': 'Python', 'story_count': 2}
        for entry in data:
            name = entry['technology']
            typed = client.get('/v1/search', params={'q': name}).json()['stories']
            tapped = client.get('/v1/search', params={'technology': name}).json()['stories']
            assert len(typed) == len(tapped) == entry['story_count']
            assert [x['id'] for x in typed] == [x['id'] for x in tapped]


def test_search_prioritizes_title_matches(monkeypatch):
    from backend import main
    def story(ident, title, summary):
        return {'id': ident, 'technology': 'Python', 'title': title, 'summary': summary, 'published_at': '2026-11-30', 'fictional': False}
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: [story('summary', 'Other update', 'Security change'), story('title', 'Security release', 'Details')])
    with TestClient(app) as client:
        assert [s['id'] for s in client.get('/v1/search?q=security').json()['stories']] == ['title', 'summary']


def test_search_browses_technology_keywords_and_matches_multiple_keywords(monkeypatch):
    from backend import main
    items = [
        {'id': 'go', 'technology': 'Go', 'title': 'Go release', 'summary': 'Security fixes for Go.', 'published_at': '2026-11-30', 'fictional': False},
        {'id': 'google', 'technology': 'Google Cloud', 'title': 'Google cloud update', 'summary': 'Go teams use cloud.', 'published_at': '2026-11-30', 'fictional': False},
    ]
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: items)
    with TestClient(app) as client:
        assert set(x['id'] for x in client.get('/v1/search?technology=Go').json()['stories']) == {'go', 'google'}
        assert [x['id'] for x in client.get('/v1/search?q=go%20security').json()['stories']] == ['go']
        assert client.get('/v1/search?technology=NotRegistered').json()['stories'] == []


def test_ai_period_endpoint_orders_model_launch_and_labels_older(monkeypatch):
    from datetime import datetime, timezone, timedelta
    from backend import main
    today = datetime.now(timezone.utc).date()
    def story(ident, title, source, age):
        return {'id': ident, 'title': title, 'source_id': source,
                'technology': 'OpenAI' if source == 'openai-news' else 'GitHub',
                'topic': 'AI models & APIs', 'type': 'update',
                'summary': 'A developer model update is available.', 'score': 50,
                'published_at': (today - timedelta(days=age)).isoformat(), 'fictional': False}
    launch = story('launch', 'Introducing GPT‑6.3 Astra', 'openai-news', 1)
    older = story('older', 'Introducing Claude Agent SDK', 'anthropic-news', 4)
    other = story('other', 'GitHub MCP server security update', 'github-advisories', 0)
    monkeypatch.setattr(main, 'visible_items', lambda demo=False: [other, older, launch])
    monkeypatch.setattr(main, 'prefs', lambda ident: main.Preferences())
    with TestClient(app) as client:
        items = client.get('/v1/feed?section=ai&period=latest&include_related=true', headers={'X-Installation-ID': 'ai-period-test'}).json()['items']
    assert items[0]['id'] == 'launch'
    assert next(item for item in items if item['id'] == 'older')['latest_fallback'] is True
