"""One finite morning edition: AI first, then the other news worth knowing.

Selection is deterministic and makes no AI calls. The first time a reader's
edition is needed it is stored, so the notification and the page always agree
and the list does not reshuffle while it is being read.
"""
from datetime import date, datetime, time, timedelta, timezone
import json
import re
from zoneinfo import ZoneInfo

from sqlalchemy import text

from backend.ai_editorial import ai_editorial_value, developer_ai_relevant
from backend.content_quality import (ai_launch, bare_version, incomplete_card, low_value, promotional,
                                     security_story)
from backend.db import Session
from backend.feed_selection import (attention, editorial_score, importance, metadata_only_release,
                                    package_advisory, story_quality)

READY_HOUR = 6
MAX_STORIES = 10
MIN_STORIES = 7
AI_STORIES = 5
MAX_AGE_DAYS = 3


def zone(name: str | None = None, offset_minutes: int | None = None):
    """A client's timezone; unknown names fall back to its offset, then to UTC."""
    if name:
        try:
            return ZoneInfo(name)
        except (KeyError, ValueError, OSError):
            pass
    if offset_minutes is not None and -14 * 60 <= offset_minutes <= 14 * 60:
        return timezone(timedelta(minutes=offset_minutes))
    return timezone.utc


def edition(now: datetime, tz) -> tuple[date, datetime]:
    """The edition a reader should see now, and the moment its news window closed."""
    local = now.astimezone(tz)
    day = local.date() if local.hour >= READY_HOUR else local.date() - timedelta(days=1)
    return day, datetime.combine(day, time(READY_HOUR), tz)


def _stamp(value) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _age(item: dict, day: date) -> int | None:
    try:
        return (day - date.fromisoformat(str(item.get('published_at'))[:10])).days
    except ValueError:
        return None


def _eligible(item: dict, day: date) -> bool:
    title = item.get('title', '')
    age = _age(item, day)
    # A publisher ahead of the reader's timezone can be dated tomorrow.
    if item.get('fictional') or age is None or not -1 <= age <= MAX_AGE_DAYS:
        return False
    return not (promotional(title) or low_value(title) or bare_version(title) or incomplete_card(item)
                or metadata_only_release(item))


def _is_ai(item: dict) -> bool:
    return (not package_advisory(item) and
            developer_ai_relevant(item.get('title', ''), item.get('summary', ''), item.get('technology', '')))


def _identifiers(item: dict) -> set[str]:
    found = {value.upper() for value in re.findall(r'\bCVE-\d{4}-\d{4,}\b',
                                                   f"{item.get('title', '')} {item.get('summary', '')}", re.I)}
    return found | {re.sub(r'[^a-z0-9]+', ' ', item.get('title', '').casefold()).strip()}


def select(items: list[dict], day: date, closes: datetime, follows: set[str] = frozenset(),
           previous: set[str] = frozenset()) -> list[dict]:
    """Rank one edition. `previous` holds release ids from the reader's last editions."""
    fresh, earlier = [], []
    for item in items:
        seen = _stamp(item.get('first_seen_at'))
        if seen is None or seen > closes or not _eligible(item, day) or item['release_id'] in previous:
            continue
        if seen > closes - timedelta(hours=24):
            fresh.append(item)
        elif seen > closes - timedelta(hours=72):
            earlier.append(item)

    def value(item):
        return (editorial_score(item, day) + story_quality(item) + (6 if item['technology'] in follows else 0)
                + (ai_editorial_value(item) // 2 if _is_ai(item) else 0), item.get('published_at') or '', item['id'])

    chosen, used = [], set()
    technologies: dict[str, int] = {}
    security = 0

    def add(pool, wanted, limit, extra):
        nonlocal security
        for item in sorted(pool, key=value, reverse=True):
            if len(chosen) >= limit or wanted <= 0:
                return
            identifiers = _identifiers(item)
            if identifiers & used or item in chosen:
                continue
            is_security = security_story(item)
            if not ai_launch(item) and importance(item) != 110 and (
                    technologies.get(item['technology'], 0) >= 2 or (is_security and security >= 3)):
                continue
            chosen.append({**item, **extra})
            used.update(identifiers)
            technologies[item['technology']] = technologies.get(item['technology'], 0) + 1
            security += is_security
            wanted -= 1

    def notable(item):
        # An ordinary patch note is not worth someone's morning.
        if package_advisory(item):
            return importance(item) == 110
        return importance(item) >= 65 or attention(item) > 0 or item['technology'] in follows

    def ai(pool):
        return [item for item in pool if _is_ai(item)]

    def other(pool):
        return [item for item in pool if not _is_ai(item) and notable(item)]

    add(ai(fresh), AI_STORIES, MAX_STORIES, {'part': 'ai'})
    add(other(fresh), MAX_STORIES, MAX_STORIES, {'part': 'more'})
    # A quiet day is topped up with recent stories the reader was not shown.
    ai_count = sum(item['part'] == 'ai' for item in chosen)
    add(ai(earlier), AI_STORIES - ai_count, MIN_STORIES, {'part': 'ai', 'earlier': True})
    add(other(earlier), MIN_STORIES, MIN_STORIES, {'part': 'more', 'earlier': True})
    add(ai(fresh), MIN_STORIES, MIN_STORIES, {'part': 'ai'})
    ordinary = [item for item in fresh if not _is_ai(item) and not package_advisory(item)]
    add(ordinary, MIN_STORIES, MIN_STORIES, {'part': 'more'})
    # sorted() is stable, so each part keeps its ranking.
    return sorted(chosen, key=lambda item: item['part'] != 'ai')


def _stored(db, ident: str, day: date) -> list[dict] | None:
    row = db.execute(text('SELECT stories FROM morning_briefs WHERE installation_id=:id AND day=:day'),
                     {'id': ident, 'day': day.isoformat()}).first()
    return json.loads(row[0]) if row else None


def build(ident: str, items: list[dict], follows: set[str], tz, now: datetime | None = None) -> dict:
    """The reader's current edition. `items` are the published stories."""
    now = now or datetime.now(timezone.utc)
    day, closes = edition(now, tz)
    with Session() as db:
        stored = _stored(db, ident, day)
        shown = {} if stored is not None else {back: _stored(db, ident, day - timedelta(days=back)) for back in (3, 2, 1)}
    if stored is None:
        previous: set[str] = set()
        for back, stories in shown.items():
            if stories is None:
                # Not opened that day: assume the edition it would have been.
                previous |= {item['release_id'] for item in select(
                    items, day - timedelta(days=back), closes - timedelta(days=back), follows, previous)}
            else:
                previous |= {story['release'] for story in stories}
        stored = [{'release': item['release_id'], 'part': item['part'], 'earlier': bool(item.get('earlier'))}
                  for item in select(items, day, closes, follows, previous)]
        if stored:
            with Session.begin() as db:
                db.execute(text('INSERT INTO morning_briefs (installation_id,day,stories,created_at) '
                                'VALUES (:id,:day,:stories,:stamp) ON CONFLICT(installation_id,day) DO NOTHING'),
                           {'id': ident, 'day': day.isoformat(), 'stories': json.dumps(stored),
                            'stamp': now.isoformat(timespec='seconds')})
            with Session() as db:
                stored = _stored(db, ident, day) or stored
    # Look stories up by release, so an edited briefing shows its current text.
    current = {item['release_id']: item for item in items}
    stories = [{**current[story['release']], 'part': story['part'], 'earlier': story['earlier']}
               for story in stored if story['release'] in current]
    return {'date': day.isoformat(), 'items': stories, 'count': len(stories),
            'next_at': datetime.combine(day + timedelta(days=1), time(READY_HOUR), tz).isoformat()}


def prune(now: datetime | None = None) -> None:
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=5)).date().isoformat()
    with Session.begin() as db:
        db.execute(text('DELETE FROM morning_briefs WHERE day<:cutoff'), {'cutoff': cutoff})
