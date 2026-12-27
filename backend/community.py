"""Developer discussion as a pointer to stories, never as evidence for them.

Hacker News titles and scores decide what to look at. Every published claim
still comes from the original publisher's page.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.db import Session
from backend.fetcher import fetch_html

API = 'https://hacker-news.firebaseio.com/v0'
MIN_POINTS = 80
MAX_STORIES = 90


def now() -> datetime:
    return datetime.now(timezone.utc)


def story_url(value: str | None) -> str | None:
    from backend.discovery_intake import normalized_url
    try:
        return normalized_url(value) if value and value.startswith('https://') else None
    except (AttributeError, ValueError):
        return None


def fetch_stories(fetch=fetch_html) -> list[dict]:
    ids = json.loads(fetch(f'{API}/topstories.json').body)[:MAX_STORIES]
    best = json.loads(fetch(f'{API}/beststories.json').body)[:MAX_STORIES]
    wanted = [ident for ident in dict.fromkeys(ids + best) if isinstance(ident, int)]

    def one(ident):
        try:
            return json.loads(fetch(f'{API}/item/{ident}.json').body)
        except Exception:
            return None  # One missing story must not lose the rest.
    with ThreadPoolExecutor(6) as pool:
        items = list(pool.map(one, wanted))
    cutoff = (now() - timedelta(days=4)).timestamp()
    return [item for item in items if isinstance(item, dict) and item.get('type') == 'story'
            and isinstance(item.get('score'), int) and item['score'] >= MIN_POINTS
            and isinstance(item.get('time'), int) and item['time'] >= cutoff and isinstance(item.get('title'), str)]


def record(stories: list[dict]) -> int:
    stamp = now().isoformat(timespec='seconds')
    saved = 0
    with Session.begin() as db:
        for item in stories:
            url = story_url(item.get('url'))
            if not url:
                continue
            db.execute(text('INSERT INTO community_signals (id,title,url,points,comments,posted_at,first_seen_at,updated_at) '
                            'VALUES (:id,:title,:url,:points,:comments,:posted,:stamp,:stamp) '
                            'ON CONFLICT(id) DO UPDATE SET points=excluded.points,comments=excluded.comments,'
                            'title=excluded.title,updated_at=excluded.updated_at'),
                       {'id': f"hn-{item['id']}", 'title': item['title'][:300], 'url': url[:2000], 'points': item['score'],
                        'comments': item.get('descendants') or 0, 'stamp': stamp,
                        'posted': datetime.fromtimestamp(item['time'], timezone.utc).isoformat(timespec='seconds')})
            saved += 1
        db.execute(text('DELETE FROM community_signals WHERE posted_at<:cutoff'),
                   {'cutoff': (now() - timedelta(days=45)).isoformat(timespec='seconds')})
    return saved


def optional(default):
    """Discussion data is a bonus: a failed lookup must not stop the feed or a search run."""
    def wrap(function):
        def safe(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except SQLAlchemyError as error:
                print(f'Community signals unavailable: {type(error).__name__}', flush=True)
                return default()
        return safe
    return wrap


@optional(dict)
def points_by_url(days: int = 45) -> dict[str, int]:
    since = (now() - timedelta(days=days)).isoformat(timespec='seconds')
    with Session() as db:
        found = db.execute(text('SELECT url,max(points) FROM community_signals WHERE posted_at>=:since GROUP BY url'),
                           {'since': since}).all()
    return {url: points for url, points in found}


def with_points(items: list[dict]) -> list[dict]:
    points = points_by_url()
    return [item | {'community_points': points[url]} if (url := (item['source_url'] or '').rstrip('/')) in points else item
            for item in items]


@optional(list)
def open_leads(limit: int = 25) -> list[str]:
    """Popular recent titles with no official story yet, as search hints only."""
    since = (now() - timedelta(days=2)).isoformat(timespec='seconds')
    with Session() as db:
        return [row[0] for row in db.execute(text(
            "SELECT title FROM community_signals WHERE posted_at>=:since AND intake_status='unregistered' "
            'ORDER BY points DESC LIMIT :limit'), {'since': since, 'limit': limit})]


def ingest_leads(limit: int = 12) -> dict[str, int]:
    """Send popular links on registered official sites through the normal checks."""
    from backend.discovery_intake import ingest_official, source_for
    since = (now() - timedelta(days=4)).isoformat(timespec='seconds')
    with Session() as db:
        leads = [dict(row) for row in db.execute(text(
            "SELECT id,url,points FROM community_signals WHERE intake_status='pending' AND posted_at>=:since "
            'ORDER BY points DESC'), {'since': since}).mappings()]
    counts: dict[str, int] = {}
    fetched = 0
    for lead in leads:
        if not source_for(lead['url']):
            status, reason = 'unregistered', None
        elif fetched >= limit:
            break
        else:
            fetched += 1
            status, reason, _ = ingest_official(lead['url'], popular=True)
        with Session.begin() as db:
            db.execute(text('UPDATE community_signals SET intake_status=:status,intake_reason=:reason WHERE id=:id'),
                       {'status': status, 'reason': reason, 'id': lead['id']})
        counts[status] = counts.get(status, 0) + 1
    return counts


def refresh() -> dict:
    if os.getenv('OFFLINE_MODE') == '1':
        return {}
    return {'stories': record(fetch_stories()), 'leads': ingest_leads()}
