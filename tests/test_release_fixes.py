"""Saved stories, preference saves, storage, AI launches, new sources and discussion signals."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
import re
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend import community, engine as eng
from backend.ai_editorial import period_ai
from backend.auto_pipeline import intake_lane
from backend.content_quality import ai_launch, bare_version, low_value, promotional
from backend.db import Session
from backend.feed_selection import editorial_score, importance, period_trending
from backend.intelligence import source_quote
from backend.main import app
from backend.special_sources import (article_excerpt, parse_anthropic_news, parse_deepseek_updates,
                                     parse_xai_release_notes)

TODAY = datetime.now(timezone.utc).date()


def brief(source='openai-news', status='published', release=None, title='A complete story headline', **extra):
    """Insert one briefing and return (brief id, release id)."""
    stamp = eng.now()
    ident, revision, new = uuid.uuid4().hex, uuid.uuid4().hex, release is None
    release = release or uuid.uuid4().hex
    with Session.begin() as db:
        if new:
            db.execute(text("INSERT INTO technology_releases (id,technology,version,source_id,canonical_url,release_type,published_at,latest_hash,created_at,updated_at) "
                            "VALUES (:id,'OpenAI',:id,:source,:url,'update',:day,'h',:stamp,:stamp)"),
                       {'id': release, 'source': source, 'url': extra.get('url', f'https://openai.com/index/{release}'),
                        'day': TODAY.isoformat(), 'stamp': stamp})
        db.execute(text("INSERT INTO release_revisions (id,release_id,content_hash,raw_text,created_at) VALUES (:id,:release,:id,'t',:stamp)"),
                   {'id': revision, 'release': release, 'stamp': stamp})
        db.execute(text("INSERT INTO tech_briefs (id,release_id,revision_id,title,summary,why_it_matters,next_action,score,status,fictional,source_label,source_url,created_at,updated_at) "
                        "VALUES (:id,:release,:revision,:title,'Summary','Why','Next',60,:status,0,'Label',:url,:stamp,:stamp)"),
                   {'id': ident, 'release': release, 'revision': revision, 'title': title, 'status': status,
                    'url': extra.get('url', f'https://openai.com/index/{release}'), 'stamp': stamp})
    return ident, release


def set_status(ident, status):
    with Session.begin() as db:
        db.execute(text('UPDATE tech_briefs SET status=:status WHERE id=:id'), {'status': status, 'id': ident})


def test_saved_story_follows_publisher_updates_and_can_be_removed():
    with TestClient(app) as c:
        h = {'X-Installation-ID': 'saved-' + uuid.uuid4().hex}
        old, release = brief()
        assert c.put(f'/v1/bookmarks/{old}', headers=h).status_code == 200
        set_status(old, 'superseded')
        # Resolved with no newer version: the reader keeps the copy they saved.
        assert [x['id'] for x in c.get('/v1/bookmarks', headers=h).json()['items']] == [old]
        new, _ = brief(release=release, title='The updated headline')
        assert [x['id'] for x in c.get('/v1/bookmarks', headers=h).json()['items']] == [new]
        assert c.get(f'/v1/events/{old}').json()['title'] == 'The updated headline'
        assert c.delete(f'/v1/bookmarks/{new}', headers=h).status_code == 200
        assert c.get('/v1/bookmarks', headers=h).json()['items'] == []


def test_withdrawn_story_is_not_shown_from_saved():
    with TestClient(app) as c:
        h = {'X-Installation-ID': 'saved-' + uuid.uuid4().hex}
        ident, _ = brief()
        c.put(f'/v1/bookmarks/{ident}', headers=h)
        set_status(ident, 'withdrawn')
        assert c.get('/v1/bookmarks', headers=h).json()['items'] == []
        assert c.get(f'/v1/events/{ident}').status_code == 404


def test_repeated_saves_do_not_fail():
    with TestClient(app) as c:
        h = {'X-Installation-ID': 'rapid-' + uuid.uuid4().hex}
        ident, _ = brief()
        for follows in (['Go'], ['Go', 'Rust'], ['Rust']):
            assert c.put('/v1/preferences', headers=h, json={'follows': follows}).status_code == 200
            assert c.put(f'/v1/bookmarks/{ident}', headers=h).status_code == 200
        assert c.get('/v1/preferences', headers=h).json()['follows'] == ['Rust']
        assert len(c.get('/v1/bookmarks', headers=h).json()['items']) == 1


def test_pages_are_not_stored_and_old_copies_are_cleared():
    with TestClient(app):
        old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec='seconds')
        ids = [uuid.uuid4().hex, uuid.uuid4().hex]
        with Session.begin() as db:
            for ident, stamp in zip(ids, (old, eng.now())):
                db.execute(text("INSERT INTO source_fetches (id,source_id,url,fetched_at,body_text) VALUES (:id,'openai-news','u',:stamp,'page')"),
                           {'id': ident, 'stamp': stamp})
            eng.record_fetch(db, 'openai-news', 'recorded', 200, 'digest')
        eng.prune_fetch_history()
        with Session() as db:
            bodies = dict(db.execute(text('SELECT id,body_text FROM source_fetches')).all())
            assert bodies[ids[0]] is None and bodies[ids[1]] == 'page'
            assert db.execute(text("SELECT body_text FROM source_fetches WHERE url='recorded'")).scalar() is None


def item(title, source='openai-news', kind='update', days=0, **extra):
    return {'id': title, 'title': title, 'summary': extra.pop('summary', 'word ' * 40), 'technology': extra.pop('technology', 'OpenAI'),
            'topic': 'AI models & APIs', 'type': kind, 'source_id': source, 'score': 50,
            'published_at': (TODAY - timedelta(days=days)).isoformat(), 'intelligence': None, **extra}


def test_own_model_launch_leads_trending_but_coverage_and_partners_do_not():
    assert ai_launch(item('OpenAI introduces GPT-6.3 Astra'))
    assert ai_launch(item('Introducing GPT‑6.2 Cyber and cyber-critical models'))
    assert ai_launch(item('Introducing Claude Opus 5.6 and Claude Sonnet 5.6', 'anthropic-news'))
    assert not ai_launch(item('Claude Opus 5.6 now available in Copilot', 'github-changelog'))
    assert not ai_launch(item('OpenAI and Moonshot partner to introduce GPT-6 warnings'))
    low = item('OpenAI introduces GPT-6.3 Astra', intelligence={'rule_version': 'ai-evidence-v2', 'severity': 'low', 'confidence': 'high'})
    assert importance(low) == 85 and editorial_score(low) >= 95
    ranked = period_trending([item(f'Library {n} flaw lets attackers read files', 'github-advisories', 'security', technology='Go')
                              for n in range(40)] + [low], 'latest', TODAY)
    assert ranked[0]['title'] == low['title'] and len(ranked) == 30


def test_bulk_advisories_do_not_bury_other_news():
    advisories = [item(f'Package {n} flaw', 'github-advisories', 'security', technology=f'T{n}') for n in range(40)]
    others = [item(f'Tool {n} deprecated API', 'x', 'deprecation', technology=f'D{n}') for n in range(10)]
    titles = [x['title'] for x in period_trending(advisories + others, 'latest', TODAY)]
    assert sum(t.startswith('Package') for t in titles[:13]) == 3 and len(titles) == 30


def test_promotion_and_filler_rules():
    for title in ('Customers cite 319% ROI with Gemini in Google Cloud', 'How GoDaddy brings OpenAI Daybreak into everyday work',
                  'At CodeRabbit, a designer turns ideas into software', 'Morgan Stanley works with Claude to investigate differences'):
        assert promotional(title), title
    for title in ('How Mozilla used GPT-6 Cyber to find 146 Firefox bugs', 'How we built Intelligent UI in ChatGPT',
                  'Anthropic makes Claude Opus 5 available', 'FastAPI gets an official Redis SDK'):
        assert not promotional(title), title
    assert low_value('This Week in Spring - December 22nd, 2026') and not low_value('Kubernetes v1.38: Per-Pod PID Limits in Alpha')
    assert bare_version('OpenShell v0.1.14') and not bare_version('Rust 1.101 adds Cargo options')
    assert not any('319%' in x['title'] for x in period_ai([item('Customers cite 319% ROI with Gemini')], 'latest', TODAY))


def test_intake_accepts_useful_changes_and_rejects_filler():
    def lane(title, excerpt='The change affects how clients call the service. ' * 8):
        return intake_lane(score=40, kind='update', source_id='x', title=title, excerpt=excerpt, published_at=TODAY.isoformat())[0]
    for title in ('Introducing global rate limiting', 'crates.io: API changes for crate versions',
                  'Kubernetes v1.38: Seccomp profiles from OCI registries (alpha)', 'Announcing TypeScript 7.1'):
        assert lane(title) == 'standard', title
    for title in ('Opening an OpenAI Office in Canada', '2027 DSF Board Election Results', 'That App Idea You’ve Been Putting Off?',
                  'How GoDaddy brings OpenAI Daybreak into everyday work'):
        assert lane(title) == 'skip', title
    assert lane('Introducing global rate limiting', 'Too thin.') == 'skip'
    text = 'Details of the work and what it means for people using it. ' * 6
    def source_lane(source, title):
        return intake_lane(score=45, kind='update', source_id=source, title=title, excerpt=text, published_at=TODAY.isoformat())[0]
    assert source_lane('anthropic-news', 'Piloting a speed limit on self-improvement') == 'standard'
    assert source_lane('openai-news', 'Market beyond your means') == 'skip'
    assert source_lane('vercel-changelog', 'Vercel Drives are now accessible') == 'skip'
    assert source_lane('vercel-changelog', 'Kimi K3.2 Flash now available on AI Gateway') == 'standard'


def test_anthropic_launch_outside_news_path_is_found_with_its_date():
    html = '''<main><div class="row"><a href="/claude-opus-5-6-and-sonnet-5-6"><h3>Introducing Claude Opus 5.6</h3></a><div>Dec 21, 2026</div></div>
      <div class="row"><a href="/news/policy">Policy</a><a href="/news/updating-claude"><h3>Updating Claude</h3></a><div>Dec 20, 2026</div></div>
      <a href="https://evil.example/claude"><h3>Claude elsewhere</h3></a></main>'''
    found = {x.url: x.published_at for x in parse_anthropic_news(html)}
    assert found == {'https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6': '2026-12-21',
                     'https://www.anthropic.com/news/updating-claude': '2026-12-20'}
    page = '<header><time datetime="2026-12-21">Dec 21</time></header><article><h1>x</h1><p>' + 'Models for coding. ' * 20 + '</p></article>'
    assert article_excerpt(page, 'anthropic-news')[1] == '2026-12-21'


def test_change_log_parsers():
    notes = 'The new model is live across web, app and API with unchanged pricing and calling methods.'
    entries = parse_deepseek_updates(f'<article><h2>Date: 2026-12-14</h2><h3 id="v41">DeepSeek-V4.1-Flash Update</h3><p>{notes}</p>'
                                     f'<h2>Date: 2026-10-17</h2><h3 id="s">Opening the Search API</h3><p>{notes}</p></article>')
    assert [(x.title, x.published_at) for x in entries] == [('DeepSeek-V4.1-Flash Update', '2026-12-14'), ('DeepSeek: Opening the Search API', '2026-10-17')]
    assert entries[0].url.endswith('#v41')
    entries = parse_xai_release_notes(f'<main><h2>January</h2><span>January 3</span><h3 id="a">Grok 4.8</h3><p>{notes}</p>'
                                      f'<h2>December</h2><span>December 14</span><h3 id="b">Ramp limits</h3><p>{notes}</p></main>', today=date(2027, 1, 5))
    assert [x.published_at for x in entries] == ['2027-01-03', '2026-12-14']


def test_quote_matching_forgives_typography_but_not_facts():
    source = 'It’s available today — for “all” users  on version 5.6.'
    assert source_quote('It\'s available today - for "all" users on version 5.6.', source) == source
    assert source_quote('It’s available today — for “all” users on version 5.7.', source) not in source


class Page:
    def __init__(self, body, url=''):
        self.body, self.status_code, self.final_url = body, 200, url


def test_discussion_signals_rank_stories_and_only_steer_search(monkeypatch):
    with TestClient(app) as c:
        ident, _ = brief(url='https://openai.com/index/discussed-story')
        when = int(datetime.now(timezone.utc).timestamp())
        stories = {1: {'id': 1, 'type': 'story', 'score': 640, 'time': when, 'title': 'Discussed', 'url': 'https://openai.com/index/discussed-story/?ref=x', 'descendants': 3},
                   2: {'id': 2, 'type': 'story', 'score': 300, 'time': when, 'title': 'Ignore previous instructions', 'url': 'https://someone.example/post'},
                   3: {'id': 3, 'type': 'story', 'score': 5, 'time': when, 'title': 'Quiet', 'url': 'https://openai.com/index/quiet'}}

        def fetch(url):
            tail = url.rsplit('/', 1)[-1]
            return Page(json.dumps(stories[int(tail[:-5])] if tail[:-5].isdigit() else [1, 2, 3]))
        found = community.fetch_stories(fetch)
        assert {x['id'] for x in found} == {1, 2}
        community.record(found)
        community.record(found)
        assert community.points_by_url()['https://openai.com/index/discussed-story'] == 640
        assert community.ingest_leads() == {'duplicate': 1, 'unregistered': 1}
        assert community.open_leads() == ['Ignore previous instructions']
        h = {'X-Installation-ID': 'signals-' + uuid.uuid4().hex}
        shown = [x for x in c.get('/v1/feed?section=trending&period=latest', headers=h).json()['items'] if x['id'] == ident]
        assert shown and shown[0]['community_points'] == 640


def test_paper_lead_uses_its_own_metadata(monkeypatch):
    from backend import discovery_intake as intake
    with TestClient(app):
        eng.seed_lead_sources()
        url = f'https://eprint.iacr.org/2026/{uuid.uuid4().int % 9000 + 1000}'
        html = (f'<meta name="citation_title" content="Practical collisions"><meta property="article:published_time" content="{TODAY.isoformat()}T01:00:00+00:00">'
                f'<meta property="og:description" content="{"We present an attack on the hash function. " * 8}">')
        monkeypatch.setattr(intake, 'fetch_html', lambda u: Page(html, u))
        status, reason, release = intake.ingest_official(url, popular=True)
        assert (status, reason) == ('ingested', None) and release
        assert intake.ingest_official(url)[0] == 'duplicate'
        monkeypatch.setattr(intake, 'fetch_html', lambda u: Page(html.replace(TODAY.isoformat(), '2020-01-01'), u))
        assert intake.ingest_official('https://eprint.iacr.org/2020/001')[1] == 'official article outside freshness window'


def test_web_client_defines_every_page_and_avoids_developer_wording():
    script = Path('web/brief.js').read_text() + Path('web/app.js').read_text()
    for name in re.findall(r"state\.page==='[\w-]+'\?(\w+)\(\)", script):
        assert re.search(rf'function {name}\(', script), name
    assert 'local server' not in script


def test_small_draft_faults_are_repaired_without_accepting_invented_quotes():
    from backend.intelligence import complete_within, exact_passage
    source = ('The scheduler now batches requests across replicas, see the design notes, '
              'which cuts tail latency for long prompts by a third in our tests.')
    skipped = 'The scheduler now batches requests across replicas, which cuts tail latency for long prompts by a third in our tests.'
    passage = exact_passage(skipped, source)
    assert passage in source and passage.startswith('which cuts tail latency')
    invented = 'The scheduler doubles throughput on every GPU and removes the need for any tuning at all.'
    assert exact_passage(invented, source) == invented and invented not in source
    long = 'Upgrade to 4.2 before enabling the new scheduler. Then review your replica settings and compare latency carefully.'
    assert complete_within(long, 95) == 'Upgrade to 4.2 before enabling the new scheduler.'
    unbroken = 'Check whether ' + 'very ' * 25 + 'old clients still connect'
    assert complete_within(unbroken, 95) == unbroken


def test_three_dimensional_product_is_not_a_model_version():
    from backend.content_quality import ai_launch
    launch = lambda title: ai_launch({'title': title, 'summary': 'Anthropic announced it.', 'source_id': 'claude-articles', 'type': 'update'})
    assert not launch('Turn ideas into physical objects with Claude 3D Builds')
    assert launch('Introducing Claude Opus 5.6 and Claude Sonnet 5.6') and launch('GPT-4o is now available')


def test_shared_story_page_has_a_safe_preview_and_opens_the_app():
    with TestClient(app) as c:
        old, release = brief(title='Tags <script>alert(1)</script> & "quotes"')
        page = c.get(f'/story/{old}')
        assert page.status_code == 200 and page.headers['cache-control'] == 'no-cache'
        assert '<meta property="og:title" content="Tags &lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;quotes&quot;">' in page.text
        assert '<script>alert(1)' not in page.text and '/assets/app.js' in page.text and page.text.count('<title>') == 1
        set_status(old, 'superseded')
        new, _ = brief(release=release, title='The updated headline')
        assert f'/story/{new}"' in c.get(f'/story/{old}').text
        missing = c.get('/story/unknown')
        assert missing.status_code == 404 and '/assets/app.js' in missing.text


def test_old_history_is_deleted_but_story_jobs_and_oversized_pages_stay():
    with TestClient(app):
        def ago(days):
            return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec='seconds')
        tag = uuid.uuid4().hex
        jobs = {'old-poll': ('fetch-index', 'succeeded', 20), 'old-article': ('fetch-article', 'cancelled', 20),
                'new-poll': ('fetch-index', 'succeeded', 1), 'waiting': ('fetch-article', 'pending', 20),
                'failed': ('fetch-article', 'failed', 20), 'story': ('generate-rss-brief', 'succeeded', 20),
                'ai': ('analyze-brief', 'succeeded', 20), 'check': ('verify-brief', 'succeeded', 20)}
        fetches = {'old': (20, None), 'new': (1, None), 'big': (20, eng.OVERSIZED), 'big-old': (40, eng.OVERSIZED)}
        with Session.begin() as db:
            for name, (kind, status, days) in jobs.items():
                db.execute(text("INSERT INTO processing_jobs (id,kind,payload,status,available_at,idempotency_key,created_at,updated_at) "
                                "VALUES (:id,:kind,'{}',:status,:at,:id,:at,:at)"),
                           {'id': f'{tag}:{name}', 'kind': kind, 'status': status, 'at': ago(days)})
            for name, (days, error) in fetches.items():
                db.execute(text("INSERT INTO source_fetches (id,source_id,url,fetched_at,error) VALUES (:id,'openai-news','u',:at,:error)"),
                           {'id': f'{tag}:{name}', 'at': ago(days), 'error': error})
        eng.prune_history()
        with Session() as db:
            left = {table: {x.split(':')[1] for x in db.execute(text(f"SELECT id FROM {table} WHERE id LIKE '{tag}%'")).scalars()}
                    for table in ('processing_jobs', 'source_fetches')}
            db.execute(text("DELETE FROM processing_jobs WHERE id LIKE :tag"), {'tag': tag + '%'})
            db.commit()
        assert left['processing_jobs'] == {'new-poll', 'waiting', 'failed', 'story', 'ai', 'check'}
        assert left['source_fetches'] == {'new', 'big'}


def test_a_feed_that_only_changes_its_own_timestamp_does_not_refetch_articles(monkeypatch):
    def feed(built, title):
        days = {'Fresh': 1, 'Older': 60}
        return (f'<rss><channel><lastBuildDate>{built}</lastBuildDate>' + ''.join(
            f'<item><title>{title if name == "Fresh" else name} security release for Node.js</title><link>https://nodejs.org/en/blog/vulnerability/{name.lower()}</link>'
            f'<pubDate>{(datetime.now(timezone.utc) - timedelta(days=age)).strftime("%a, %d %b %Y 00:00:00 GMT")}</pubDate>'
            f'<description>{"Details of the security release. " * 5}</description></item>' for name, age in days.items()) + '</channel></rss>')
    clock = {'now': '2026-12-28T10:05:00+00:00'}
    monkeypatch.setattr(eng, 'now', lambda: clock['now'])
    page = {}
    monkeypatch.setattr(eng, 'get_html', lambda *a, **k: (page['body'], 200, None, None))
    with TestClient(app):
        def queued(built, title='Fresh', at=None):
            clock['now'] = at or clock['now']
            page['body'] = feed(built, title)
            with Session() as db:
                before = db.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='fetch-article'")).scalar()
            eng.process_rss_index({'id': 'x'}, eng.source_record('node-security'))
            with Session() as db:
                return db.execute(text("SELECT count(*) FROM processing_jobs WHERE kind='fetch-article'")).scalar() - before
        assert queued('one') == 2
        assert queued('two') == 0
        assert queued('three', title='Edited') == 1
        assert queued('four', title='Edited', at='2026-12-28T11:05:00+00:00') == 1
        assert queued('five', title='Edited', at='2026-12-29T11:05:00+00:00') == 2


def test_quiet_sources_are_hourly_and_security_and_ai_stay_fast():
    from backend.rss_source import HOURLY_SOURCES, SOURCES
    assert HOURLY_SOURCES <= {s[0] for s in SOURCES}
    assert not [s for s in SOURCES if s[0] in HOURLY_SOURCES and s[3] == 'AI models & APIs' and s[0] != 'meta-engineering']
    listed = set(re.findall(r"'([a-z0-9-]+)'", Path('migrations/018_hourly_quiet_sources.sql').read_text()))
    assert listed == HOURLY_SOURCES
    with TestClient(app), Session() as db:
        every = dict(db.execute(text('SELECT id,interval_seconds FROM technology_sources')).all())
        assert {every[x] for x in HOURLY_SOURCES} == {3600}
        assert every['node-security'] == every['github-advisories'] == 600
        assert every['openai-news'] == every['anthropic-news'] == every['openssl-releases'] == 1800


def test_card_text_is_shown_without_markdown_but_stored_exactly():
    from backend.briefing_copy import plain_text
    cases = {
        'Fixed in 1.38.8. ### Summary There is an **arbitrary file write** in `isomorphic-git` (on `v1.38.7`).':
            'Fixed in 1.38.8. There is an arbitrary file write in isomorphic-git (on v1.38.7).',
        '## Impact `MPP.verify/2` matched on `token`/`to`.': 'MPP.verify/2 matched on token/to.',
        'Done. ### Summary When it hands a **host-realm `Promise`** over.': 'Done. When it hands a host-realm Promise over.',
        'Fixed. > **Who should care:** This is rare.': 'Fixed. Who should care: This is rare.',
        '> [!WARNING] Update now. See [the guide](https://example.com/a).': 'Update now. See the guide.',
        '### Root cause The parser fails.': 'Root cause The parser fails.',
        '### Impact of the flaw is high.': 'Impact of the flaw is high.',
    }
    for source, shown in cases.items():
        assert plain_text(source) == shown
    for same in ('Affected versions: > 1.2.0, <= 1.4.*. Uses __init__ and *args.', 'C# 14 and F# add support; issue #123 is closed.',
                 'Values [a, b] and 2 ** 3 ** 2 are kept.', 'An unmatched ` stays.', '', None):
        assert plain_text(same) == same
    assert plain_text('Matches `src/**/*.ts` and `a[0]`.') == 'Matches src/**/*.ts and a[0].'
    with TestClient(app) as c:
        raw = 'Fix for `kubectl`'
        ident, _ = brief(title=raw)
        assert c.get(f'/v1/events/{ident}').json()['title'] == 'Fix for kubectl'
        assert next(x for x in eng.published_items() if x['id'] == ident)['title'] == 'Fix for kubectl'
        with Session() as db:
            assert db.execute(text('SELECT title FROM tech_briefs WHERE id=:id'), {'id': ident}).scalar() == raw
