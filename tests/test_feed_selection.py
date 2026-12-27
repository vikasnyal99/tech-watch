from datetime import date
from types import SimpleNamespace

from backend.feed_selection import importance, personal_feed, trending_feed, breaking_attention


TODAY = date(2026, 11, 4)


def item(technology, topic, title, kind='update', score=40):
    return {'id': technology + title, 'technology': technology, 'topic': topic,
            'title': title, 'summary': title + ' Official project details for engineers.',
            'type': kind, 'score': score, 'published_at': '2026-11-02'}


def preferences(**changes):
    return SimpleNamespace(**({'follows': [], 'topics': [], 'roles': [], 'signals': []} | changes))


def test_feed_follows_explicit_interests_not_global_importance():
    items = [item('PHP', 'Backend & APIs', 'PHP security release', 'security', 90),
             item('AWS', 'Cloud infrastructure', 'AWS service update'),
             item('React', 'Frontend & Web', 'React library update')]
    feed = personal_feed(items, preferences(follows=['React'], roles=['Software engineer']), TODAY)
    assert [x['technology'] for x in feed] == ['React']
    feed = personal_feed(items, preferences(topics=['Cloud infrastructure']), TODAY)
    assert [x['technology'] for x in feed] == ['AWS']
    assert len(personal_feed(items, preferences(), TODAY)) == 3


def test_trending_is_broad_but_requires_a_significant_change():
    items = [item('PHP', 'Backend & APIs', 'PHP security release', 'release', 65),
             item('GitHub', 'CI/CD & Developer tools', 'GitHub Actions blocked by default'),
             item('Kubernetes', 'Kubernetes & containers', 'Kubernetes major release', 'release', 75),
             item('AWS', 'Cloud infrastructure', 'AWS Continuum finds code vulnerabilities', 'security', 85),
             item('Redis', 'Data & databases', 'Redis weekly tutorial')]
    assert importance(items[3]) == 0  # A new security tool is not a security advisory.
    selected = trending_feed(items, today=TODAY)
    assert {x['technology'] for x in selected} == {'PHP', 'GitHub', 'Kubernetes'}
    assert selected[0]['technology'] == 'PHP'


def test_trending_drops_stale_news_but_keeps_active_incidents():
    old_news = item('Python', 'Backend & APIs', 'Python security release', 'security', 90)
    old_news['published_at'] = '2026-09-01'
    active_incident = item('Cloudflare', 'Reliability & observability', 'Regional service disruption', 'incident', 80)
    active_incident['published_at'] = '2026-09-01'
    active_incident['intelligence'] = {'rule_version': 'official-status-v1', 'severity': 'high'}
    assert trending_feed([old_news, active_incident], today=TODAY) == [active_incident]


def test_trending_keeps_critical_stories_above_diversity_penalties():
    critical = [item('Cloudflare', 'Reliability & observability', f'Cloudflare CVE-2026-{i:04d}', 'security', 75)
                for i in range(4)]
    for story in critical:
        story['intelligence'] = {'rule_version': 'ai-evidence-v2', 'severity': 'critical',
                                 'confidence': 'high', 'verification': {'supported': True}}
    high = item('GitHub', 'CI/CD & Developer tools', 'GitHub blocked by default', 'deprecation', 99)
    selected = trending_feed(critical + [high], today=TODAY)
    assert selected[:4] == critical
    assert selected[4] == high


def test_keywords_and_unverified_ai_cannot_create_breaking_tier():
    keyword = item('Python', 'Backend & APIs', 'Python critical security release', 'security', 99)
    ai_unverified = item('AWS', 'Cloud infrastructure', 'AWS service disruption', 'incident', 99)
    ai_unverified['intelligence'] = {'rule_version': 'ai-evidence-v2', 'severity': 'critical', 'confidence': 'high'}
    verified = item('Cloudflare', 'Cloud infrastructure', 'Cloudflare outage', 'incident', 90)
    verified['intelligence'] = {'rule_version': 'ai-evidence-v2', 'severity': 'critical',
                                'confidence': 'high', 'verification': {'supported': True}}
    assert importance(keyword) == importance(ai_unverified) == 85
    assert importance(verified) == 110
    assert breaking_attention([keyword, ai_unverified, verified], TODAY) == [verified]


def test_period_ranking_uses_fixed_scores_and_rolling_date_windows():
    from backend.feed_selection import period_trending, editorial_score
    nginx = item('NGINX', 'Security', 'NGINX security release', 'security', 85)
    nginx['published_at'] = '2026-11-01'
    nginx['intelligence'] = {'rule_version': 'ai-evidence-v2', 'severity': 'high',
        'confidence': 'high', 'urgency': 'high', 'change_significance': 'high',
        'verification': {'supported': True}}
    php = item('PHP', 'Security', 'PHP security release', 'security', 85)
    php['published_at'] = '2026-11-03'
    php['intelligence'] = {'rule_version': 'ai-evidence-v2', 'severity': 'high',
        'confidence': 'high', 'urgency': 'medium', 'change_significance': 'medium',
        'verification': {'supported': True}}
    old = dict(nginx, id='old', published_at='2026-10-06')
    future = dict(nginx, id='future', published_at='2026-11-05')
    assert editorial_score(nginx) > editorial_score(php)
    latest = period_trending([php, nginx, old, future], 'latest', TODAY)
    assert [x['id'] for x in latest] == [php['id'], nginx['id']]
    assert latest[1]['latest_fallback'] is True
    assert 'latest_fallback' not in nginx
    week = period_trending([php, nginx, old, future], 'week', TODAY)
    assert [x['id'] for x in week] == [nginx['id'], php['id']]
    assert period_trending([php, nginx, old, future], 'month', TODAY) == [nginx, php]
    assert period_trending([php, nginx], 'week', TODAY) == period_trending([php, nginx], 'week', TODAY)


def test_trending_excludes_release_metadata_without_hiding_explained_releases():
    from backend.feed_selection import period_trending
    raw = item('Linux', 'Cloud infrastructure', '6.18.71: longterm', 'release', 75)
    raw['source_id'] = 'linux-releases'
    raw['summary'] = 'Version: 6.18.71 Source: linux.tar.xz ChangeLog: ChangeLog-6.18.71'
    explained = dict(raw, id='explained', title='Linux 6.18.71 fixes GPU queue handling',
                     summary='The Linux stable update changes GPU queue handling for processes that exit.')
    links = dict(raw, id='links', technology='Elasticsearch', source_id='elasticsearch-releases',
                 title='Elasticsearch 9.5.9',
                 summary='Downloads: https://example.org/download Release notes: https://example.org/notes')
    assert period_trending([raw, explained, links], 'latest', TODAY) == [explained]
    assert trending_feed([raw, explained, links], today=TODAY) == [explained]


def test_kernel_maintenance_does_not_inherit_whole_platform_reach():
    from backend.feed_selection import editorial_score
    patch = item('Linux', 'Cloud infrastructure', 'Linux fixes a hardware driver', 'release', 75)
    patch['source_id'] = 'linux-releases'
    ordinary = dict(patch, source_id='other-linux-source')
    assert editorial_score(ordinary, TODAY) - editorial_score(patch, TODAY) == 15
    security = dict(patch, type='security', title='Linux security advisory')
    assert editorial_score(security, TODAY) == editorial_score(dict(security, source_id='other-linux-source'), TODAY)


def test_editorial_override_is_evidence_scoped_and_expires():
    from backend.feed_selection import editorial_score
    story = item('NGINX', 'Security', 'NGINX security release', 'security', 85)
    story['intelligence'] = {'rule_version': 'editorial-evidence-v1', 'severity': 'high',
        'ranking_override': {'score': 92, 'reason': 'Broad infrastructure vulnerability', 'until': '2026-11-05'}}
    assert editorial_score(story, TODAY) == 92
    assert editorial_score(story, date(2026, 11, 6)) < 92
    story['intelligence']['rule_version'] = 'ai-evidence-v2'
    assert editorial_score(story, TODAY) < 92


def test_combined_devops_cloud_sre_covers_both_previous_roles():
    from backend.data import ROLES
    from backend.feed_selection import ROLE_TOPICS

    combined = 'DevOps / cloud / SRE'
    assert combined in ROLES
    assert 'DevOps / cloud engineer' not in ROLES
    assert 'SRE' not in ROLES
    assert ROLE_TOPICS[combined] == ROLE_TOPICS['DevOps / cloud engineer'] | ROLE_TOPICS['SRE']
    assert ROLE_TOPICS['DevOps / cloud engineer']
    assert ROLE_TOPICS['SRE']


def test_latest_fallback_is_bounded_deduplicated_and_keeps_fresh_first():
    from backend.feed_selection import period_trending
    fresh = [dict(item('Python', 'Security', f'Fresh security release {i}', 'security', 85), id=f'f{i}', published_at='2026-11-04') for i in range(2)]
    older = [dict(item('PHP', 'Security', f'Older security release {i}', 'security', 85), id=f'o{i}', published_at='2026-10-31') for i in range(35)]
    older[1]['summary'] = older[0]['summary'] = 'CVE-2026-12345 security issue'
    result = period_trending(fresh + older, 'latest', TODAY)
    assert len(result) == 30
    assert len(period_trending(fresh + older, 'latest', TODAY, extended=False)) == 10
    assert {x['id'] for x in result[:2]} == {'f0', 'f1'}
    assert all(x.get('latest_fallback') for x in result[2:])
    assert sum('CVE-2026-12345' in x['summary'] for x in result) <= 1
    assert len(period_trending(older[:2], 'latest', TODAY)) == 1
    assert not period_trending([dict(older[0], published_at='2026-10-05')], 'latest', TODAY)
    assert not any(x.get('latest_fallback') for x in period_trending(fresh + older, 'week', TODAY))


def test_latest_interleaves_older_stories_from_other_technologies():
    from backend.feed_selection import period_trending
    aws = [dict(item('AWS', 'Security', f'AWS CVE-2026-{i:05d} security bulletin', 'security', 85),
                id=f'aws-{i}', published_at='2026-10-31') for i in range(4)]
    rust = dict(item('Rust', 'Languages', 'Rust security release', 'security', 85),
                id='rust', published_at='2026-10-31')
    titles = [x['technology'] for x in period_trending(aws + [rust], 'latest', TODAY)]
    assert titles[0] == 'AWS'
    assert titles[1] == 'Rust'


def test_trending_excludes_unverified_release_candidates():
    from backend.feed_selection import period_trending
    rc = item('Vue', 'Frontend & Web', 'v3.6.0-rc.17', 'release', 75)
    rc['published_at'] = TODAY.isoformat()
    assert period_trending([rc], 'latest', TODAY) == []
    stable = dict(rc, title='v3.6.0')
    assert period_trending([stable], 'latest', TODAY) == []
    named = dict(rc, title='Vue 3.6.0 improves server rendering')
    assert len(period_trending([named], 'latest', TODAY)) == 1


def test_month_fallback_is_dated_and_bounded():
    from backend.feed_selection import period_trending
    older = dict(item('Python', 'Security', 'Python security release', 'security', 85), published_at='2026-09-15')
    too_old = dict(older, id='expired', published_at='2026-07-01')
    result = period_trending([older, too_old], 'month', TODAY)
    assert len(result) == 1 and result[0]['latest_fallback'] is True


def test_ai_period_prioritizes_official_model_launch_and_labels_fallback():
    from backend.ai_editorial import period_ai
    launch = dict(item('OpenAI', 'AI models & APIs', 'Introducing GPT‑6.3 Astra'),
                  id='launch', source_id='openai-news', published_at=TODAY.isoformat())
    package = dict(item('Go', 'Security', 'MCP server security vulnerability', 'security', 95),
                   id='package', source_id='github-advisories', published_at=TODAY.isoformat())
    old = dict(launch, id='older', title='Introducing GPT-6.2 Astra', published_at='2026-10-31')
    result = period_ai([package, old, launch], 'latest', TODAY)
    assert [x['id'] for x in result] == ['launch', 'package', 'older']
    assert result[-1]['latest_fallback'] is True
    assert [x['id'] for x in period_ai([package, old, launch], 'week', TODAY)][0] == 'launch'
    assert [x['id'] for x in period_ai([package, old, launch], 'latest', TODAY, extended=False)] == ['launch', 'package']


def test_diverse_order_scores_each_story_once_and_keeps_the_exact_ranking():
    import random
    from collections import Counter
    from backend.feed_selection import diverse_order

    def reference(items, value, penalty):
        remaining, ordered, technologies, topics = list(items), [], Counter(), Counter()
        while remaining:
            best = max(range(len(remaining)), key=lambda i: (
                value(remaining[i]) - penalty * technologies[remaining[i]['technology']]
                - 3 * topics[remaining[i]['topic']], remaining[i].get('published_at') or '', -i))
            item = remaining.pop(best)
            ordered.append(item)
            technologies[item['technology']] += 1
            topics[item['topic']] += 1
        return ordered

    rng = random.Random(7)
    for size in (0, 1, 2, 40, 150):
        for penalty in (9, 4):
            items = [{'id': n, 'technology': f't{rng.randrange(12)}', 'topic': f'p{rng.randrange(4)}',
                      'published_at': rng.choice([None, '2026-12-01', '2026-12-02']), 'score': rng.randrange(30)}
                     for n in range(size)]
            calls = []
            result = diverse_order(items, lambda x: calls.append(x['id']) or x['score'], technology_penalty=penalty)
            assert result == reference(items, lambda x: x['score'], penalty)
            assert len(calls) == size
