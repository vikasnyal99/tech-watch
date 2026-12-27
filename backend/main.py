import json
import os
from html import escape
from pathlib import Path
import re
from datetime import date, datetime, timezone
from typing import Annotated
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text
from backend.db import Session, migrate
from backend.rate_limit import RateLimitMiddleware
from backend.request_safety import RequestSafetyMiddleware
from backend.data import fixture_items, TECHNOLOGIES, TOPICS, ROLES
from backend.feed_selection import personal_feed, trending_feed, period_trending, editorial_score, breaking_attention, importance, ROLE_TOPICS, diverse_order, freshness, story_quality
from backend.rss_source import SOURCES
from backend.ai_editorial import developer_ai_relevant, ai_editorial_value, period_ai
from backend.ai_budget import usage_snapshot
from backend.community import with_points
from backend.morning_brief import build as build_brief, zone
from backend import push
from backend.service_health import service_snapshot
from backend.pipeline import ingest
from backend.engine import (seed_source, seed_rss_sources, published_items, saved_items, review_queue, attention_queue, review_decision,
                            manual_recheck, edit_brief, source_health, configure_source, event_detail, draft_detail, pipeline_health)

@asynccontextmanager
async def lifespan(app):
    migrate()
    seed_source()
    seed_rss_sources()
    yield

app = FastAPI(title='TechWatch', lifespan=lifespan)
app.add_middleware(RequestSafetyMiddleware)
# Added last so it runs first, before request bodies are read.
app.add_middleware(RateLimitMiddleware)
app.mount('/assets', StaticFiles(directory='web'), name='assets')

class Preferences(BaseModel):
    roles: list[str] = []
    topics: list[str] = []
    follows: list[str] = []
    signals: list[str] = []
    alert_delivery: str = 'in_app'
    text_size: str = 'regular'
    reduced_motion: bool = False
    onboarded: bool = False

PreferenceValue = Annotated[str, StringConstraints(max_length=128)]


class PreferencesUpdate(Preferences):
    # Apply bounded input limits without changing how existing records are read.
    roles: list[PreferenceValue] = Field(default_factory=list, max_length=100)
    topics: list[PreferenceValue] = Field(default_factory=list, max_length=100)
    follows: list[PreferenceValue] = Field(default_factory=list, max_length=100)
    signals: list[PreferenceValue] = Field(default_factory=list, max_length=100)
    alert_delivery: Annotated[str, StringConstraints(max_length=40)] = 'in_app'
    text_size: Annotated[str, StringConstraints(max_length=40)] = 'regular'


def new_installation_preferences():
    # Defaults apply only when no preference record exists. Explicitly empty
    # choices in saved preferences must stay empty.
    return Preferences(
        roles=['Software engineer'],
        topics=['Backend & APIs', 'Frontend & Web', 'Cloud infrastructure', 'Security', 'Data & databases'],
        follows=['Python', 'Node.js', 'Java', 'Go', 'AWS', 'Google Cloud', 'Azure',
                 'Cloudflare', 'Akamai', 'AI models', 'React', 'PostgreSQL', 'Redis', 'MySQL'],
        signals=['Security', 'Breaking changes'],
        alert_delivery='push',
    )

class CandidateBatch(BaseModel):
    candidates: list[dict] = Field(default_factory=list)

class BriefEdit(BaseModel):
    title: str | None = None
    summary: str | None = None
    why_it_matters: str | None = None
    next_action: str | None = None
    severity: str | None = None
    evidence_quote: str | None = None
    rank_score: int | None = None
    rank_reason: str | None = None
    rank_until: str | None = None

class SourceConfig(BaseModel):
    enabled: bool | None = None
    interval_seconds: int | None = None

class EngagementUpdate(BaseModel):
    state: str = Field(pattern='^(seen|read|dismissed)$')

def installation(value: str | None):
    if not value or len(value) > 100 or not all(c.isalnum() or c in '-_' for c in value):
        raise HTTPException(400, 'Valid X-Installation-ID required')
    return value

def prefs(ident):
    with Session() as db:
        row = db.execute(text('SELECT data FROM preferences WHERE installation_id=:id'), {'id': ident}).first()
    return Preferences.model_validate_json(row[0]) if row else new_installation_preferences()

def visible_items(demo: bool = False):
    stored = with_points(published_items())
    live = [item for item in stored if not item['fictional']]
    return stored + fixture_items() if demo or not live else live

def ai_relevant(item: dict) -> bool:
    return developer_ai_relevant(item.get('title', ''), item.get('summary', ''), item.get('technology', ''))


@app.get('/')
def index():
    return FileResponse('web/index.html')

@app.get('/story/{event_id}')
def shared_story(event_id: str):
    """The app itself, with a title and description that chat apps show as a preview."""
    page = Path('web/index.html').read_text(encoding='utf-8')
    story = event_detail(event_id)
    if story:
        site = os.getenv('PUBLIC_SITE_URL', 'https://techwatch.vediho.com')
        title, summary = escape(story['title']), escape(story['summary'][:300])
        head = (f'<title>{title} — TechWatch</title><meta name="description" content="{summary}">'
                f'<meta property="og:type" content="article"><meta property="og:site_name" content="TechWatch">'
                f'<meta property="og:title" content="{title}"><meta property="og:description" content="{summary}">'
                f'<meta property="og:url" content="{site}/story/{escape(story["id"])}">'
                f'<meta property="og:image" content="{site}/assets/branding/app-icon-512.png"><meta name="twitter:card" content="summary">')
        start, end = page.index('<title>'), page.index('</title>') + len('</title>')
        page = page[:start] + head + page[end:]
    return HTMLResponse(page, status_code=200 if story else 404, headers={'Cache-Control': 'no-cache'})

@app.get('/privacy')
def privacy_policy():
    return FileResponse('web/privacy.html')

@app.get('/sw.js')
def service_worker():
    # Served from the root so notifications can open any page.
    return FileResponse('web/sw.js', media_type='text/javascript', headers={'Cache-Control': 'no-cache'})

@app.get('/health')
def health():
    return {'ok': True, 'mode': 'official-feeds-with-ai-gates', 'fictional_fallback': True}

@app.get('/v1/catalog')
def catalog():
    return {'technologies': TECHNOLOGIES, 'topics': TOPICS, 'roles': ROLES}

@app.get('/v1/preferences')
def get_preferences(x_installation_id: str | None = Header(None)):
    return prefs(installation(x_installation_id))

@app.put('/v1/preferences')
def put_preferences(body: PreferencesUpdate, x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    with Session.begin() as db:
        # One statement: rapid taps send overlapping saves for the same row.
        db.execute(text('INSERT INTO preferences (installation_id,data) VALUES (:id,:data) '
                        'ON CONFLICT(installation_id) DO UPDATE SET data=excluded.data'),
                   {'id': ident, 'data': body.model_dump_json()})
    return body

@app.delete('/v1/me')
def delete_installation_data(x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    with Session.begin() as db:
        db.execute(text('DELETE FROM bookmarks WHERE installation_id=:id'), {'id': ident})
        db.execute(text('DELETE FROM preferences WHERE installation_id=:id'), {'id': ident})
        db.execute(text('DELETE FROM story_engagement WHERE installation_id=:id'), {'id': ident})
        db.execute(text('DELETE FROM morning_briefs WHERE installation_id=:id'), {'id': ident})
        push.forget(db, ident)
    return {'deleted': True}

def add_related_stories(selected: list[dict], published: list[dict], preferences, section: str, target: int = 30) -> list[dict]:
    """Fill sparse sections with clearly labelled, recent developer stories."""
    if len(selected) >= target:
        return selected
    followed = set(preferences.follows)
    preferred_topics = set(preferences.topics)
    if section == 'stack':
        preferred_topics.update(topic for _, tech, _, topic in SOURCES if tech in followed)
        preferred_topics.update(item['topic'] for item in selected)
    elif section == 'ai':
        preferred_topics.update({'AI models & APIs', 'Cloud infrastructure', 'Data & databases',
                                 'CI/CD & Developer tools', 'Architecture & strategy'})
    selected_ids = {item['id'] for item in selected}
    candidates = []
    today = datetime.now(timezone.utc).date()
    for item in published:
        if item['id'] in selected_ids:
            continue
        try:
            age = (today - date.fromisoformat(item['published_at'][:10])).days
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= age < 90 and item.get('topic') in TOPICS:
            candidates.append(item)
    candidates.sort(key=lambda item: (item['topic'] in preferred_topics,
                                     item.get('published_at') or '',
                                     importance(item), item['id']), reverse=True)
    def cves(item):
        return {(item.get('technology'), value.upper()) for value in re.findall(
            r'\bCVE-\d{4}-\d{4,}\b', item.get('title', '') + ' ' + item.get('summary', ''), re.I)}
    seen_cves = set().union(*(cves(item) for item in selected))
    result = list(selected)
    for item in candidates:
        if len(result) >= target:
            break
        identifiers = cves(item)
        if item['id'] in selected_ids or identifiers & seen_cves:
            continue
        result.append({**item, 'related_fallback': True})
        selected_ids.add(item['id'])
        seen_cves.update(identifiers)
    return result


def merged_personal_feed(published: list[dict], preferences) -> list[dict]:
    """Followed technologies first, then labelled topic and role matches."""
    followed = set(preferences.follows)
    topics = set(preferences.topics)
    topics.update(*(ROLE_TOPICS.get(role, set()) for role in preferences.roles))
    def matches_follow(item):
        return item['technology'] in followed or ('AI models' in followed and item['topic'] == 'AI models & APIs')
    direct = [item for item in published if matches_follow(item)]
    related = [item for item in published if not matches_follow(item) and item['topic'] in topics]
    today = datetime.now(timezone.utc).date()
    related_ids = {item['id'] for item in related}
    for item in published:
        if matches_follow(item) or item['id'] in related_ids:
            continue
        if (item.get('intelligence') or {}).get('rule_version') != 'official-status-v2' or importance(item) < 70:
            continue
        try:
            age = (today - date.fromisoformat(item['published_at'][:10])).days
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= age <= 7:
            related.append(item)
    def value(item):
        return (item.get('score') or 0) // 3 + freshness(item, today) + story_quality(item)
    direct = diverse_order(direct, value)
    related = diverse_order(related, value)
    outages = [item for item in related if (item.get('intelligence') or {}).get('rule_version') == 'official-status-v2' and importance(item) >= 70]
    outage_ids = {item['id'] for item in outages}
    ordinary_related = [item for item in related if item['id'] not in outage_ids]
    return (direct[:5] + [{**item, 'related_fallback': True} for item in outages]
            + direct[5:] + [{**item, 'related_fallback': True} for item in ordinary_related])


@app.get('/v1/feed')
def feed(section: str = Query('feed', pattern='^(feed|stack|trending|ai)$'), topic: str = '',
         technology: list[str] = Query(default=[]), cursor: int = 0,
         limit: int = Query(100, ge=1, le=100), demo: bool = False,
         include_related: bool = False,
         personalized_feed: bool = False,
         period: str | None = Query(None, pattern='^(latest|week|month)$'),
         x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    all_items = visible_items(demo)
    items = all_items
    preferences = prefs(ident)
    if section == 'stack':
        follows = set(preferences.follows)
        items = (merged_personal_feed(items, preferences) if personalized_feed and not topic and not technology else
                 [i for i in items if i['technology'] in follows
                  or ('AI models' in follows and i['topic'] == 'AI models & APIs')])
    elif section == 'ai':
        today = datetime.now(timezone.utc).date()
        def recent_ai(item):
            if item.get('fictional'):
                return True
            try:
                return 0 <= (today - date.fromisoformat(item.get('published_at', '')[:10])).days < 90
            except (TypeError, ValueError):
                return False
        items = [i for i in items if ai_relevant(i) and recent_ai(i)]
        items = (period_ai(items, period, today, extended=include_related) if period else
                 diverse_order(items, lambda item: ai_editorial_value(item) + freshness(item, today) + importance(item) // 8))
    elif section == 'trending':
        items = period_trending(items, period, extended=include_related) if period else trending_feed(items, preferences.signals)
    else:
        items = personal_feed(items, preferences, include_all=bool(topic or technology))
    # An explicit browse filter remains exact, even if it has few matches.
    if include_related and section in ('feed', 'stack') and not topic and not technology:
        items = add_related_stories(items, all_items, preferences, section)
    if topic:
        items = [i for i in items if i['topic'] == topic]
    if technology:
        selected = set(technology)
        if section == 'stack':
            selected &= set(preferences.follows)
        items = [i for i in items if i['technology'] in selected
                 or ('AI models' in selected and i['topic'] == 'AI models & APIs')]
    start = max(cursor, 0)
    end = start + limit
    return {'items': [item | {'importance': importance(item), 'editorial_score': editorial_score(item)} for item in items[start:end]],
            'next_cursor': end if end < len(items) else None,
            'snapshot': 'ranked-v2', 'fictional': all(i['fictional'] for i in items)}

@app.get('/v1/brief')
def morning_brief(tz: str = Query('', max_length=64), offset: int | None = Query(None, ge=-840, le=840),
                  x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    published = with_points(published_items())
    brief = build_brief(ident, published, set(prefs(ident).follows), zone(tz, offset))
    brief['items'] = [item | {'importance': importance(item)} for item in brief['items']]
    return brief

class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200, pattern=r'^[A-Za-z0-9_=-]+$')
    auth: str = Field(min_length=10, max_length=100, pattern=r'^[A-Za-z0-9_=-]+$')

class PushSubscription(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: PushKeys
    timezone: str = Field(max_length=64)
    brief_hour: int = Field(7, ge=6, le=11)
    launches: bool = False

class PushEndpoint(BaseModel):
    endpoint: str = Field(max_length=1000)

@app.get('/v1/push/config')
def push_config():
    return {'public_key': os.getenv('VAPID_PUBLIC_KEY') or None}

@app.put('/v1/push/subscription')
def save_push_subscription(body: PushSubscription, x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    if not push.allowed_endpoint(body.endpoint):
        raise HTTPException(422, 'Unsupported push service')
    push.subscribe(ident, body.endpoint, body.keys.p256dh, body.keys.auth, body.timezone, body.brief_hour, body.launches)
    return {'subscribed': True}

@app.post('/v1/push/unsubscribe')
def remove_push_subscription(body: PushEndpoint, x_installation_id: str | None = Header(None)):
    push.unsubscribe(installation(x_installation_id), body.endpoint)
    return {'subscribed': False}

@app.get('/v1/alerts')
def unread_alerts(x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    candidates = breaking_attention([item for item in published_items() if not item['fictional']])
    with Session() as db:
        states = {row['event_id']: dict(row) for row in db.execute(text(
            'SELECT event_id,seen_at,read_at,dismissed_at FROM story_engagement WHERE installation_id=:id'),
            {'id': ident}).mappings()}
    items = [item | {'importance': importance(item), 'seen': bool(states.get(item['id'], {}).get('seen_at'))}
             for item in candidates if not states.get(item['id'], {}).get('read_at')
             and not states.get(item['id'], {}).get('dismissed_at')]
    return {'items': items[:3], 'count': len(items)}

@app.put('/v1/events/{event_id}/engagement')
def update_engagement(event_id: str, body: EngagementUpdate,
                      x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    if not any(item['id'] == event_id for item in published_items()):
        raise HTTPException(404, 'Published event not found')
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    queries = {
        'seen': 'UPDATE story_engagement SET seen_at=COALESCE(seen_at,:stamp),updated_at=:stamp WHERE installation_id=:id AND event_id=:event',
        'read': 'UPDATE story_engagement SET read_at=COALESCE(read_at,:stamp),updated_at=:stamp WHERE installation_id=:id AND event_id=:event',
        'dismissed': 'UPDATE story_engagement SET dismissed_at=COALESCE(dismissed_at,:stamp),updated_at=:stamp WHERE installation_id=:id AND event_id=:event',
    }
    with Session.begin() as db:
        db.execute(text('INSERT INTO story_engagement (installation_id,event_id,updated_at) '
                        'VALUES (:id,:event,:stamp) ON CONFLICT(installation_id,event_id) DO NOTHING'),
                   {'id': ident, 'event': event_id, 'stamp': stamp})
        db.execute(text(queries[body.state]), {'id': ident, 'event': event_id, 'stamp': stamp})
    return {'event_id': event_id, 'state': body.state}

def story_matches_query(item: dict, query: str) -> bool:
    terms = query.casefold().strip().split()
    text = ' '.join(str(item.get(field) or '') for field in ('title', 'summary', 'technology')).casefold()
    return bool(terms) and all(
        bool(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text))
        if len(term) <= 2 and term.isalnum() else term in text
        for term in terms
    )


@app.get('/v1/explore')
def explore_most_covered_technologies():
    """Count the same published-story matches that a technology search returns."""
    items = [item for item in visible_items() if not item.get('fictional')]
    groups = [{'technology': name, 'story_count': sum(story_matches_query(item, name) for item in items)}
              for name in TECHNOLOGIES]
    groups = [group for group in groups if group['story_count']]
    groups.sort(key=lambda item: (-item['story_count'], item['technology'].casefold()))
    return {'technologies': groups[:8]}


@app.get('/v1/search')
def search(q: str = Query('', max_length=100), technology: str = Query('', max_length=100)):
    # Keep old app versions consistent: their technology taps use this parameter.
    query = technology if technology in TECHNOLOGIES else ('' if technology else q)
    query = query.casefold().strip()
    items = visible_items()
    stories = [item for item in items if story_matches_query(item, query)]
    stories.sort(key=lambda item: (bool(query) and query in item['title'].casefold(),
                                   bool(query) and query in item['technology'].casefold(),
                                   item.get('published_at') or ''), reverse=True)
    return {'stories': stories, 'technologies': [t for t in TECHNOLOGIES if query and query in t.casefold()],
            'fictional': all(i['fictional'] for i in items)}

@app.get('/v1/events/{event_id}')
def get_event(event_id: str):
    detail = event_detail(event_id)
    if detail:
        return detail
    raise HTTPException(404, 'Published event not found')

@app.get('/v1/bookmarks')
def bookmarks(x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    with Session() as db:
        ids = {r[0] for r in db.execute(text('SELECT event_id FROM bookmarks WHERE installation_id=:id'), {'id': ident})}
    return {'items': saved_items(ids) + [i for i in fixture_items() if i['id'] in ids]}

@app.put('/v1/bookmarks/{event_id}')
def save(event_id: str, x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    if event_id not in {i['id'] for i in published_items() + fixture_items()}:
        raise HTTPException(404)
    with Session.begin() as db:
        db.execute(text('INSERT INTO bookmarks (installation_id,event_id) VALUES (:id,:event) '
                        'ON CONFLICT(installation_id,event_id) DO NOTHING'), {'id': ident, 'event': event_id})
    return {'saved': True}

@app.delete('/v1/bookmarks/{event_id}')
def unsave(event_id: str, x_installation_id: str | None = Header(None)):
    ident = installation(x_installation_id)
    with Session.begin() as db:
        # The story may have been saved under an earlier version of the briefing.
        db.execute(text('DELETE FROM bookmarks WHERE installation_id=:id AND (event_id=:event OR event_id IN '
                        '(SELECT b.id FROM tech_briefs b WHERE b.release_id=(SELECT release_id FROM tech_briefs WHERE id=:event)))'),
                   {'id': ident, 'event': event_id})
    return {'saved': False}

@app.get('/v1/sources')
def sources():
    return [{key: source[key] for key in ('id', 'technology', 'url', 'adapter', 'enabled')}
            for source in source_health()]

@app.get('/v1/source-health')
def public_source_health():
    items = [{key: source[key] for key in ('id', 'technology', 'url', 'adapter', 'status',
                                           'last_attempt_at', 'last_success_at', 'next_due_at')}
             | {'error': (source['last_error'] or '')[:180] or None}
             for source in source_health() if source['adapter'] not in ('fixture_python', 'status', 'lead')]
    counts = {status: sum(item['status'] == status for item in items)
              for status in ('healthy', 'stale', 'error', 'pending', 'disabled', 'paused')}
    return {'checked_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'counts': counts, 'items': items}

@app.get('/v1/service-health')
def public_service_health():
    return service_snapshot()

def admin_guard(token: str | None):
    configured = os.getenv('ADMIN_TOKEN')
    if not configured or token != configured:
        raise HTTPException(403)

@app.get('/admin/review-queue')
def admin_review_queue(x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    return {'items': review_queue()}

@app.get('/admin/attention')
def admin_attention(x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    return {'items': attention_queue()}

@app.get('/admin/pipeline-health')
def admin_pipeline_health(x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    return pipeline_health()

@app.get('/admin/review/{brief_id}')
def admin_review_detail(brief_id: str, x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    result = draft_detail(brief_id)
    if not result:
        raise HTTPException(404, 'Brief not found')
    return result

@app.post('/admin/review/{brief_id}/{action}')
def admin_review(brief_id: str, action: str, x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    try:
        return review_decision(brief_id, action)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error

@app.post('/admin/sources/{source_id}/recheck')
def admin_recheck(source_id: str, x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    try:
        return {'job_id': manual_recheck(source_id)}
    except ValueError as error:
        raise HTTPException(404, str(error)) from error

@app.get('/admin/sources')
def admin_sources(x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    return {'items': source_health()}

@app.get('/admin/ai-usage')
def admin_ai_usage(x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    return usage_snapshot()

@app.patch('/admin/sources/{source_id}')
def admin_configure_source(source_id: str, body: SourceConfig, x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    try:
        return configure_source(source_id, enabled=body.enabled, interval_seconds=body.interval_seconds)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error

@app.patch('/admin/review/{brief_id}')
def admin_edit_brief(brief_id: str, body: BriefEdit, x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    try:
        return edit_brief(brief_id, body.model_dump(exclude_none=True))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error

@app.post('/admin/ingest-preview')
def ingest_preview(body: CandidateBatch, x_admin_token: str | None = Header(None)):
    admin_guard(x_admin_token)
    accepted, held = ingest(body.candidates)
    return {'accepted': accepted, 'held': held, 'published': 0}
