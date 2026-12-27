from pathlib import Path
from datetime import datetime, timedelta, timezone
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import backend.db as db
import backend.engine as pipeline
import backend.main as main
import backend.ai_budget as ai_budget
from backend.ai_budget import BudgetUnavailable
from backend.fetcher import check_url
from backend.python_source import discover_releases, parse_release
from backend.rss_source import parse_feed, score, canonical_url, SOURCES, DISABLED_BY_DEFAULT
from backend.special_sources import (parse_anthropic_news, article_excerpt,
                                     parse_github_advisories, parse_kernel_releases,
                                     parse_kafka_blog, parse_mysql_tags, parse_nginx_security_news)
from backend.data import TECHNOLOGIES
from backend.feed_selection import importance
from backend.service_health import parse_status_page, parse_aws_events, parse_google_events, parse_azure_feed, PROVIDERS
from backend.intelligence import analyze, verify, AnalysisError
from backend.intelligence import configured as ai_configured, eligible as ai_eligible
from backend.publication_policy import routine_auto_publishable, needs_second_check, verified_auto_publishable


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    database = create_engine(f"sqlite:///{tmp_path / 'engine.db'}", connect_args={'check_same_thread': False})
    sessions = sessionmaker(bind=database)
    for module in (db, pipeline, ai_budget):
        monkeypatch.setattr(module, 'engine', database)
        monkeypatch.setattr(module, 'Session', sessions)
    monkeypatch.setattr(main, 'Session', sessions)
    db.migrate()
    yield sessions
    database.dispose()


def drain():
    for _ in range(20):
        if not pipeline.run_once():
            return
    raise AssertionError('job queue did not drain')


def count(sessions, table):
    with sessions() as session:
        return session.execute(text(f'SELECT count(*) FROM {table}')).scalar_one()


def test_urgent_jobs_preempt_older_routine_work(isolated_db):
    with isolated_db.begin() as session:
        pipeline.enqueue(session, 'fetch-index', {'source_id': 'aws-news'}, 'routine-poll')
        pipeline.enqueue(session, 'fetch-index', {'source_id': 'aws-security'}, 'urgent-poll')
        pipeline.enqueue(session, 'analyze-brief', {'revision_id': 'rev-urgent', 'urgent': True}, 'urgent-ai')
        pipeline.enqueue(session, 'verify-brief', {'revision_id': 'rev-verify'}, 'urgent-verify')
    assert [pipeline.claim_job()['kind'] for _ in range(4)] == [
        'verify-brief', 'analyze-brief', 'fetch-index', 'fetch-index']


def test_fresh_source_discovery_precedes_routine_ai_backlog(isolated_db):
    with isolated_db.begin() as session:
        pipeline.enqueue(session, 'analyze-brief', {'revision_id': 'routine'}, 'routine-ai')
        pipeline.enqueue(session, 'fetch-index', {'source_id': 'go-blog'}, 'go-poll')
    assert pipeline.claim_job()['kind'] == 'fetch-index'


def test_published_items_not_cut_off_before_trending_ranking(isolated_db):
    stamp = pipeline.now()
    with isolated_db.begin() as session:
        for number in range(151):
            release = f'r-{number}'
            revision = f'v-{number}'
            session.execute(text("INSERT INTO technology_releases (id,technology,version,source_id,canonical_url,release_type,published_at,latest_hash,created_at,updated_at) "
                                 "VALUES (:id,'Python',:version,'python-blog',:url,'update',:published,'hash',:stamp,:stamp)"),
                            {'id': release, 'version': f'rss-{number}', 'url': f'https://blog.python.org/{number}',
                             'published': f'2026-11-{12 if number else 11:02d}', 'stamp': stamp})
            session.execute(text("INSERT INTO release_revisions (id,release_id,content_hash,raw_text,created_at) "
                                 "VALUES (:id,:release,'hash','source',:stamp)"),
                            {'id': revision, 'release': release, 'stamp': stamp})
            session.execute(text("INSERT INTO tech_briefs (id,release_id,revision_id,title,summary,why_it_matters,next_action,score,status,fictional,source_label,source_url,created_at,updated_at) "
                                 "VALUES (:id,:release,:revision,:title,'Summary','Why','Check source',:score,'published',0,'Python',:url,:stamp,:stamp)"),
                            {'id': f'b-{number}', 'release': release, 'revision': revision,
                             'title': 'Python security release' if number == 0 else f'Python community update {number}',
                             'score': 95 if number == 0 else 30, 'url': f'https://blog.python.org/{number}', 'stamp': stamp})
    assert len(pipeline.published_items()) == 151
    assert any(item['id'] == 'b-0' for item in pipeline.published_items())


def test_breaking_alert_requires_read_or_dismissal_not_swipe(isolated_db):
    pipeline.seed_source('python-fixture', 'fixture_python', True)
    pipeline.schedule_due(); drain()
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with isolated_db.begin() as session:
        session.execute(text('UPDATE technology_releases SET published_at=:stamp'), {'stamp': stamp})
        session.execute(text("UPDATE tech_briefs SET fictional=0,intelligence_json=:analysis,source_url='https://www.python.org/downloads/'"),
                        {'analysis': json.dumps({'rule_version': 'editorial-evidence-v1', 'severity': 'critical'})})
    headers = {'X-Installation-ID': uuid.uuid4().hex}
    with TestClient(main.app) as client:
        first = client.get('/v1/alerts', headers=headers).json()
        assert first['count'] == 1
        event_id = first['items'][0]['id']
        assert first['items'][0]['importance'] == 110
        assert client.put(f'/v1/events/{event_id}/engagement', json={'state': 'seen'}, headers=headers).status_code == 200
        second = client.get('/v1/alerts', headers=headers).json()
        assert second['count'] == 1 and second['items'][0]['seen'] is True
        assert client.put(f'/v1/events/{event_id}/engagement', json={'state': 'read'}, headers=headers).status_code == 200
        assert client.get('/v1/alerts', headers=headers).json()['count'] == 0
        assert client.put(f'/v1/events/{event_id}/engagement', json={'state': 'invalid'}, headers=headers).status_code == 422
        assert client.put('/v1/events/missing/engagement', json={'state': 'read'}, headers=headers).status_code == 404
        assert client.delete('/v1/me', headers=headers).status_code == 200
        assert client.get('/v1/alerts', headers=headers).json()['count'] == 1


def test_recorded_python_release_reaches_personalized_feed(isolated_db):
    pipeline.seed_source('python-fixture', 'fixture_python', True)
    assert pipeline.schedule_due() == 1
    drain()
    assert count(isolated_db, 'technology_releases') == 1
    assert count(isolated_db, 'release_revisions') == 1
    assert count(isolated_db, 'release_facts') == 1
    assert count(isolated_db, 'tech_briefs') == 1
    assert len(pipeline.published_items()) == 1
    item = pipeline.published_items()[0]
    assert item['fictional'] is True and item['source_url'] is None
    assert pipeline.event_detail(item['id'])['facts'][0]['evidence_excerpt'].startswith('Python 3.99.0')
    with TestClient(main.app) as client:
        headers = {'X-Installation-ID': uuid.uuid4().hex}
        preferences = client.get('/v1/preferences', headers=headers).json()
        preferences['follows'] = ['Python']
        assert client.put('/v1/preferences', headers=headers, json=preferences).status_code == 200
        stack = client.get('/v1/feed?section=stack', headers=headers).json()['items']
        assert stack[0]['id'] == item['id']
        assert stack[0]['summary'] == item['summary']
    pipeline.manual_recheck('python-fixture')
    drain()
    assert count(isolated_db, 'release_revisions') == 1
    assert count(isolated_db, 'tech_briefs') == 1


def test_changed_release_creates_revision_not_duplicate(isolated_db, monkeypatch):
    pipeline.seed_source('python-fixture', 'fixture_python', True)
    pipeline.schedule_due(); drain()
    original = pipeline.get_html
    changed = (Path(__file__).parents[1] / 'fixtures/python_source/release.html').read_text().replace(
        'source-to-feed pipeline.', 'source-to-feed pipeline and revision handling.')
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (changed, 200, None, None) if not kw.get('index') else original(source, url, **kw))
    pipeline.manual_recheck('python-fixture'); drain()
    assert count(isolated_db, 'technology_releases') == 1
    assert count(isolated_db, 'release_revisions') == 2
    assert count(isolated_db, 'tech_briefs') == 2
    assert len(pipeline.published_items()) == 1


def test_live_source_requires_admin_review(isolated_db, monkeypatch):
    pipeline.seed_source('python-live', 'python_downloads', True)
    index = (Path(__file__).parents[1] / 'fixtures/python_source/downloads.html').read_text()
    release = (Path(__file__).parents[1] / 'fixtures/python_source/release.html').read_text()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (index if kw.get('index') else release, 200, None, None))
    pipeline.schedule_due(); drain()
    assert not pipeline.published_items()
    queued = pipeline.review_queue()
    assert len(queued) == 1 and queued[0]['status'] == 'review_required'
    monkeypatch.setenv('ADMIN_TOKEN', 'local-test-token')
    with TestClient(main.app) as client:
        assert client.get('/admin/review-queue').status_code == 403
        headers = {'X-Admin-Token': 'local-test-token'}
        assert len(client.get('/admin/review-queue', headers=headers).json()['items']) == 1
        assert client.post(f"/admin/review/{queued[0]['id']}/publish", headers=headers).status_code == 200
    assert len(pipeline.published_items()) == 1
    assert pipeline.published_items()[0]['source_url'].startswith('https://www.python.org/')


def test_parser_failure_never_publishes(isolated_db, monkeypatch):
    pipeline.seed_source('python-fixture', 'fixture_python', True)
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: ('<html>changed structure</html>', 200, None, None))
    pipeline.schedule_due(); drain()
    assert count(isolated_db, 'technology_releases') == 0
    assert count(isolated_db, 'tech_briefs') == 0
    with isolated_db() as session:
        job = session.execute(text("SELECT status,last_error FROM processing_jobs WHERE kind='fetch-index'")).first()
    assert job[0] == 'pending' and 'no Python release links' in job[1]


def test_python_parser_and_url_guard():
    html = (Path(__file__).parents[1] / 'fixtures/python_source/downloads.html').read_text()
    links = discover_releases(html)
    assert [(x.version, x.url) for x in links] == [('3.99.0', 'https://www.python.org/downloads/release/python-3990/')]
    release_html = (Path(__file__).parents[1] / 'fixtures/python_source/release.html').read_text()
    release = parse_release(release_html, links[0].url, links[0].version)
    assert release.version == '3.99.0' and 'fictional' in release.evidence
    official_shape = '<article class="text"><header class="article-header"><h1>Python 3.15.2</h1></header><p>Release date: Oct. 25, 2026</p><h2>Maintenance release</h2><p>Python 3.15.2 is an expedited security release with verified changes documented on the official page.</p><h2>Security content in this release</h2><ul><li>CVE-2026-115557: Distrust compromised intermediate CA keys.</li></ul></article>'
    parsed = parse_release(official_shape, 'https://www.python.org/downloads/release/python-3152/', '3.15.2')
    assert parsed.release_type == 'security' and parsed.published_at == '2026-10-25'
    assert parsed.evidence.startswith('CVE-2026-115557')
    check_url(links[0].url, resolver=lambda host: True)
    with pytest.raises(ValueError):
        check_url('https://127.0.0.1/admin', resolver=lambda host: True)
    with pytest.raises(ValueError):
        check_url('https://www.python.org.evil.test/downloads/', resolver=lambda host: True)


def test_official_rss_deduplicates_ranks_and_requires_review(isolated_db, monkeypatch):
    xml = '''<rss version="2.0"><channel><title>GitHub Changelog</title>
    <item><title>Security release for Actions</title><link>https://blog.github.com/changelog/security-release/</link>
    <description>GitHub Actions changes the default event policy for public repositories. Workflows using pull_request_target will be blocked unless an applicable policy explicitly allows the event.</description>
    <pubDate>Mon, 02 Nov 2026 10:00:00 GMT</pubDate></item>
    <item><title>Security release for Actions</title><link>https://blog.github.com/changelog/security-release/</link>
    <description>GitHub Actions changes the default event policy for public repositories. Workflows using pull_request_target will be blocked unless an applicable policy explicitly allows the event.</description></item>
    <item><title>Fake external</title><link>https://evil.test/news</link><description>Do not use.</description></item>
    </channel></rss>'''
    assert len(parse_feed(xml, 'https://blog.github.com/changelog/feed/')) == 1
    assert score('Critical security advisory', 'security', '2026-11-02') > score('Weekly podcast', 'update', '2026-11-02')
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    pipeline.manual_recheck('github-changelog'); drain()
    assert count(isolated_db, 'technology_releases') == 1
    assert count(isolated_db, 'release_facts') == 1
    assert not pipeline.published_items()
    queued = pipeline.review_queue()
    assert len(queued) == 1 and queued[0]['status'] == 'needs_edit'
    pipeline.manual_recheck('github-changelog'); drain()
    assert count(isolated_db, 'technology_releases') == 1
    assert count(isolated_db, 'release_revisions') == 1
    pipeline.edit_brief(queued[0]['id'], {
        'why_it_matters': 'Repositories relying on pull_request_target need an explicit policy before the change.',
        'next_action': 'Audit workflows and configure an applicable Actions event policy.',
    })
    pipeline.review_decision(queued[0]['id'], 'publish')
    item = pipeline.published_items()[0]
    assert item['technology'] == 'GitHub' and item['fictional'] is False
    original_id = item['id']
    pipeline.edit_brief(original_id, {'next_action': 'Audit affected workflows and set an explicit event policy.'})
    assert not pipeline.published_items()
    pipeline.review_decision(original_id, 'publish')
    assert pipeline.published_items()[0]['id'] == original_id
    assert pipeline.event_detail(item['id'])['facts'][0]['evidence_url'] == item['source_url']
    with TestClient(main.app) as client:
        headers = {'X-Installation-ID': uuid.uuid4().hex}
        assert client.put('/v1/preferences', headers=headers, json={}).status_code == 200
        live = client.get('/v1/feed', headers=headers).json()['items']
        demo = client.get('/v1/feed?demo=true', headers=headers).json()['items']
        assert len(live) == 1 and live[0]['fictional'] is False
        assert len(demo) == 4 and any(x['fictional'] for x in demo)


def test_cross_host_official_feed_and_fragment_identity():
    assert len(SOURCES) >= 29 and DISABLED_BY_DEFAULT == {'docker-blog'}
    cloud = '''<rss><channel><item><title>Google Cloud update</title>
    <link>https://cloud.google.com/blog/products/example</link>
    <description>Google Cloud added a documented feature for developers.</description>
    </item></channel></rss>'''
    feed = 'https://cloudblog.withgoogle.com/rss/'
    with pytest.raises(ValueError):
        parse_feed(cloud, feed, allowed_hosts={'cloudblog.withgoogle.com'})
    assert len(parse_feed(cloud, feed, allowed_hosts={'cloud.google.com'})) == 1
    assert canonical_url('https://www.php.net/index.php#release-a', 'https://www.php.net/feed.atom') != canonical_url(
        'https://www.php.net/index.php#release-b', 'https://www.php.net/feed.atom')
    assert main.ai_relevant({'title': 'Spring AI accepts embeddings', 'summary': 'Update', 'type': 'update', 'topic': 'Backend & APIs'})
    assert not main.ai_relevant({'title': 'PostgreSQL release', 'summary': 'Bug fixes', 'type': 'release', 'topic': 'Data & databases'})
    assert main.ai_relevant({'title': 'Claude service degraded', 'summary': 'Official service status.', 'type': 'incident', 'topic': 'Reliability & observability'})
    assert not main.ai_relevant({'title': 'Generic agent privilege escalation', 'summary': 'A software agent is affected.', 'type': 'security', 'topic': 'Security'})


def test_offline_mode_never_fetches_live_sources(monkeypatch):
    monkeypatch.setenv('OFFLINE_MODE', '1')
    with pytest.raises(RuntimeError, match='offline mode'):
        pipeline.get_html({'adapter': 'rss'}, 'https://go.dev/blog/feed.atom', index=True)


def test_new_sources_cover_catalog_and_ai_models_follow():
    monitored = {source[1] for source in SOURCES}
    assert set(TECHNOLOGIES) - monitored == {'AI models'}
    item = {'technology': 'Anthropic', 'topic': 'AI models & APIs', 'score': 70,
            'published_at': '2026-11-05', 'title': 'Claude release', 'summary': 'Official model update'}
    assert main.personal_feed([item], main.Preferences(follows=['AI models'])) == [item]


def test_article_only_node_feed_creates_source_backed_draft(isolated_db, monkeypatch):
    feed = '''<rss><channel><item><title>Node.js security release</title>
    <link>https://nodejs.org/en/blog/vulnerability/example</link>
    <pubDate>Thu, 05 Nov 2026 09:00:00 GMT</pubDate></item></channel></rss>'''
    article = '<main><h1>Node.js security release</h1><p>Node.js has published a security release for maintained branches. Applications should consult the release notes to identify the affected versions and fixes before upgrading their runtime.</p></main>'
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (
        feed if kw.get('index') else article, 200, None, None))
    pipeline.manual_recheck('node-security'); drain()
    assert count(isolated_db, 'technology_releases') == 1
    assert count(isolated_db, 'release_facts') == 1
    assert not pipeline.published_items()
    assert pipeline.review_queue()[0]['technology'] == 'Node.js'


def test_anthropic_article_and_github_advisory_adapters(isolated_db, monkeypatch):
    listing = '<a href="/news/claude-model-update"><h3>Claude model update</h3></a>'
    article = '<article><p>Anthropic released a Claude model update with changes to the API and developer tooling. The official article explains availability, compatibility, and evaluation guidance for teams considering adoption.</p></article>'
    advisory = '''[{"ghsa_id":"GHSA-aaaa-bbbb-cccc","html_url":"https://github.com/advisories/GHSA-aaaa-bbbb-cccc","summary":"A Python package allows unsafe deserialization","description":"The official advisory documents the conditions that allow unsafe deserialization and recommends upgrading after checking the affected version range.","severity":"high","published_at":"2026-11-05T08:00:00Z","vulnerabilities":[{"package":{"ecosystem":"pip","name":"sample-package"},"vulnerable_version_range":"< 2.0.0","first_patched_version":"2.0.0"}]}]'''
    assert parse_anthropic_news(listing)[0].url.endswith('/news/claude-model-update')
    assert 'developer tooling' in article_excerpt(article, 'anthropic-news')[0]
    parsed = parse_github_advisories(advisory)
    assert parsed[0].technology == 'Python' and 'First patched version: 2.0.0' in parsed[0].excerpt
    assert importance({'title': parsed[0].title, 'summary': 'Unsafe deserialization',
                       'type': parsed[0].kind, 'source_id': 'github-advisories'}) == 85
    pipeline.seed_rss_sources()
    def source_body(source, url, **kw):
        if source['id'] == 'github-advisories':
            return advisory, 200, None, None
        return (listing if kw.get('index') else article), 200, None, None
    monkeypatch.setattr(pipeline, 'get_html', source_body)
    pipeline.manual_recheck('anthropic-news')
    pipeline.manual_recheck('github-advisories')
    drain()
    assert count(isolated_db, 'technology_releases') == 2
    assert not pipeline.published_items()
    assert {x['technology'] for x in pipeline.review_queue()} == {'Anthropic', 'Python'}


def test_nginx_security_notices_are_dated_and_reach_review_queue(isolated_db, monkeypatch):
    html = '''<table>
      <tr><td class="date"><a name="2026-11-18"></a>2026-11-18</td><td>
        nginx-1.30.7 stable and nginx-1.31.9 mainline versions have been released,
        with vulnerability fixes for memory corruption in HTTP/2 flow control
        (CVE-2026-123007) and use-after-free in HTTP/2 (CVE-2026-123633).</td></tr>
      <tr><td class="date"><a name="2026-11-10"></a>2026-11-10</td><td>Ordinary project news.</td></tr>
      <tr><td class="date"><a name="2026-10-01"></a>2026-10-01</td><td>
        nginx-1.30.6 is released with vulnerability fixes for CVE-2026-15176.</td></tr>
    </table>'''
    entries = parse_nginx_security_news(html)
    assert [entry.published_at for entry in entries] == ['2026-11-18', '2026-10-01']
    assert entries[0].url == 'https://nginx.org/news.html#2026-11-18'
    assert entries[0].technology == 'NGINX' and entries[0].kind == 'security'
    assert 'CVE-2026-123007' in entries[0].excerpt and 'CVE-2026-123633' in entries[0].excerpt
    assert entries[0].url != entries[1].url
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (html, 200, None, None))
    pipeline.manual_recheck('nginx-security'); drain()
    assert count(isolated_db, 'technology_releases') == 2
    assert not pipeline.published_items()
    assert all(item['technology'] == 'NGINX' for item in pipeline.review_queue())
    assert pipeline.source_record('nginx-security')['interval_seconds'] == 600


def test_nginx_security_parser_rejects_unstructured_page():
    with pytest.raises(ValueError, match='no dated security notices'):
        parse_nginx_security_news('<html><body>Temporary service error</body></html>')


def test_kernel_feed_uses_unique_official_changelog_urls():
    xml = '''<rss><channel><item><title>7.3.1: stable</title>
    <link>https://www.kernel.org/</link><description><![CDATA[
    <table><tr><th>Released:</th><td>2026-11-05</td></tr>
    <tr><th>ChangeLog:</th><td><a href="https://cdn.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.3.1">ChangeLog-7.3.1</a></td></tr></table>]]></description></item>
    <item><title>7.2.15: stable</title><link>https://www.kernel.org/</link><description><![CDATA[
    <a href="https://cdn.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.2.15">ChangeLog-7.2.15</a>]]></description></item>
    </channel></rss>'''
    entries = parse_kernel_releases(xml)
    assert len(entries) == 2 and entries[0].url != entries[1].url
    assert entries[0].title == 'Linux 7.3.1 stable update'


def test_kernel_changelog_extracts_commit_facts_not_download_metadata():
    from backend.special_sources import kernel_changelog_excerpt
    raw = ('commit ' + 'a' * 40 + '\nAuthor: Maintainer\nDate: today\n    Linux 7.3.1\n'
           '    Signed-off-by: Maintainer\n'
           'commit ' + 'b' * 40 + '\nAuthor: Developer\nDate: today\n'
           '    storage: prevent a device timeout\n\n'
           '    Correct the timeout handling when the storage device is reset.\n'
           '    This prevents a pending request from being left without a response.\n'
           '    Signed-off-by: Developer\n')
    excerpt = kernel_changelog_excerpt(raw)
    assert 'storage: prevent a device timeout' in excerpt
    assert 'Correct the timeout handling' in excerpt
    assert 'Signed-off-by' not in excerpt
    with pytest.raises(ValueError, match='no substantive'):
        kernel_changelog_excerpt('Version: 7.3.1 Source: archive.tar.xz')


def test_kernel_changelog_is_fetched_before_creating_brief(isolated_db, monkeypatch):
    xml = '''<rss><channel><item><title>7.3.1: stable</title><description><![CDATA[
    <table><tr><th>Released:</th><td>2026-11-05</td></tr>
    <tr><th>ChangeLog:</th><td><a href="https://cdn.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.3.1">ChangeLog-7.3.1</a></td></tr></table>]]></description></item></channel></rss>'''
    log = ('commit ' + 'a' * 40 + '\nAuthor: Maintainer\nDate: today\n    Linux 7.3.1\n'
           'commit ' + 'b' * 40 + '\nAuthor: Developer\nDate: today\n'
           '    storage: prevent a device timeout\n'
           '    Correct the timeout handling when the storage device is reset.\n'
           '    This prevents pending requests from being left without a response.\n')
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml if kw.get('index') else log, 200, None, None))
    pipeline.manual_recheck('linux-releases')
    drain()
    with isolated_db() as db:
        fact = db.execute(text('SELECT description FROM release_facts')).scalar_one()
        title = db.execute(text('SELECT title FROM tech_briefs')).scalar_one()
    assert 'storage: prevent a device timeout' in fact
    assert 'ChangeLog: ChangeLog-' not in fact
    assert title == 'Linux 7.3.1 stable update'


def test_urgent_source_cadence_and_incident_review_lifecycle(isolated_db):
    pipeline.seed_rss_sources()
    with isolated_db() as session:
        intervals = dict(session.execute(text("SELECT id,interval_seconds FROM technology_sources WHERE id IN ('aws-security','cloudflare-blog')")).all())
    assert intervals == {'aws-security': 600, 'cloudflare-blog': 1800}
    incident = {'id': 'cloudflare:cf-123', 'provider': 'Cloudflare',
                'title': 'Regional Cloudflare service disruption', 'status': 'investigating',
                'impact': 'major', 'summary': ('Cloudflare reports elevated errors for its edge service in one region. '
                'The provider is investigating and has not established whether other regions are affected. '
                'Customers using the named region should inspect the official status page.'),
                'updated_at': '2026-11-11T07:00:00+00:00',
                'url': 'https://www.cloudflarestatus.com/incidents/cf-123'}
    snapshot = {'offline': False, 'providers': [{'name': 'Cloudflare', 'available': True}], 'incidents': [incident]}
    assert pipeline.sync_service_incidents(snapshot) == 1
    assert pipeline.sync_service_incidents(snapshot) == 0
    assert not pipeline.published_items()
    queued = pipeline.review_queue()
    assert len(queued) == 1 and queued[0]['intelligence']['severity'] == 'high'
    pipeline.edit_brief(queued[0]['id'], {'next_action': 'Check the official incident page and the error rate in your affected region.'})
    assert pipeline.draft_detail(queued[0]['id'])['intelligence']['severity'] == 'high'
    pipeline.review_decision(queued[0]['id'], 'publish')
    published = pipeline.published_items()
    assert len(published) == 1 and published[0]['topic'] == 'Reliability & observability'
    assert importance(published[0]) == 85
    assert len(main.trending_feed(published)) == 1
    # The provider's confirmed resolution removes the briefing, but never on a failed status check.
    assert pipeline.sync_service_incidents({'offline': False, 'providers': [{'name': 'Cloudflare', 'available': False}], 'incidents': []}) == 0
    assert len(pipeline.published_items()) == 1
    assert pipeline.sync_service_incidents({'offline': False, 'providers': [{'name': 'Cloudflare', 'available': True}], 'incidents': []}) == 0
    assert not pipeline.published_items()


def test_ai_analysis_requires_source_evidence_and_keeps_review_gate(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setenv('AI_ENABLED', '1')
    monkeypatch.delenv('OFFLINE_MODE', raising=False)
    source = ('Cloudflare reports a partial outage in one region. The edge service returns elevated errors. '
              'The provider is investigating the cause and has not confirmed impact in other regions.')
    result = {'title': 'Cloudflare edge errors in one region',
              'summary': ('Cloudflare reports elevated errors for its edge service in one region. '
                          'The provider is investigating the cause. It has not confirmed impact elsewhere, '
                          'so teams should check the official incident for their affected service and location.'),
              'why_it_matters': 'Applications using the affected edge region may see increased errors.',
              'next_action': 'Check the incident page and your regional error rates.',
              'severity': 'high', 'confidence': 'medium', 'affected_products': ['edge service'],
              'affected_regions': [], 'evidence_quote': 'The edge service returns elevated errors.',
              'summary_evidence_quote': 'Cloudflare reports a partial outage in one region. The edge service returns elevated errors.',
              'unknowns': ['Other regions']}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {'status': 'completed', 'usage': {'input_tokens': 900, 'output_tokens': 300},
                    'output': [{'content': [{'type': 'output_text', 'text': __import__('json').dumps(result)}]}]}

    calls = []
    monkeypatch.setattr('backend.intelligence.httpx.post', lambda *args, **kwargs: (calls.append(kwargs), Response())[1])
    output = analyze('Cloudflare outage', source, 'https://www.cloudflarestatus.com/incidents/example')
    assert output['severity'] == 'high' and output['rule_version'] == 'ai-evidence-v2'
    assert calls[0]['json']['model'] == 'gpt-6-luna'
    assert calls[0]['json']['reasoning'] == {'effort': 'none'}
    assert calls[0]['json']['max_output_tokens'] == 1000
    assert output['_usage']['input_tokens'] == 900
    result['severity'] = 'medium'
    result['evidence_quote'] = ''
    assert analyze('Cloudflare outage', source, 'https://www.cloudflarestatus.com/incidents/example')['evidence_quote'] == result['summary_evidence_quote']
    result['severity'] = 'high'
    result['evidence_quote'] = 'A worldwide outage is confirmed.'
    with pytest.raises(ValueError, match='absent from source'):
        analyze('Cloudflare outage', source, 'https://www.cloudflarestatus.com/incidents/example')


def test_ai_draft_is_reviewed_and_edit_clears_model_rank(isolated_db, monkeypatch):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    xml = f'''<rss><channel><item><title>Cloudflare security update</title>
    <link>https://blog.cloudflare.com/example-update/</link>
    <description>Cloudflare published a security update for its edge service. The official release describes the issue and the mitigation for operators.</description>
    <pubDate>{when}</pubDate>
    </item></channel></rss>'''
    copy = {'title': 'Cloudflare security update', 'summary': ('Cloudflare published a security update for its edge service. '
            'The official release describes the issue and mitigation for operators. Teams should check the official '
            'article for the specific deployments covered before changing their configuration.'),
            'why_it_matters': 'Operators of the affected edge service may need to review their configuration.',
            'next_action': 'Read the official release and check the affected deployment scope.',
            'severity': 'high', 'confidence': 'medium', 'evidence_quote': 'Cloudflare published a security update',
            'summary_evidence_quote': 'Cloudflare published a security update for its edge service. The official release describes the issue and the mitigation for operators.',
            'rule_version': 'ai-evidence-v2', '_usage': {'input_tokens': 800, 'output_tokens': 300}}
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(pipeline, 'analyze', lambda *args: copy)
    pipeline.manual_recheck('cloudflare-blog'); drain()
    draft = pipeline.review_queue()[0]
    assert draft['status'] == 'review_required' and draft['intelligence']['severity'] == 'high'
    assert count(isolated_db, 'ai_requests') == 1
    assert ai_budget.usage_snapshot()['spent_usd'] == 0.00025
    assert not pipeline.published_items()
    pipeline.edit_brief(draft['id'], {'next_action': 'Check the official release and deployment scope before acting.'})
    assert pipeline.draft_detail(draft['id'])['intelligence'] is None


def test_editor_can_rank_unknown_impact_only_with_retained_evidence(isolated_db):
    quote = 'The service is returning elevated errors in multiple regions.'
    snapshot = {'offline': False, 'providers': [{'name': 'AWS', 'available': True}],
                'incidents': [{'id': 'aws:regional-event', 'provider': 'AWS', 'title': 'Cloud service errors',
                               'status': 'investigating', 'impact': 'unknown',
                               'summary': quote + ' Engineers are investigating the affected services and will publish a further update. '
                               'Customers should check the official status page for their account and region.',
                               'updated_at': '2026-11-11T08:00:00+00:00',
                               'url': 'https://health.aws.amazon.com/health/status'}]}
    pipeline.sync_service_incidents(snapshot)
    draft = pipeline.review_queue()[0]
    assert draft['intelligence']['severity'] == 'unknown'
    with pytest.raises(ValueError, match='exact'):
        pipeline.edit_brief(draft['id'], {'severity': 'high', 'evidence_quote': 'All AWS services are down worldwide.'})
    pipeline.edit_brief(draft['id'], {'severity': 'high', 'evidence_quote': quote})
    assert pipeline.draft_detail(draft['id'])['intelligence']['rule_version'] == 'editorial-evidence-v1'
    pipeline.review_decision(draft['id'], 'publish')
    assert importance(pipeline.published_items()[0]) == 85


def test_ai_requires_explicit_switch_and_significant_recent_source(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.delenv('AI_ENABLED', raising=False)
    assert not ai_configured()
    monkeypatch.setenv('AI_ENABLED', '1')
    assert ai_configured()
    text_body = 'The vendor confirms a serious update with documented scope and mitigation. ' * 3
    assert ai_eligible('security', 'Security release', 'node-security', text_body, '2026-11-12',
                       today=datetime(2026, 11, 12, tzinfo=timezone.utc).date())
    assert ai_eligible('update', 'Routine developer update', 'cloudflare-blog', text_body, '2026-11-12',
                       today=datetime(2026, 11, 12, tzinfo=timezone.utc).date())
    assert not ai_eligible('update', 'Rust Summer of Code results', 'rust-blog', text_body, '2026-11-12',
                           today=datetime(2026, 11, 12, tzinfo=timezone.utc).date())
    assert not ai_eligible('security', 'Old security release', 'node-security', text_body, '2026-09-01',
                           today=datetime(2026, 11, 12, tzinfo=timezone.utc).date())


def test_routine_publication_policy_requires_source_evidence_and_no_risk():
    source = ('Kubernetes 1.32 adds a new scheduling option for workloads using dedicated nodes. '
              'Operators can enable the option in the scheduler configuration after reviewing the release notes. '
              'The previous scheduling behaviour remains the default for existing clusters.')
    analysis = {
        'title': 'Kubernetes adds a scheduling option',
        'summary': ('Kubernetes 1.32 adds a scheduling option for workloads using dedicated nodes. '
                    'Operators can enable it through scheduler configuration after reviewing the release notes. '
                    'Existing clusters keep the previous scheduling behaviour by default.'),
        'why_it_matters': 'Teams with dedicated nodes can evaluate the new scheduler option.',
        'next_action': 'Review the release notes and scheduler configuration before enabling it.',
        'severity': 'medium', 'confidence': 'high', 'affected_regions': [], 'unknowns': [],
        'evidence_quote': 'Kubernetes 1.32 adds a new scheduling option for workloads using dedicated nodes.',
        'summary_evidence_quote': 'Operators can enable the option in the scheduler configuration after reviewing the release notes.',
        'rule_version': 'ai-evidence-v2',
    }
    today = datetime(2026, 11, 12, tzinfo=timezone.utc).date()
    kw = {'source_title': 'Kubernetes scheduling option', 'source_text': source,
          'release_type': 'update', 'published_at': '2026-11-12', 'today': today}
    assert routine_auto_publishable(analysis, **kw)
    assert not routine_auto_publishable(analysis, **{**kw, 'source_title': 'Security update for Kubernetes'})
    assert not routine_auto_publishable(analysis, **{**kw, 'source_title': 'Kubernetes Summer of Code results'})
    assert not routine_auto_publishable(analysis, **{**kw, 'published_at': '2026-11-01'})
    assert not routine_auto_publishable({**analysis, 'unknowns': ['Impact not confirmed']}, **kw)
    assert routine_auto_publishable({**analysis, 'unknowns': ['Future timeline not stated']}, **kw)
    assert not routine_auto_publishable({**analysis, 'summary_evidence_quote': 'Unsupported claim'}, **kw)


def test_second_check_requires_independent_exact_source_support():
    source = ('Cloudflare published a security release for its edge service. '
              'The release notes say the issue affects a documented configuration and provide a mitigation. '
              'Operators should review the advisory and compare their configuration with the affected scope. '
              'The provider has not stated that every deployment is affected.')
    analysis = {
        'title': 'Cloudflare edge security release',
        'summary': ('Cloudflare published a security release for its edge service. The advisory describes '
                    'an affected configuration and mitigation. It does not say every deployment is affected, '
                    'so operators should compare their setup with the documented scope.'),
        'why_it_matters': 'Teams using the affected configuration may need the mitigation.',
        'next_action': 'Compare your configuration with the advisory scope.',
        'severity': 'high', 'confidence': 'high',
        'evidence_quote': 'The release notes say the issue affects a documented configuration and provide a mitigation.',
        'summary_evidence_quote': 'Cloudflare published a security release for its edge service. The release notes say the issue affects a documented configuration and provide a mitigation.',
        'rule_version': 'ai-evidence-v2',
    }
    kw = {'source_title': 'Cloudflare security release', 'source_text': source,
          'release_type': 'security', 'published_at': '2026-11-12',
          'today': datetime(2026, 11, 12, tzinfo=timezone.utc).date()}
    assert needs_second_check(analysis, **kw)
    # A low-severity draft that failed the routine policy can still receive
    # independent verification instead of waiting for a human reviewer.
    assert needs_second_check({**analysis, 'severity': 'low'}, **kw)
    assert not needs_second_check({**analysis, 'confidence': 'low'}, **kw)
    verdict = {'supported': True, 'severity': 'high', 'contradiction': '', 'material_unknown': '',
               'title_quote': 'Cloudflare published a security release for its edge service.',
               'summary_quote': 'The release notes say the issue affects a documented configuration and provide a mitigation.',
               'action_quote': 'Operators should review the advisory and compare their configuration with the affected scope.'}
    assert verified_auto_publishable(analysis, verdict, source_text=source)
    assert not verified_auto_publishable(analysis, {**verdict, 'severity': 'medium'}, source_text=source)
    assert not verified_auto_publishable(analysis, {**verdict, 'summary_quote': 'Every customer is affected.'}, source_text=source)
    assert verified_auto_publishable(analysis, {**verdict, 'material_unknown': 'Affected versions are not specified'}, source_text=source)
    assert not verified_auto_publishable(analysis, {**verdict, 'contradiction': 'The draft overstates scope'}, source_text=source)


def test_verifier_uses_bounded_structured_response(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setenv('AI_ENABLED', '1')
    monkeypatch.delenv('OFFLINE_MODE', raising=False)
    verdict = {'supported': False, 'severity': 'unknown', 'title_quote': '',
               'summary_quote': '', 'action_quote': '', 'contradiction': '',
               'material_unknown': 'The source does not identify affected versions.'}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {'status': 'completed', 'usage': {'input_tokens': 500, 'output_tokens': 80},
                    'output': [{'content': [{'type': 'output_text', 'text': __import__('json').dumps(verdict)}]}]}

    calls = []
    monkeypatch.setattr('backend.intelligence.httpx.post', lambda *args, **kwargs: (calls.append(kwargs), Response())[1])
    draft = {'title': 'Security update', 'summary': 'A source-backed summary',
             'why_it_matters': 'Affected operators should check scope.',
             'next_action': 'Review the advisory.', 'severity': 'high'}
    checked = verify('Security update', 'Official source text', 'https://example.com/advisory', draft)
    assert checked['supported'] is False and checked['_usage']['output_tokens'] == 80
    assert calls[0]['json']['max_output_tokens'] == 450
    assert calls[0]['json']['text']['format']['strict'] is True


@pytest.mark.parametrize('supported', [True, False])
def test_consequential_brief_requires_second_ai_pass(isolated_db, monkeypatch, supported):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    source = ('Cloudflare published a security release for its edge service. '
              'The release notes say the issue affects a documented configuration and provide a mitigation. '
              'Operators should review the advisory and compare their configuration with the affected scope. '
              'The provider has not stated that every deployment is affected.')
    xml = f'''<rss><channel><item><title>Cloudflare security release</title>
    <link>https://blog.cloudflare.com/edge-security-release/</link><description>{source}</description>
    <pubDate>{when}</pubDate></item></channel></rss>'''
    analysis = {'title': 'Cloudflare edge security release',
                'summary': ('Cloudflare published a security release for its edge service. The advisory describes '
                            'an affected configuration and mitigation. It does not say every deployment is affected, '
                            'so operators should compare their setup with the documented scope.'),
                'why_it_matters': 'Teams using the affected configuration may need the mitigation.',
                'next_action': 'Compare your configuration with the advisory scope.',
                'severity': 'high', 'confidence': 'high', 'affected_regions': [], 'unknowns': [],
                'evidence_quote': 'The release notes say the issue affects a documented configuration and provide a mitigation.',
                'summary_evidence_quote': 'Cloudflare published a security release for its edge service. The release notes say the issue affects a documented configuration and provide a mitigation.',
                'rule_version': 'ai-evidence-v2', '_usage': {'input_tokens': 800, 'output_tokens': 300}}
    verdict = {'supported': supported, 'severity': 'high', 'contradiction': '', 'material_unknown': '',
               'title_quote': 'Cloudflare published a security release for its edge service.',
               'summary_quote': 'The release notes say the issue affects a documented configuration and provide a mitigation.',
               'action_quote': 'Operators should review the advisory and compare their configuration with the affected scope.',
               '_usage': {'input_tokens': 600, 'output_tokens': 150}}
    monkeypatch.setenv('AUTO_PUBLISH_ROUTINE', '1')
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(pipeline, 'analyze', lambda *args: dict(analysis))
    monkeypatch.setattr(pipeline, 'verify', lambda *args: dict(verdict))
    pipeline.manual_recheck('cloudflare-blog'); drain()
    assert ai_budget.usage_snapshot()['calls'] == 2
    assert len(pipeline.published_items()) == int(supported)
    if supported:
        with isolated_db() as session:
            assert session.execute(text("SELECT action FROM review_audit WHERE actor='two-pass-policy-v1'")).scalar_one() == 'auto_publish_verified'
    else:
        assert pipeline.review_queue()[0]['intelligence']['verification']['supported'] is False
        with isolated_db.begin() as session:
            draft = session.execute(text("SELECT id,intelligence_json FROM tech_briefs WHERE status='review_required'"))\
                .mappings().one()
            saved = __import__('json').loads(draft['intelligence_json'])
            saved['verification']['supported'] = True
            session.execute(text('UPDATE tech_briefs SET intelligence_json=:analysis WHERE id=:id'),
                            {'analysis': __import__('json').dumps(saved), 'id': draft['id']})
        before = ai_budget.usage_snapshot()['calls']
        assert pipeline.publish_existing_verified_ai() == 1
        assert len(pipeline.published_items()) == 1
        assert ai_budget.usage_snapshot()['calls'] == before


def test_routine_ai_publishes_without_review_but_records_audit(isolated_db, monkeypatch):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    source = ('Kubernetes adds a scheduling option for workloads using dedicated nodes. '
              'Operators can enable the option in the scheduler configuration after reviewing the release notes. '
              'The previous scheduling behaviour remains the default for existing clusters.')
    xml = f'''<rss><channel><item><title>Kubernetes scheduling option</title>
    <link>https://kubernetes.io/blog/scheduling-option/</link>
    <description>{source}</description><pubDate>{when}</pubDate></item></channel></rss>'''
    analysis = {'title': 'Kubernetes adds a scheduling option',
                'summary': ('Kubernetes adds a scheduling option for workloads using dedicated nodes. '
                            'Operators can enable it after reviewing the release notes. Existing clusters keep '
                            'the previous scheduling behaviour by default.'),
                'why_it_matters': 'Teams with dedicated nodes can evaluate the new scheduler option.',
                'next_action': 'Review the release notes and scheduler configuration before enabling it.',
                'severity': 'medium', 'confidence': 'high', 'affected_regions': [], 'unknowns': [],
                'evidence_quote': 'Kubernetes adds a scheduling option for workloads using dedicated nodes.',
                'summary_evidence_quote': 'Operators can enable the option in the scheduler configuration after reviewing the release notes.',
                'rule_version': 'ai-evidence-v2', '_usage': {'input_tokens': 700, 'output_tokens': 250}}
    monkeypatch.setenv('AUTO_PUBLISH_ROUTINE', '1')
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml if kw.get('index') else '<main><p>' + parse_feed(xml, 'https://kubernetes.io/feed.xml')[0].excerpt + '</p></main>', 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(pipeline, 'analyze', lambda *args: dict(analysis))
    pipeline.manual_recheck('kubernetes-blog'); drain()
    assert not pipeline.review_queue()
    assert len(pipeline.published_items()) == 1
    with isolated_db() as session:
        assert session.execute(text("SELECT action FROM review_audit WHERE actor='routine-policy-v1'")).scalar_one() == 'auto_publish'
    published_id = pipeline.published_items()[0]['id']
    assert pipeline.review_decision(published_id, 'withdraw')['status'] == 'withdrawn'
    assert not pipeline.published_items()


def test_recent_untouched_draft_can_enter_bounded_ai_backfill(isolated_db, monkeypatch):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    xml = f'''<rss><channel><item><title>Kubernetes scheduler update</title>
    <link>https://kubernetes.io/blog/scheduler-update/</link>
    <description>Kubernetes adds a scheduler configuration option for dedicated nodes. Operators can review the release documentation before enabling it. Existing clusters keep their previous scheduler configuration until an operator changes it.</description>
    <pubDate>{when}</pubDate></item></channel></rss>'''
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml if kw.get('index') else '<main><p>' + parse_feed(xml, 'https://kubernetes.io/feed.xml')[0].excerpt + '</p></main>', 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.manual_recheck('kubernetes-blog'); drain()
    assert pipeline.review_queue()
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    assert pipeline.schedule_ai_backfill(limit=1) == 1
    assert pipeline.schedule_ai_backfill(limit=1) == 0
    with isolated_db() as session:
        assert session.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='analyze-brief'")).scalar_one() == 1
    with isolated_db.begin() as session:
        session.execute(text("UPDATE processing_jobs SET status='succeeded' WHERE kind='analyze-brief'"))
    assert pipeline.schedule_ai_backfill(limit=1) == 1
    with isolated_db() as session:
        assert session.execute(text("SELECT status FROM processing_jobs WHERE kind='analyze-brief'")).scalar_one() == 'pending'


def test_existing_valid_ai_draft_promotes_without_another_model_call(isolated_db, monkeypatch):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    source = ('Kubernetes adds a scheduling option for workloads using dedicated nodes. '
              'Operators can enable the option in the scheduler configuration after reviewing the release notes. '
              'The previous scheduling behaviour remains the default for existing clusters.')
    xml = f'''<rss><channel><item><title>Kubernetes scheduling option</title>
    <link>https://kubernetes.io/blog/scheduling-option/</link><description>{source}</description>
    <pubDate>{when}</pubDate></item></channel></rss>'''
    analysis = {'title': 'Kubernetes adds a scheduling option',
                'summary': ('Kubernetes adds a scheduling option for workloads using dedicated nodes. '
                            'Operators can enable it after reviewing the release notes. Existing clusters keep '
                            'the previous scheduling behaviour by default.'),
                'why_it_matters': 'Teams with dedicated nodes can evaluate the new scheduler option.',
                'next_action': 'Review the release notes and scheduler configuration before enabling it.',
                'severity': 'medium', 'confidence': 'high', 'affected_regions': [],
                'unknowns': ['Future rollout timeline is not stated'],
                'evidence_quote': 'Kubernetes adds a scheduling option for workloads using dedicated nodes.',
                'summary_evidence_quote': 'Operators can enable the option in the scheduler configuration after reviewing the release notes.',
                'rule_version': 'ai-evidence-v2', '_usage': {'input_tokens': 700, 'output_tokens': 250}}
    monkeypatch.delenv('AUTO_PUBLISH_ROUTINE', raising=False)
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml if kw.get('index') else '<main><p>' + parse_feed(xml, 'https://kubernetes.io/feed.xml')[0].excerpt + '</p></main>', 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(pipeline, 'analyze', lambda *args: dict(analysis))
    pipeline.manual_recheck('kubernetes-blog'); drain()
    assert not pipeline.published_items()
    calls = ai_budget.usage_snapshot()['calls']
    monkeypatch.setenv('AUTO_PUBLISH_ROUTINE', '1')
    assert pipeline.publish_existing_routine_ai() == 1
    assert pipeline.publish_existing_routine_ai() == 0
    assert len(pipeline.published_items()) == 1
    assert ai_budget.usage_snapshot()['calls'] == calls


def test_ai_budget_is_idempotent_and_preserves_urgent_capacity(isolated_db, monkeypatch):
    pipeline.seed_source('python-fixture', 'fixture_python', True)
    pipeline.schedule_due(); drain()
    with isolated_db.begin() as db_session:
        release_id = db_session.execute(text('SELECT id FROM technology_releases LIMIT 1')).scalar_one()
        first = db_session.execute(text('SELECT id FROM release_revisions LIMIT 1')).scalar_one()
        second = uuid.uuid4().hex
        db_session.execute(text('INSERT INTO release_revisions (id,release_id,content_hash,raw_text,created_at) '
                                'VALUES (:id,:release,:hash,:raw,:stamp)'),
                           {'id': second, 'release': release_id, 'hash': 'second-test-hash',
                            'raw': 'Second recorded revision', 'stamp': datetime.now(timezone.utc).isoformat()})
    monkeypatch.setattr(ai_budget, 'monthly_cap', lambda: ai_budget.RESERVATION_MICROUSD - 1)
    with pytest.raises(BudgetUnavailable, match='monthly'):
        ai_budget.reserve(first)
    monkeypatch.setattr(ai_budget, 'monthly_cap', lambda: 5_000_000)
    monkeypatch.setattr(ai_budget, 'DEFAULT_DAILY_ROUTINE_CAP', 1)
    reservation = ai_budget.reserve(first)
    assert reservation
    assert ai_budget.reserve(first) is None
    with pytest.raises(BudgetUnavailable, match='daily'):
        ai_budget.reserve(second)
    assert ai_budget.reserve(second, urgent=True)
    assert ai_budget.settle(reservation, input_tokens=1000, output_tokens=400) == 325
    assert ai_budget.usage_snapshot()['spent_usd'] == 0.000325
    monkeypatch.setenv('ADMIN_TOKEN', 'local-test-token')
    with TestClient(main.app) as client:
        assert client.get('/admin/ai-usage').status_code == 403
        usage = client.get('/admin/ai-usage', headers={'X-Admin-Token': 'local-test-token'}).json()
        assert usage['calls'] == 2 and usage['input_tokens'] == 1000


def test_failed_ai_keeps_source_draft_and_records_token_usage(isolated_db, monkeypatch):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    xml = f'''<rss><channel><item><title>GitHub security release</title>
    <link>https://blog.github.com/changelog/security-release/</link>
    <description>GitHub reports a security release for Actions with documented workflow policy changes and guidance for engineers reviewing their affected repositories.</description>
    <pubDate>{when}</pubDate></item></channel></rss>'''
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)

    def bad_analysis(*args):
        raise AnalysisError('Unsupported scope', {'input_tokens': 700, 'output_tokens': 250})

    monkeypatch.setattr(pipeline, 'analyze', bad_analysis)
    pipeline.manual_recheck('github-changelog'); drain()
    assert pipeline.review_queue()[0]['status'] == 'needs_edit'
    assert len(pipeline.attention_queue()) == 1
    monkeypatch.setenv('ADMIN_TOKEN', 'local-test-token')
    with TestClient(main.app) as client:
        assert client.get('/admin/attention').status_code == 403
        assert len(client.get('/admin/attention', headers={'X-Admin-Token': 'local-test-token'}).json()['items']) == 1
    assert not pipeline.published_items()
    assert ai_budget.usage_snapshot()['failed'] == 1
    assert ai_budget.usage_snapshot()['spent_usd'] == 0.000212


def test_daily_limit_defers_ai_job_without_losing_it(isolated_db, monkeypatch):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    xml = f'''<rss><channel><item><title>GitHub security release</title>
    <link>https://blog.github.com/changelog/security-release/</link>
    <description>GitHub reports a security release for Actions with documented workflow policy changes and guidance for engineers reviewing their affected repositories.</description>
    <pubDate>{when}</pubDate></item></channel></rss>'''
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(ai_budget, 'DEFAULT_DAILY_CALL_CAP', 0)
    pipeline.manual_recheck('github-changelog'); drain()
    with isolated_db() as session:
        job = session.execute(text("SELECT status,attempts,available_at,last_error FROM processing_jobs "
                                   "WHERE kind='analyze-brief'")).mappings().one()
    assert job['status'] == 'pending' and job['attempts'] == 0
    assert datetime.fromisoformat(job['available_at']) > datetime.now(timezone.utc)
    assert 'daily AI' in job['last_error']
    assert ai_budget.usage_snapshot()['calls'] == 0


def test_kafka_and_mysql_specialized_discovery():
    listing = '''<div class="td-blog-posts-list__body"><h5><a href="/blog/2026/10/23/apache-kafka-4.3.2-release-announcement/">Apache Kafka 4.3.2 Release Announcement</a></h5></div>'''
    kafka = parse_kafka_blog(listing)
    assert len(kafka) == 1 and kafka[0].published_at == '2026-10-23'
    tags = '''<feed xmlns="http://www.w3.org/2005/Atom">
    <entry><title>mysql-cluster-9.7: change</title><link href="https://github.com/mysql/mysql-server/releases/tag/mysql-cluster-9.7"/><content>Cluster source change</content></entry>
    <entry><title>mysql-9.7.0: change</title><link href="https://github.com/mysql/mysql-server/releases/tag/mysql-9.7.0"/><content>Server source change for maintainers</content></entry>
    </feed>'''
    mysql = parse_mysql_tags(tags)
    assert len(mysql) == 1 and mysql[0].title == 'MySQL 9.7.0 source tag'
    assert mysql[0].kind == 'update'


def test_public_status_page_incident_and_component_fallback():
    base = 'https://www.githubstatus.com'
    status = {'status': {'indicator': 'major', 'description': 'Partial outage'},
              'components': [{'id': 'api', 'name': 'API', 'status': 'partial_outage'}],
              'incidents': [{'id': 'abc', 'name': 'API delays', 'status': 'investigating',
                             'impact': 'major', 'updated_at': '2026-11-05T10:00:00Z',
                             'incident_updates': [{'body': 'Investigating API delays.'}]}]}
    provider, incidents = parse_status_page('github', 'GitHub', base, status)
    assert provider['indicator'] == 'major'
    assert len(incidents) == 1 and incidents[0]['url'] == base + '/incidents/abc'
    assert incidents[0]['summary'] == 'Investigating API delays.'
    status['incidents'] = []
    _, fallback = parse_status_page('github', 'GitHub', base, status)
    assert len(fallback) == 1 and fallback[0]['title'] == 'API'
    status['status'] = {'indicator': 'none', 'description': 'All Systems Operational'}
    _, stale_monitoring = parse_status_page('github', 'GitHub', base, status)
    assert stale_monitoring == []


def test_cloud_status_adapters_only_show_active_public_events():
    aws, aws_incidents = parse_aws_events([
        {'status': '3', 'service_name': 'EC2', 'region_name': 'Mumbai', 'event_log': []},
        {'status': '2', 'service_name': 'S3', 'region_name': 'Mumbai', 'date': '1772369485',
         'event_log': [{'timestamp': 1772369485, 'message': 'Elevated errors'}]},
    ])
    assert aws['indicator'] == 'major' and len(aws_incidents) == 1
    assert 'S3' in aws_incidents[0]['title']
    gcp, gcp_incidents = parse_google_events([
        {'id': 'resolved', 'end': '2026-11-05T10:00:00Z'},
        {'id': 'active', 'end': None, 'external_desc': 'Cloud SQL degraded',
         'updates': [{'text': 'Investigating Cloud SQL'}]},
    ])
    assert gcp['indicator'] == 'major' and len(gcp_incidents) == 1
    assert gcp_incidents[0]['url'].endswith('/active')
    feed = '<rss version="2.0"><channel><title>Azure Status</title></channel></rss>'
    azure, azure_incidents = parse_azure_feed(feed)
    assert azure['indicator'] == 'none' and azure_incidents == []
    assert {'aws', 'google-cloud', 'azure', 'akamai'}.issubset({p[0] for p in PROVIDERS})


def test_source_health_tracks_success_failure_and_recovery(isolated_db, monkeypatch):
    pipeline.seed_rss_sources()
    with isolated_db.begin() as session:
        pipeline.record_fetch(session, 'go-blog', 'https://go.dev/blog/feed.atom', 200, 'first-hash')
    health = {item['id']: item for item in pipeline.source_health()}
    assert health['go-blog']['status'] == 'healthy'
    assert health['azure-blog']['status'] == 'pending'
    assert health['docker-blog']['status'] == 'disabled'
    old = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(timespec='seconds')
    with isolated_db.begin() as session:
        session.execute(text('INSERT INTO source_fetches (id,source_id,url,status_code,fetched_at) '
                             'VALUES (:id,:source,:url,200,:stamp)'),
                        {'id': uuid.uuid4().hex, 'source': 'azure-blog',
                         'url': 'https://azure.microsoft.com/en-us/blog/feed/', 'stamp': old})
    assert next(x for x in pipeline.source_health() if x['id'] == 'azure-blog')['status'] == 'stale'
    pipeline.fail_job({'id': 'nonexistent', 'kind': 'fetch-index', 'attempts': 1, 'max_attempts': 3,
                       'payload': {'source_id': 'go-blog'}}, ValueError('feed format changed'))
    assert next(x for x in pipeline.source_health() if x['id'] == 'go-blog')['status'] == 'error'
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (None, 304, None, None))
    pipeline.process_rss_index({'id': 'recheck', 'payload': {'source_id': 'go-blog'}}, pipeline.source_record('go-blog'))
    assert next(x for x in pipeline.source_health() if x['id'] == 'go-blog')['status'] == 'healthy'
    with TestClient(main.app) as client:
        response = client.get('/v1/source-health')
        assert response.status_code == 200
        data = response.json()
        assert data['counts']['disabled'] >= 1
        assert all(item['adapter'] != 'fixture_python' for item in data['items'])


def test_ranking_override_requires_reason_expiry_and_evidence():
    with pytest.raises(ValueError, match='ranking override requires'):
        pipeline.edit_brief('unused', {'rank_score': 90})
    with pytest.raises(ValueError, match='ranking score'):
        pipeline.edit_brief('unused', {'rank_score': 101, 'rank_reason': 'Evidence-backed important issue',
                                        'rank_until': '2026-11-29', 'severity': 'high', 'evidence_quote': 'a sufficiently long source quote'})


def test_automated_intake_thresholds_and_protected_risks():
    from backend.auto_pipeline import intake_lane
    from datetime import date
    base = {'title': 'Ordinary update', 'excerpt': 'Details.', 'source_id': 'go-blog',
            'published_at': '2026-11-22', 'today': date(2026, 11, 22)}
    assert intake_lane(**base, score=71, kind='update')[0] == 'skip'
    assert intake_lane(**base, score=72, kind='release')[0] == 'standard'
    assert intake_lane(**base, score=80, kind='update')[0] == 'high'
    assert intake_lane(**base, score=10, kind='security')[0] == 'high'
    assert intake_lane(**{**base, 'published_at': '2026-10-01'}, score=95, kind='security')[0] == 'skip'


def test_automated_intake_skips_low_score_before_creating_draft(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    stamp = datetime.now(timezone.utc).date().isoformat()
    entry = Entry('auto-low', 'Routine community update', 'https://go.dev/blog/auto-low',
                  'A routine community update with enough detail to identify the original source.',
                  stamp, 'update', 40)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    with isolated_db() as session:
        assert session.execute(text('SELECT count(*) FROM tech_briefs')).scalar_one() == 0
        assert session.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='generate-rss-brief'")).scalar_one() == 0
        assert session.execute(text('SELECT count(*) FROM pipeline_events')).scalar_one() == 1


def test_automated_source_fallback_is_exact_and_not_reviewed(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('node-security')
    stamp = datetime.now(timezone.utc).date().isoformat()
    excerpt = 'The project has released a security update for its runtime. The release notes document fixes and recommend checking the affected versions before upgrading.'
    entry = Entry('auto-sec', 'Runtime security release', 'https://nodejs.org/auto-sec', excerpt, stamp, 'security', 30)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    job = pipeline.claim_job()
    pipeline.process_rss_brief(job)
    with isolated_db() as session:
        brief = session.execute(text('SELECT title,summary,status,source_label FROM tech_briefs')).mappings().one()
        assert brief['status'] == 'published'
        assert brief['title'] == entry.title
        assert brief['summary'] in excerpt
        assert brief['source_label'].startswith('Source only · ')
        assert session.execute(text("SELECT count(*) FROM tech_briefs WHERE status IN ('needs_edit','review_required')")).scalar_one() == 0
        assert session.execute(text("SELECT count(*) FROM pipeline_events WHERE level='warning'")).scalar_one() == 1


def test_long_official_headline_gets_concise_source_only_card(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('node-security')
    title = 'CVE-2026-12345 - Server-side request forgery in snapshot registration in Node.js runtime'
    excerpt = ('The Node.js runtime has an issue in snapshot registration that can allow server-side '
               'request forgery under the affected configuration. The official source recommends '
               'updating to the fixed release before enabling the feature again.')
    entry = Entry('long-security-title', title, 'https://nodejs.org/long-security-title',
                  excerpt, datetime.now(timezone.utc).date().isoformat(), 'security', 85)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    pipeline.process_rss_brief(pipeline.claim_job())
    with isolated_db() as session:
        brief = session.execute(text('SELECT title,summary,status FROM tech_briefs')).mappings().one()
    assert brief['status'] == 'published'
    assert len(brief['title']) <= 55
    assert 'CVE-2026-12345' in brief['title']
    assert brief['summary'] in excerpt


def test_exhausted_ai_budget_falls_back_without_a_pending_review(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(pipeline, 'reserve_ai', lambda *args, **kwargs: (_ for _ in ()).throw(BudgetUnavailable('2099-01-01', 'daily AI call limit reached')))
    pipeline.seed_rss_sources()
    source = pipeline.source_record('node-security')
    stamp = datetime.now(timezone.utc).date().isoformat()
    excerpt = ('The project has released a security update for its runtime. '
               'The release notes document fixes and recommend checking affected versions before upgrading. '
               'Additional background is provided in the official release notes for operators and developers.')
    entry = Entry('auto-budget', 'Runtime security release', 'https://nodejs.org/auto-budget', excerpt, stamp, 'security', 85)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    job = pipeline.claim_job()
    pipeline.process_rss_brief(job)
    pipeline.finish_job(job['id'])
    ai_job = pipeline.claim_job()
    pipeline.process_ai_brief(ai_job)
    with isolated_db() as session:
        brief = session.execute(text('SELECT status,summary FROM tech_briefs')).mappings().one()
        assert brief['status'] == 'published'
        assert brief['summary'] in excerpt
        assert session.execute(text("SELECT count(*) FROM pipeline_events WHERE level='warning'")).scalar_one() == 1


def test_slow_draft_expires_and_pending_ai_is_cancelled(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('node-security')
    stamp = datetime.now(timezone.utc).date().isoformat()
    excerpt = ('The project has released a security update for its runtime. '
               'The release notes document fixes and recommend checking affected versions before upgrading. '
               'Additional background is provided in the official release notes for operators and developers.')
    entry = Entry('auto-wait', 'Runtime security release', 'https://nodejs.org/auto-wait', excerpt, stamp, 'security', 85)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    job = pipeline.claim_job(); pipeline.process_rss_brief(job); pipeline.finish_job(job['id'])
    with isolated_db.begin() as session:
        session.execute(text("UPDATE tech_briefs SET created_at='2000-01-01T00:00:00+00:00'"))
        session.execute(text("UPDATE processing_jobs SET updated_at='2000-01-01T00:00:00+00:00' WHERE kind='analyze-brief'"))
    assert pipeline.expire_pipeline_drafts() == 1
    with isolated_db() as session:
        assert session.execute(text('SELECT status FROM tech_briefs')).scalar_one() == 'published'
        assert session.execute(text("SELECT status FROM processing_jobs WHERE kind='analyze-brief'")).scalar_one() == 'cancelled'


def test_routine_revision_with_unchanged_lead_does_not_reprocess(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    stamp = datetime.now(timezone.utc).date().isoformat()
    first = 'The project released a major improvement for developers that includes substantial updates to the compiler and makes common development workflows more reliable. '
    entry = Entry('repeat', 'Major project release', 'https://go.dev/blog/repeat', first + 'See the release notes for the details.', stamp, 'release', 75)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    job = pipeline.claim_job(); pipeline.process_rss_brief(job); pipeline.finish_job(job['id'])
    changed = Entry('repeat', entry.title, entry.url, first + 'More footer information was updated.', stamp, 'release', 75)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [changed], pipeline.now())
    with isolated_db() as session:
        assert session.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='generate-rss-brief'")).scalar_one() == 1
        assert session.execute(text("SELECT count(*) FROM pipeline_events WHERE reason='routine revision has unchanged lead'")).scalar_one() == 1


def test_reappearing_source_revision_does_not_fail_or_requeue(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    stamp = datetime.now(timezone.utc).date().isoformat()
    a = Entry('rev', 'Routine update', 'https://go.dev/blog/revision', 'First version of the routine content.', stamp, 'update', 40)
    b = Entry('rev', 'Routine update', a.url, 'Second version of the routine content.', stamp, 'update', 40)
    with isolated_db.begin() as session:
        for entry in (a, b, a):
            pipeline.store_entries(session, source, [entry], pipeline.now())
    with isolated_db() as session:
        assert session.execute(text('SELECT count(*) FROM release_revisions')).scalar_one() == 2
        assert session.execute(text("SELECT count(*) FROM pipeline_events WHERE reason='previously seen source revision'")).scalar_one() == 1


def test_long_official_incident_title_publishes_without_truncation_and_reversion_is_safe(isolated_db, monkeypatch):
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    stamp = datetime.now(timezone.utc).isoformat()
    incident = {'id': 'cloudflare:repeat', 'provider': 'Cloudflare',
        'title': 'Availability issues affecting Workers AI Deepgram model worldwide',
        'status': 'investigating', 'impact': 'major',
        'summary': 'Cloudflare is investigating elevated errors affecting this service. Customers should check the official status page for the latest details.',
        'updated_at': stamp, 'started_at': (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat(), 'url': 'https://www.cloudflarestatus.com/incidents/repeat'}
    snapshot = {'offline': False, 'providers': [{'name': 'Cloudflare', 'available': True}], 'incidents': [incident]}
    assert len(incident['title']) > 55
    assert pipeline.sync_service_incidents(snapshot) == 1
    assert pipeline.published_items()[0]['title'] == incident['title']
    with isolated_db.begin() as db:
        row = db.execute(text('SELECT id,revision_id FROM tech_briefs')).mappings().one()
        db.execute(text("UPDATE tech_briefs SET status='discarded' WHERE id=:id"), {'id': row['id']})
        pipeline.pipeline_event(db, row['revision_id'], 'warning', 'discarded: insufficient safe source text; major provider incident from official status page')
    assert pipeline.sync_service_incidents(snapshot) == 0
    assert pipeline.published_items()[0]['title'] == incident['title']
    incident['summary'] = 'Cloudflare continues to investigate elevated error rates. The provider will share updates on the affected service when available.'
    assert pipeline.sync_service_incidents(snapshot) == 1
    incident['summary'] = 'Cloudflare is investigating elevated errors affecting this service. Customers should check the official status page for the latest details.'
    assert pipeline.sync_service_incidents(snapshot) == 1
    assert len(pipeline.published_items()) == 1
    assert pipeline.published_items()[0]['title'] == incident['title']
    with isolated_db() as db:
        assert db.execute(text('SELECT count(*) FROM release_revisions')).scalar_one() == 2


def test_rust_stable_announcement_is_a_selective_release_not_an_rc():
    from backend.rss_source import parse_feed
    from backend.auto_pipeline import intake_lane
    from email.utils import format_datetime
    stamp = datetime.now(timezone.utc)
    date_header = format_datetime(stamp)
    xml = f'<rss><channel><item><title>Announcing Rust 1.100.1</title><link>https://blog.rust-lang.org/2026/11/27/rust/</link><description>The official Rust project announces a stable update for developers.</description><pubDate>{date_header}</pubDate></item></channel></rss>'
    entry = parse_feed(xml, 'https://blog.rust-lang.org/feed.xml')[0]
    assert entry.kind == 'release'
    assert intake_lane(score=entry.score, kind=entry.kind, source_id='rust-blog', title=entry.title, excerpt=entry.excerpt, published_at=entry.published_at)[0] == 'standard'
    rc = xml.replace('1.100.1</title>', '1.100.1-rc.1</title>')
    assert parse_feed(rc, 'https://blog.rust-lang.org/feed.xml')[0].kind == 'update'


def test_recent_skipped_rust_release_is_recovered_once_without_other_replay(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    pipeline.seed_rss_sources()
    source = pipeline.source_record('rust-blog')
    stamp = datetime.now(timezone.utc).date().isoformat()
    entries = [Entry('rust-old', 'Announcing Rust 1.100.1', 'https://blog.rust-lang.org/2026/11/rust/',
                     'The Rust project announces a stable release for developers, with further details in the official announcement.', stamp, 'update', 40),
               Entry('rust-rc', 'Announcing Rust 1.100.1-rc.1', 'https://blog.rust-lang.org/2026/11/preview/',
                     'The Rust project announces a preview for developers, with further details in the official announcement.', stamp, 'update', 40)]
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, entries, pipeline.now())
    assert pipeline.recover_recent_rust_release_announcements() == 1
    assert pipeline.recover_recent_rust_release_announcements() == 0
    with isolated_db() as session:
        assert session.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='generate-rss-brief'")).scalar_one() == 1
        assert session.execute(text("SELECT count(*) FROM technology_releases WHERE release_type='release'")).scalar_one() == 1


def test_deepmind_official_feed_and_article_are_supported():
    from backend.fetcher import check_url
    from backend.rss_source import ARTICLE_FEEDS, SOURCES, parse_feed
    from backend.special_sources import article_excerpt
    url = 'https://deepmind.google/blog/rss.xml'
    assert ('google-deepmind-blog', 'Google DeepMind', url, 'AI models & APIs') in SOURCES
    assert 'google-deepmind-blog' in ARTICLE_FEEDS
    check_url(url, resolver=lambda host: host == 'deepmind.google')
    check_url('https://blog.google/innovation-and-ai/', resolver=lambda host: host == 'blog.google')
    xml = '<rss><channel><item><title>Gemini model update</title><link>https://deepmind.google/blog/gemini-update/</link><description></description><pubDate>Sun, 29 Nov 2026 09:00:00 GMT</pubDate></item></channel></rss>'
    entry = parse_feed(xml, url, allow_missing_excerpt=True)[0]
    assert entry.url == 'https://deepmind.google/blog/gemini-update'
    html = '<html><main><p>' + ('A source-backed AI update provides details about the model and its documented capabilities. ' * 2) + '</p></main></html>'
    excerpt, _ = article_excerpt(html, 'google-deepmind-blog')
    assert 'source-backed AI update' in excerpt


def test_deepmind_skips_known_stale_articles_before_fetch(isolated_db, monkeypatch):
    from email.utils import format_datetime
    from datetime import timedelta
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    pipeline.seed_rss_sources()
    stamp = datetime.now(timezone.utc)
    def entry(title, slug, date):
        return f'<item><title>{title}</title><link>https://deepmind.google/blog/{slug}</link><description>Official AI research update.</description><pubDate>{format_datetime(date)}</pubDate></item>'
    xml = '<rss><channel>' + entry('Fresh AI update', 'fresh', stamp) + entry('Old AI update', 'old', stamp - timedelta(days=10)) + '</channel></rss>'
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    pipeline.manual_recheck('google-deepmind-blog')
    job = pipeline.claim_job()
    pipeline.process_index(job)
    with isolated_db() as db:
        payloads = [json.loads(row[0]) for row in db.execute(text("SELECT payload FROM processing_jobs WHERE kind='fetch-article'")).all()]
    assert [x['title'] for x in payloads] == ['Fresh AI update']


def test_discovery_official_article_goes_through_normal_pipeline_with_ai_unavailable(isolated_db, monkeypatch):
    import backend.discovery_intake as intake
    from backend.fetcher import FetchResult
    from backend.ai_discovery import reserve_run, save_candidates
    import backend.ai_discovery as discovery
    monkeypatch.setattr(intake, 'Session', isolated_db)
    monkeypatch.setattr(discovery, 'Session', isolated_db)
    monkeypatch.setattr(discovery, 'engine', pipeline.engine)
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    stamp = datetime.now(timezone.utc)
    url = 'https://nodejs.org/en/blog/vulnerability/example-security-release'
    source_title = 'Node security release'
    html = f'''<html><head><meta property="article:published_time" content="{stamp.isoformat()}"></head>
    <body><main><h1>{source_title}</h1><p>The project has released a security update for its runtime.
    The release notes document fixes and recommend checking affected versions before upgrading.</p></main></body></html>'''
    monkeypatch.setattr(intake, 'fetch_html', lambda link: FetchResult(200, html, None, None, link))
    ident = discovery.reserve_run(stamp)
    story = {field: '' for field in discovery.FIELDS}
    story.update(title='Untrusted invented title', source_url=url, technology='Untrusted')
    body = {'status': 'completed', 'output': [{'content': [{'type': 'output_text', 'text': json.dumps({'stories': [story]})}]}]}
    discovery.save_candidates(ident, body)
    with isolated_db() as dbs:
        candidate = dbs.execute(text('SELECT id FROM ai_discovery_candidates')).scalar_one()
    assert intake.process_candidate(candidate) == 'ingested'
    drain()
    with isolated_db() as dbs:
        brief = dbs.execute(text('SELECT title,status,source_label FROM tech_briefs')).mappings().one()
        assert brief['title'] == source_title
        assert brief['status'] == 'published'
        assert brief['source_label'].startswith('Source only')
        assert dbs.execute(text('SELECT technology FROM technology_releases')).scalar_one() == 'Node.js'


def test_discovery_rejects_unknown_source_without_fetching(isolated_db, monkeypatch):
    import backend.discovery_intake as intake
    import backend.ai_discovery as discovery
    monkeypatch.setattr(intake, 'Session', isolated_db)
    monkeypatch.setattr(discovery, 'Session', isolated_db)
    monkeypatch.setattr(discovery, 'engine', pipeline.engine)
    monkeypatch.setattr(intake, 'fetch_html', lambda url: pytest.fail('unknown host must not be fetched'))
    ident = discovery.reserve_run(datetime.now(timezone.utc))
    story = {field: '' for field in discovery.FIELDS}
    story.update(title='Example', source_url='https://unknown.example/news')
    discovery.save_candidates(ident, {'status': 'completed', 'output': [{'content': [{'type': 'output_text', 'text': json.dumps({'stories': [story]})}]}]})
    with isolated_db() as dbs:
        candidate = dbs.execute(text('SELECT id FROM ai_discovery_candidates')).scalar_one()
    assert intake.process_candidate(candidate) == 'rejected'
    assert count(isolated_db, 'technology_releases') == 0


def test_openai_credit_error_publishes_source_only_without_blocking(isolated_db, monkeypatch):
    import httpx
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    def fail(*args):
        request = httpx.Request('POST', 'https://api.openai.com/v1/responses')
        raise httpx.HTTPStatusError('quota exhausted', request=request, response=httpx.Response(429, request=request))
    monkeypatch.setattr(pipeline, 'analyze', fail)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('node-security')
    stamp = datetime.now(timezone.utc).date().isoformat()
    excerpt = 'The project has released a security update for its runtime. The release notes document fixes and recommend checking affected versions before upgrading.'
    entry = Entry('quota-fail', 'Runtime security release', 'https://nodejs.org/auto-quota-fail', excerpt, stamp, 'security', 85)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    drain()
    with isolated_db() as session:
        brief = session.execute(text('SELECT status,source_label FROM tech_briefs')).mappings().one()
        assert brief['status'] == 'published'
        assert brief['source_label'].startswith('Source only')
        assert session.execute(text("SELECT count(*) FROM tech_briefs WHERE status IN ('needs_edit','review_required')")).scalar_one() == 0


def test_developer_ai_intake_promotes_real_launches_but_not_generic_vendor_news():
    from backend.auto_pipeline import intake_lane
    today = datetime.now(timezone.utc).date().isoformat()
    assert intake_lane(score=45, kind='update', source_id='anthropic-news', title='Introducing Claude Ship', excerpt='Coding agents for developers', published_at=today)[0] == 'standard'
    assert intake_lane(score=45, kind='update', source_id='anthropic-news', title='Anthropic appoints new chief executive', excerpt='Company leadership announcement', published_at=today)[0] == 'skip'
    assert intake_lane(score=45, kind='update', source_id='github-changelog', title='MCP server security vulnerability', excerpt='Security advisory', published_at=today)[0] == 'high'


def test_ai_page_focus_and_source_classification():
    from backend.ai_editorial import developer_ai_relevant
    from backend.discovery_intake import source_for
    from backend.rss_source import classify
    assert developer_ai_relevant('GitHub MCP Server 2.3.0', 'New developer server release', 'GitHub')
    assert developer_ai_relevant('Claude Fable 5.2 now available on Google Cloud', 'Model availability', 'Google Cloud')
    assert not developer_ai_relevant('Laravel v11.57.2', 'Credits to OpenAI for research.', 'Laravel')
    assert not developer_ai_relevant('Google Cloud named a Gartner Leader', 'AI developer tools', 'Google Cloud')
    assert classify('Python security update') == 'security'
    assert source_for('https://claude.com/resources/articles/introducing-claude-ship') == 'claude-articles'
    assert source_for('https://cloud.google.com/blog/products/ai-machine-learning/model') == 'gcp-blog'
    assert source_for('https://evil.example/blog/products/ai-machine-learning/model') is None


def test_ai_release_feed_preserves_list_boundaries_and_rejects_previews(isolated_db, monkeypatch):
    import backend.engine as engine_module
    from backend.rss_source import release_note_excerpt
    html = '<h2>Highlights</h2><ul><li>Security product update tools</li><li>Support for global security advisories</li></ul>'
    assert release_note_excerpt(html) == 'Security product update tools. Support for global security advisories.'
    pipeline.seed_rss_sources()
    source = pipeline.source_record('github-mcp-releases')
    feed = '''<rss><channel><item><title>GitHub MCP Server 2.3.0</title><link>https://github.com/github/github-mcp-server/releases/tag/v2.3.0</link><description><![CDATA[<ul><li>Security product update tools</li><li>Support for global security advisories</li></ul>]]></description><pubDate>Sun, 29 Nov 2026 10:00:00 GMT</pubDate></item><item><title>Preview</title><link>https://github.com/github/github-mcp-server/releases/tag/v2.4.0-pre.1</link><description>Preview content only</description><pubDate>Sun, 29 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>'''
    monkeypatch.setattr(engine_module, 'get_html', lambda *args, **kwargs: (feed, 200, None, None))
    pipeline.process_rss_index({'payload': {'source_id': source['id']}}, source)
    with isolated_db() as session:
        urls = [x[0] for x in session.execute(text('SELECT canonical_url FROM technology_releases'))]
    assert urls == ['https://github.com/github/github-mcp-server/releases/tag/v2.3.0']


def test_discovered_launch_uses_source_paragraph_about_product():
    from backend.discovery_intake import extract_official
    today = datetime.now(timezone.utc).date().isoformat()
    html = f'''<html><head><meta property="article:published_time" content="{today}"></head><body><article>
    <h1>Introducing Claude Ship</h1><p>Generic introduction about the difficulty of reviewing pull requests for a busy development team.</p>
    <p>Claude Ship is available in beta and can review pull requests, propose fixes, and use an approval policy set by each team.</p></article></body></html>'''
    title, excerpt, date = extract_official(html, 'anthropic-news')
    assert title == 'Introducing Claude Ship'
    assert excerpt.startswith('Claude Ship is available in beta')
    assert date == today


def test_resolved_significant_outage_persists_once_and_is_not_breaking(isolated_db, monkeypatch):
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    stamp = datetime.now(timezone.utc)
    incident = {'id': 'grafana:real-example', 'provider': 'Grafana Cloud',
        'title': 'Stack Creation Failing for Grafana Cloud Users in Europe', 'status': 'resolved', 'impact': 'major',
        'summary': 'A critical incident caused stack creation to fail for users located in the EU, while US users were unaffected. Cloudflare resolved the incident and the team confirmed recovery.',
        'started_at': (stamp - timedelta(hours=2)).isoformat(), 'resolved_at': stamp.isoformat(),
        'updated_at': stamp.isoformat(), 'url': 'https://status.grafana.com/incidents/real-example'}
    snapshot = {'offline': False, 'providers': [{'name': 'Grafana Cloud', 'available': True}], 'incidents': [incident]}
    assert pipeline.sync_service_incidents(snapshot, cleanup=False) == 1
    assert pipeline.sync_service_incidents(snapshot, cleanup=False) == 0
    published = pipeline.published_items()
    assert len(published) == 1 and published[0]['score'] == 75
    assert importance(published[0]) == 70
    assert published[0]['intelligence']['severity'] == 'medium'
    assert 'US users were unaffected' in published[0]['summary']
    pipeline.sync_service_incidents({'offline': False, 'providers': [{'name': 'Grafana Cloud', 'available': True}], 'incidents': []})
    assert len(pipeline.published_items()) == 1


def test_minor_or_short_incident_does_not_publish(isolated_db, monkeypatch):
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    stamp = datetime.now(timezone.utc)
    incident = {'id': 'grafana:small', 'provider': 'Grafana Cloud', 'title': 'Grafana service outage in Europe',
        'impact': 'major', 'status': 'investigating', 'summary': 'A small number of customers in Europe cannot create stacks. The provider is investigating.',
        'started_at': (stamp - timedelta(hours=2)).isoformat(), 'updated_at': stamp.isoformat(),
        'url': 'https://status.grafana.com/incidents/small'}
    pipeline.sync_service_incidents({'offline': False, 'providers': [{'name': 'Grafana Cloud', 'available': True}], 'incidents': [incident]})
    assert pipeline.published_items() == []


def test_outage_resolution_replaces_active_story_without_duplicates(isolated_db, monkeypatch):
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    stamp = datetime.now(timezone.utc)
    incident = {'id': 'grafana:transition', 'provider': 'Grafana Cloud',
        'title': 'Grafana stack creation failing in Europe', 'status': 'investigating', 'impact': 'major',
        'summary': 'Customers in Europe cannot create new Grafana Cloud stacks. Existing stacks remain operational. The provider is investigating the issue and will share updates as it learns more.',
        'started_at': (stamp - timedelta(hours=2)).isoformat(), 'updated_at': stamp.isoformat(),
        'url': 'https://status.grafana.com/incidents/transition'}
    snapshot = {'offline': False, 'providers': [{'name': 'Grafana Cloud', 'available': True}], 'incidents': [incident]}
    pipeline.sync_service_incidents(snapshot)
    assert len(pipeline.published_items()) == 1
    incident.update(status='resolved', resolved_at=stamp.isoformat(),
        summary='Customers in Europe could not create new Grafana Cloud stacks. The provider says the incident is now resolved. The team confirmed that normal stack creation has recovered.')
    pipeline.sync_service_incidents(snapshot, cleanup=False)
    published = pipeline.published_items()
    assert len(published) == 1 and 'resolved' in published[0]['summary']
    pipeline.sync_service_incidents(snapshot, cleanup=False)
    assert len(pipeline.published_items()) == 1


def test_invalid_ai_draft_is_repaired_before_publication(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setenv('AUTO_PUBLISH_ROUTINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    calls = []
    def analyze_with_repair(title, description, url, **kwargs):
        calls.append(kwargs)
        if not kwargs:
            raise AnalysisError('AI draft does not fit card: title exceeds 55 characters', {'input_tokens': 10, 'output_tokens': 10})
        return {'title': 'A clearer security update', 'summary': description,
                'why_it_matters': 'Teams should review their affected versions.',
                'next_action': 'Check the official release notes.',
                'severity': 'low', 'confidence': 'high', '_usage': {'input_tokens': 10, 'output_tokens': 10}}
    monkeypatch.setattr(pipeline, 'analyze', analyze_with_repair)
    monkeypatch.setattr(pipeline, 'routine_auto_publishable', lambda *args, **kwargs: True)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('node-security')
    stamp = datetime.now(timezone.utc).date().isoformat()
    excerpt = 'The project has released a security update for its runtime. The release notes document fixes and recommend checking affected versions before upgrading.'
    entry = Entry('repair-example', 'Runtime security release', 'https://nodejs.org/repair-example', excerpt, stamp, 'security', 85)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    drain()
    with isolated_db() as session:
        brief = session.execute(text('SELECT status,title,source_label FROM tech_briefs')).mappings().one()
        requests = session.execute(text('SELECT prompt_version,status FROM ai_requests ORDER BY created_at,prompt_version')).mappings().all()
    assert brief['status'] == 'published' and brief['title'] == 'A clearer security update'
    assert not brief['source_label'].startswith('Source only')
    assert len(calls) == 2 and 'title exceeds' in calls[1]['repair_reason']
    assert {row['status'] for row in requests} == {'failed', 'succeeded'}


def test_short_source_only_summary_is_resolved_without_manual_review(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    entry = Entry('short-substance', 'Major developer release', 'https://go.dev/blog/short-substance',
                  'The team released a new developer feature for Go.',
                  datetime.now(timezone.utc).date().isoformat(), 'release', 75)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    drain()
    with isolated_db() as session:
        row = session.execute(text('SELECT status FROM tech_briefs')).scalar_one()
    assert row == 'not_published'
    assert not pipeline.published_items()
    assert len(pipeline.review_queue()) == 0
    assert pipeline.expire_pipeline_drafts() == 0


def test_incomplete_fallback_title_is_not_published(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setenv('EDITORIAL_ENFORCE_MIN_WORDS', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    excerpt = ('The project announced a new release for developers using its tools. '
               'The announcement describes how teams can configure the feature in their projects. '
               'It also documents supported use cases and explains how to get started with the update.')
    entry = Entry('long-title', 'A major developer release includes a detailed change for users of tooling and libraries',
                  'https://go.dev/blog/long-title', excerpt,
                  datetime.now(timezone.utc).date().isoformat(), 'release', 75)
    with isolated_db.begin() as db:
        pipeline.store_entries(db, source, [entry], pipeline.now())
    drain()
    with isolated_db() as db:
        assert db.execute(text('SELECT status FROM tech_briefs')).scalar_one() == 'not_published'
    assert not pipeline.published_items()


def test_openai_feed_fetches_full_official_article_for_draft(isolated_db, monkeypatch):
    from email.utils import format_datetime
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    stamp = format_datetime(datetime.now(timezone.utc))
    feed = f'<rss><channel><item><title>Introducing GPT-6.3 Astra</title><link>https://openai.com/index/model-example</link><description>Introducing a flagship model.</description><pubDate>{stamp}</pubDate></item></channel></rss>'
    text_body = ('OpenAI introduced a flagship model with tools for software development and professional work. '
                 'The announcement describes improved support for coding tasks and working with sound and video. '
                 'The model is available to developers who use the published API and supported products.')
    article = '<main><p>' + text_body + '</p></main>'
    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (feed if kw.get('index') else article, 200, None, None))
    pipeline.manual_recheck('openai-news')
    drain()
    with isolated_db() as session:
        brief = session.execute(text('SELECT summary,status FROM tech_briefs')).mappings().one()
        assert brief['status'] == 'published'
        assert len(brief['summary']) >= 130
        assert 'sound and video' in brief['summary']


def test_kubernetes_article_prioritizes_the_named_feature_over_generic_intro():
    html = ('<main><h1>Kubernetes: kubectl preferences (kuberc) are now stable</h1>'
            '<p>Kubernetes has a long history of release compatibility and deprecation policies.</p>'
            '<p>The kuberc feature allows users to configure safer command defaults and aliases.</p>'
            '<p>Users can configure credential plugin restrictions and other supported options.</p></main>')
    excerpt, _ = article_excerpt(html, 'kubernetes-blog')
    assert excerpt.startswith('The kuberc feature')
    assert 'credential plugin restrictions' in excerpt


def test_full_article_reprocesses_previously_short_published_lead(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    pipeline.seed_rss_sources()
    source = pipeline.source_record('openai-news')
    stamp = datetime.now(timezone.utc).date().isoformat()
    title = 'Introducing GPT-6.3 Astra'
    lead = 'A new AI model is available for developer tools.'
    old = Entry('more-detail', title, 'https://openai.com/index/more-detail', lead, stamp, 'update', 50)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [old], pipeline.now())
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    drain()
    with isolated_db.begin() as session:
        session.execute(text("UPDATE tech_briefs SET status='published'"))
    new = Entry('more-detail', title, old.url, lead + ' The release includes new features for software engineering and improves the ability to process video and audio directly. Developers can review the official announcement for availability.', stamp, 'update', 50)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [new], pipeline.now())
    with isolated_db() as session:
        assert session.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='generate-rss-brief'")).scalar_one() == 2


def test_full_article_reprocesses_matching_but_substantially_enriched_excerpt(isolated_db, monkeypatch):
    from backend.rss_source import Entry
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    stamp = datetime.now(timezone.utc).date().isoformat()
    lead = ('The project announced a new feature for developers using its tools. '
            'The official announcement provides a brief introduction and identifies the release.')
    old = Entry('expand', 'Major project release', 'https://go.dev/blog/expanded', lead, stamp, 'release', 75)
    with isolated_db.begin() as db:
        pipeline.store_entries(db, source, [old], pipeline.now())
    drain()
    with isolated_db.begin() as db:
        db.execute(text("UPDATE tech_briefs SET status='published'"))
    extra = (' The feature supports additional project configuration and explains the supported workflow. '
             'The complete announcement includes more details for maintainers and developers. '
             'The project also documents how teams can review the change before adopting it.')
    with isolated_db.begin() as db:
        pipeline.store_entries(db, source, [Entry('expand', old.title, old.url, lead + extra, stamp, 'release', 75)], pipeline.now())
    with isolated_db() as db:
        assert db.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='generate-rss-brief'")).scalar_one() == 2


def test_historical_refresh_updates_only_after_verified_source(isolated_db, monkeypatch):
    from backend import historical_refresh as historical
    from backend.rss_source import Entry
    monkeypatch.setattr(historical, 'Session', isolated_db)
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: False)
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setenv('EDITORIAL_ENFORCE_MIN_WORDS', '1')
    pipeline.seed_rss_sources()
    source = pipeline.source_record('go-blog')
    evidence = 'The release adds a documented feature that developers can enable in their projects.'
    description = ' '.join([evidence] * 5)
    entry = Entry('historical-test', 'Go developer feature', 'https://go.dev/blog/historical-test', description,
                  datetime.now(timezone.utc).date().isoformat(), 'update', 85)
    with isolated_db.begin() as session:
        pipeline.store_entries(session, source, [entry], pipeline.now())
    drain()
    with isolated_db.begin() as session:
        session.execute(text("UPDATE tech_briefs SET status='published',summary='An old short summary.'"))
    draft = {'title': 'Go adds a developer feature', 'summary': ' '.join([evidence] * 3),
             'why_it_matters': 'Developers can use the documented feature.',
             'next_action': 'Review how to enable the feature.', 'severity': 'low', 'confidence': 'high'}
    verdict = {'supported': True, 'severity': 'low', 'contradiction': '',
               'title_quote': evidence, 'summary_quote': evidence, 'action_quote': evidence}
    monkeypatch.setattr(historical, 'reserve', lambda *a, **kw: 'reserved')
    monkeypatch.setattr(historical, 'settle', lambda *a, **kw: None)
    monkeypatch.setattr(historical, 'analyze', lambda *a, **kw: dict(draft))
    monkeypatch.setattr(historical, 'verify', lambda *a, **kw: dict(verdict))
    row = historical.candidates()[0]
    assert historical.refresh(row) == 'updated'
    with isolated_db() as session:
        updated = session.execute(text('SELECT title,summary,status FROM tech_briefs')).mappings().one()
        assert updated['status'] == 'published'
        assert updated['title'] == draft['title']
        assert updated['summary'] == draft['summary']
        assert session.execute(text("SELECT count(*) FROM review_audit WHERE actor='historical-refresh-v1'")).scalar_one() == 1


def test_moved_github_changelog_is_migrated_and_accepted(isolated_db):
    from backend.discovery_intake import source_for
    with isolated_db.begin() as session:
        session.execute(text("INSERT INTO technology_sources (id,technology,url,adapter,enabled,created_at,updated_at) "
                             "VALUES ('github-changelog','GitHub','https://github.blog/changelog/feed/','rss',1,'x','x')"))
        session.execute(text("DELETE FROM schema_migrations WHERE name='014_github_changelog_host.sql'"))
    db.migrate()
    url = pipeline.source_record('github-changelog')['url']
    assert url == 'https://blog.github.com/changelog/feed/'
    assert url == next(source[2] for source in SOURCES if source[0] == 'github-changelog')
    check_url(url, lambda host: True)
    article = 'https://blog.github.com/changelog/2026-12-24-example'
    assert canonical_url(article, url) == article
    assert source_for(article) == 'github-changelog'


def test_oversized_article_is_fetched_once_across_feed_changes(isolated_db, monkeypatch):
    from backend.fetcher import ResponseTooLarge
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    article = 'https://openai.com/index/huge-page'
    fetched, polls = [], []

    def get_html(source, url, **kw):
        if url == article:
            fetched.append(url)
            raise ResponseTooLarge('source response too large')
        polls.append(url)
        return (f"<rss><channel><item><title>Huge page {len(polls)}</title><link>{article}</link>"
                f"<pubDate>{when}</pubDate></item></channel></rss>", 200, None, None)

    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', get_html)
    for _ in range(3):
        pipeline.manual_recheck('openai-news'); drain()
    assert len(polls) == 3 and len(fetched) == 1
    with isolated_db() as session:
        assert session.execute(text("SELECT count(*) FROM processing_jobs WHERE status='failed'")).scalar_one() == 0


@pytest.mark.parametrize('status,charged', [(401, False), (403, False), (429, True), (500, True)])
def test_only_refused_credentials_are_free(isolated_db, monkeypatch, status, charged):
    import httpx
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    xml = f'''<rss><channel><item><title>GitHub security release</title>
    <link>https://blog.github.com/changelog/security-release/</link>
    <description>GitHub reports a security release for Actions with documented workflow policy changes and guidance for engineers reviewing their affected repositories.</description>
    <pubDate>{when}</pubDate></item></channel></rss>'''

    def refused(*args):
        request = httpx.Request('POST', 'https://api.openai.com/v1/responses')
        raise httpx.HTTPStatusError('refused', request=request, response=httpx.Response(status, request=request))

    pipeline.seed_rss_sources()
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (xml, 200, None, None))
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    monkeypatch.setattr(pipeline, 'analyze', refused)
    pipeline.manual_recheck('github-changelog'); drain()
    usage = ai_budget.usage_snapshot()
    assert usage['failed'] == 1 and usage['reserved_usd'] == 0
    assert usage['spent_usd'] == (ai_budget.RESERVATION_MICROUSD / 1_000_000 if charged else 0)


def google_feed(address, text_body='Cloud security teams should review identity controls this week.'):
    when = datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
    return f'''<rss><channel><item><title>Cloud security lessons from 2026</title>
    <link>https://cloud.google.com/blog/products/identity-security/lessons</link>
    <description><![CDATA[<p>{text_body}</p><div class="block-aside"><dl><dt>aside_block</dt>
    <dd>&lt;ListValue: [StructValue([(&#x27;body&#x27;, &lt;wagtail.rich_text.RichText object at {address}&gt;)])]&gt;</dd></dl></div>
    <p>Attackers target weak access policies, and administrators can reduce exposure by enforcing them.</p>]]></description>
    <pubDate>{when}</pubDate></item></channel></rss>'''


def test_feed_noise_never_reaches_ai_but_real_edits_do(isolated_db, monkeypatch):
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    calls = []

    def analysis(title, excerpt, url, **kw):
        calls.append(excerpt)
        raise AnalysisError('AI analysis did not complete', {'input_tokens': 10, 'output_tokens': 5})

    monkeypatch.setattr(pipeline, 'analyze', analysis)
    feed = {}
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (feed['xml'], 200, None, None))
    pipeline.seed_rss_sources()
    for number in range(5):
        feed['xml'] = google_feed(hex(0x7fdf106a5cd0 + number * 4096))
        pipeline.manual_recheck('gcp-blog'); drain()
    assert len(calls) == 1
    assert 'ListValue' not in calls[0] and 'aside_block' not in calls[0]
    assert 'identity controls' in calls[0] and 'Attackers target' in calls[0]
    feed['xml'] = google_feed('0x7fdf106a5cd0', 'Google fixed an exploited identity flaw; administrators must patch today.')
    pipeline.manual_recheck('gcp-blog'); drain()
    assert len(calls) == 2


def test_one_story_cannot_exceed_its_daily_ai_revisions(isolated_db, monkeypatch):
    monkeypatch.setenv('AUTOMATED_PIPELINE', '1')
    monkeypatch.setattr(pipeline, 'intelligence_configured', lambda: True)
    calls = []

    def analysis(title, excerpt, url, **kw):
        calls.append(excerpt)
        raise AnalysisError('AI analysis did not complete', {'input_tokens': 10, 'output_tokens': 5})

    monkeypatch.setattr(pipeline, 'analyze', analysis)
    feed = {}
    monkeypatch.setattr(pipeline, 'get_html', lambda source, url, **kw: (feed['xml'], 200, None, None))
    pipeline.seed_rss_sources()
    for number in range(8):
        feed['xml'] = google_feed('0x7fdf106a5cd0', f'Security teams have {number} new identity controls to review.')
        pipeline.manual_recheck('gcp-blog'); drain()
    assert len(calls) == pipeline.MAX_AI_REVISIONS_PER_DAY
    with isolated_db.begin() as session:
        session.execute(text("UPDATE ai_requests SET created_at='2000-01-01T00:00:00+00:00'"))
    feed['xml'] = google_feed('0x7fdf106a5cd0', 'Security teams have 99 new identity controls to review.')
    pipeline.manual_recheck('gcp-blog'); drain()
    assert len(calls) == pipeline.MAX_AI_REVISIONS_PER_DAY + 1


def test_story_comparison_keeps_material_differences():
    from backend.auto_pipeline import same_story_text
    base = 'Advisory\nAffected versions are < 1.2.3 on Linux.'
    assert same_story_text(base, 'Advisory\nAffected  versions are < 1.2.3 on Linux.\u2060')
    assert not same_story_text(base, base.replace('< 1.2.3', '<= 1.2.3'))
    assert not same_story_text(base, base.replace('1.2.3', '1.2.4'))
    assert not same_story_text(base, base + ' Exploitation has been observed.')
    body = 'Title\n' + 'word ' * 900
    noisy = (body[:500] + 'aside_block <ListValue: [x at 0x7fdf106a5cd0]> ' + body[500:])[:4000]
    assert same_story_text(noisy, body[:4000])
