"""Recorded-source pipeline and durable PostgreSQL job processing for the first Python slice."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import os
import re

import httpx
from sqlalchemy import bindparam, text
from backend.db import Session, engine
from backend.briefing_copy import (MAX_TITLE_WORDS, MIN_SUMMARY_WORDS, enforce_summary_word_minimum, plain_text,
                                   summary_word_count, validate_briefing_copy)
from backend.intelligence import analyze, verify, configured as intelligence_configured, eligible as intelligence_eligible, AnalysisError
from backend.ai_budget import PROMPT_VERSION, VERIFY_VERSION, BudgetUnavailable, key_rejected, reserve as reserve_ai, settle as settle_ai
from backend.publication_policy import routine_auto_publishable, needs_second_check, verified_auto_publishable
from backend.publication_policy import RISK_WORDS
from backend.fetcher import ResponseTooLarge, fetch_html
from backend.python_source import discover_releases, parse_release
from backend.rss_source import (SOURCES, HOURLY_SOURCES, ENTRY_HOSTS, DISABLED_BY_DEFAULT, SOURCE_ADAPTERS,
                                ARTICLE_FEEDS, FRESH_ARTICLES_ONLY, RELEASE_FEEDS, VERSION_FILTERS, Entry, parse_feed, score as source_score)
from backend.special_sources import (parse_anthropic_news, parse_deepseek_updates, parse_xai_release_notes, article_excerpt,
                                     parse_github_advisories, parse_kernel_releases, kernel_changelog_excerpt,
                                     parse_kafka_blog, parse_mysql_tags, parse_nginx_security_news,
                                     parse_apache_security)
from backend.service_health import service_snapshot
from backend.auto_pipeline import intake_lane, same_story_text, stable_lead
from backend.ai_editorial import developer_ai_relevant, noteworthy_ai_update
from backend.content_quality import low_value, promotional
from backend.incident_ranking import assess_incident

FIXTURE_DIR = Path(__file__).parents[1] / 'fixtures' / 'python_source'


OVERSIZED = 'source response too large'
# However often a publisher edits a page, one story cannot drain the AI budget.
MAX_AI_REVISIONS_PER_DAY = 3


def ai_error_category(error: Exception) -> str:
    """Keep actionable status without persisting provider responses or credentials."""
    if isinstance(error, httpx.HTTPStatusError):
        return f'HTTPStatusError:{error.response.status_code}'
    return str(error) if isinstance(error, AnalysisError) else type(error).__name__


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def later(seconds: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat(timespec='seconds')


def uid() -> str:
    return uuid4().hex


def automated_pipeline() -> bool:
    return os.getenv('AUTOMATED_PIPELINE') == '1'


def pipeline_event(db, revision_id: str | None, level: str, reason: str):
    db.execute(text('INSERT INTO pipeline_events (id,revision_id,level,reason,created_at) '
                    'VALUES (:id,:revision,:level,:reason,:stamp)'),
               {'id': uid(), 'revision': revision_id, 'level': level,
                'reason': reason[:300], 'stamp': now()})
    if level == 'warning':
        print(f'Pipeline attention: {reason[:200]} (revision {revision_id})', flush=True)


def source_only_headline(source_title: str, technology: str) -> str:
    """Make a short, source-derived card headline without adding a claim."""
    title = re.sub(r'\s+', ' ', source_title).strip()
    if len(title) <= 55:
        return title
    cve = re.search(r'\bCVE-\d{4}-\d{4,}\b', title, re.I)
    if cve:
        flaw = re.search(r'\b(buffer overflow|redaction bypass|server-side request forgery|input sanitization|query injection|command injection)\b', title, re.I)
        product = title.rsplit(' in ', 1)[-1].strip(' .') if ' in ' in title else technology
        if flaw:
            issue = 'SSRF' if flaw.group().lower() == 'server-side request forgery' else flaw.group().lower()
            shorter_product = re.sub(r'^(?:Amazon|AWS)\s+', '', product)
            for name in (product, shorter_product, technology):
                candidate = f'{name} {issue} ({cve.group().upper()})'
                if len(candidate) <= 55:
                    return candidate
        candidate = f'{technology} security advisory ({cve.group().upper()})'
        if len(candidate) <= 55:
            return candidate
        return cve.group().upper()
    # Keep only complete words from the official heading. The source summary
    # below supplies the context omitted by the short display label.
    prefix = title[:54].rsplit(' ', 1)[0].rstrip(' ,:;-')
    return (prefix or title[:54]).rstrip() + '…'


def source_only_fallback(revision_id: str, reason: str) -> str:
    """Publish a concise source-derived headline and complete source sentences."""
    with Session.begin() as db:
        row = db.execute(text("SELECT b.id,b.status,b.source_label,b.intelligence_json,r.source_id,r.technology,r.version,r.release_type,r.published_at,r.latest_hash,"
                              "v.content_hash,v.raw_text,f.description FROM tech_briefs b "
                              "JOIN technology_releases r ON r.id=b.release_id "
                              "JOIN release_revisions v ON v.id=b.revision_id "
                              "JOIN release_facts f ON f.revision_id=b.revision_id "
                              "WHERE b.revision_id=:revision AND NOT EXISTS "
                              "(SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) LIMIT 1"),
                         {'revision': revision_id}).mappings().first()
        if not row or row['status'] not in ('needs_edit', 'review_required'):
            return 'unchanged'
        if row['latest_hash'] != row['content_hash']:
            db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp WHERE id=:id"),
                       {'stamp': now(), 'id': row['id']})
            pipeline_event(db, revision_id, 'info', 'outdated revision superseded')
            return 'superseded'
        if row['source_id'] == 'linux-releases':
            # A changelog is a set of individual technical commits, not a
            # readable release summary. Preserve the existing published copy
            # until a source-backed editorial draft is ready.
            db.execute(text("UPDATE tech_briefs SET status='not_published',updated_at=:stamp WHERE id=:id"),
                       {'stamp': now(), 'id': row['id']})
            pipeline_event(db, revision_id, 'warning', 'not published: insufficient source-backed summary; kernel changelog needs a readable draft; ' + reason)
            return 'not_published'
        source_title = (f"Python {row['version']} {'security release' if row['release_type'] == 'security' else 'release'}"
                        if row['source_id'] == 'python-downloads' else row['raw_text'].split('\n', 1)[0].strip())
        title = source_title if row['release_type'] == 'incident' else source_only_headline(source_title, row['technology'])
        if enforce_summary_word_minimum() and (title.endswith(('…', '...')) or summary_word_count(title) > MAX_TITLE_WORDS):
            db.execute(text("UPDATE tech_briefs SET status='not_published',updated_at=:stamp WHERE id=:id"),
                       {'stamp': now(), 'id': row['id']})
            pipeline_event(db, revision_id, 'warning', 'not published: insufficient source-backed summary; headline needs a complete concise rewrite; ' + reason)
            return 'not_published'
        source_text = row['description']
        if row['source_id'] == 'aws-security':
            source_text = re.sub(r'^Bulletin ID:.*?Publication Date:\s*\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}\s*(?:AM|PM)\s*[A-Z]{2,4}\s*', '', source_text, flags=re.I)
            sentences = re.split(r'(?<=[.!?])\s+', source_text)
            first_issue = next((index for index, sentence in enumerate(sentences) if re.search(r'\bCVE-\d{4}-\d{4,}\b', sentence, re.I)), None)
            if first_issue is not None:
                source_text = ' '.join(sentences[first_issue:])
        summary = source_summary(source_text, max_chars=510)
        # Avoid invented, truncated or misleading claims, and avoid publishing stale items.
        try:
            age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(row['published_at'][:10]).date()).days
        except (TypeError, ValueError):
            age = -1
        if 0 <= age <= 7 and (not 130 <= len(summary) <= 510 or
                               (enforce_summary_word_minimum() and summary_word_count(summary) < MIN_SUMMARY_WORDS)):
            db.execute(text("UPDATE tech_briefs SET status='not_published',updated_at=:stamp WHERE id=:id"),
                       {'stamp': now(), 'id': row['id']})
            pipeline_event(db, revision_id, 'warning', 'not published: insufficient source-backed summary; ' + reason)
            return 'not_published'
        valid = (0 <= age <= 7 and 1 <= len(title) <= (110 if row['release_type'] == 'incident' else 55) and 130 <= len(summary) <= 510
                 and (not enforce_summary_word_minimum() or summary_word_count(summary) >= MIN_SUMMARY_WORDS)
                 and summary in row['description'] and '\n' not in title and '\n' not in summary)
        if valid:
            prior = json.loads(row['intelligence_json']) if row['intelligence_json'] else {}
            analysis = ({**prior, 'source_only': True, 'reason': reason} if prior.get('rule_version') in ('official-status-v1', 'official-status-v2')
                        else {'rule_version': 'source-only-v1', 'reason': reason})
            db.execute(text("UPDATE tech_briefs SET title=:title,summary=:summary,why_it_matters=:why,"
                            "next_action=:action,source_label=:label,intelligence_json=:analysis,status='published',updated_at=:stamp WHERE id=:id"),
                       {'title': title, 'summary': summary,
                        'why': 'Source update; impact has not been independently assessed.',
                        'action': 'Read the original source for details.',
                        'label': 'Source only · ' + row['source_label'],
                        'analysis': json.dumps(analysis),
                        'stamp': now(), 'id': row['id']})
            db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                            "WHERE release_id=(SELECT release_id FROM tech_briefs WHERE id=:id) AND id<>:id AND status='published'"),
                       {'stamp': now(), 'id': row['id']})
            pipeline_event(db, revision_id, 'warning', 'source-only fallback: ' + reason)
            return 'published'
        db.execute(text("UPDATE tech_briefs SET status='not_published',updated_at=:stamp WHERE id=:id"),
                   {'stamp': now(), 'id': row['id']})
        pipeline_event(db, revision_id, 'warning', 'not published: insufficient source-backed summary; ' + reason)
        return 'not_published'


def expire_pipeline_drafts(limit: int = 100) -> int:
    """Bound unattended draft wait; cancel queued AI work after fallback."""
    if not automated_pipeline():
        return 0
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat(timespec='seconds')
    with Session() as db:
        revisions = [r[0] for r in db.execute(text("SELECT b.revision_id FROM tech_briefs b "
                     "WHERE b.status IN ('needs_edit','review_required') AND b.created_at<=:cutoff "
                     "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) "
                     "AND NOT EXISTS (SELECT 1 FROM processing_jobs j WHERE j.status IN ('pending','processing') "
                     "AND j.updated_at>:cutoff AND j.kind IN ('analyze-brief','verify-brief') "
                     "AND j.idempotency_key LIKE '%' || b.revision_id || '%') "
                     "ORDER BY created_at LIMIT :limit"), {'cutoff': cutoff, 'limit': limit})]
    for revision in revisions:
        source_only_fallback(revision, 'processing exceeded 30-minute wait')
        with Session.begin() as db:
            db.execute(text("UPDATE processing_jobs SET status='cancelled',lease_until=NULL,updated_at=:stamp,"
                            "last_error='draft resolved by timeout' WHERE status='pending' "
                            "AND kind IN ('analyze-brief','verify-brief') AND idempotency_key LIKE :key"),
                       {'stamp': now(), 'key': '%' + revision + '%'})
    with Session.begin() as db:
        older = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec='seconds')
        db.execute(text('DELETE FROM pipeline_events WHERE created_at<:older'), {'older': older})
    return len(revisions)


def pipeline_health() -> dict:
    """Operational counters; warning events are operator alerts, not reader claims."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec='seconds')
    with Session() as db:
        jobs = rows(db.execute(text("SELECT kind,status,count(*) AS count,min(created_at) AS oldest "
                                   "FROM processing_jobs WHERE status IN ('pending','processing','failed') "
                                   "GROUP BY kind,status ORDER BY kind,status")))
        drafts = rows(db.execute(text("SELECT status,count(*) AS count,min(created_at) AS oldest "
                                     "FROM tech_briefs WHERE status IN ('needs_edit','review_required') GROUP BY status")))
        events = rows(db.execute(text('SELECT level,reason,count(*) AS count FROM pipeline_events '
                                     'WHERE created_at>=:cutoff GROUP BY level,reason ORDER BY count(*) DESC'),
                                 {'cutoff': cutoff}))
        warnings = rows(db.execute(text("SELECT e.created_at,e.reason,r.technology,r.canonical_url "
                                       "FROM pipeline_events e LEFT JOIN release_revisions v ON v.id=e.revision_id "
                                       "LEFT JOIN technology_releases r ON r.id=v.release_id "
                                       "WHERE e.level='warning' AND e.created_at>=:cutoff "
                                       "ORDER BY e.created_at DESC LIMIT 50"), {'cutoff': cutoff}))
    return {'checked_at': now(), 'automated_pipeline': automated_pipeline(), 'jobs': jobs,
            'drafts': drafts, 'events_last_24h': events, 'alerts_last_24h': warnings}


def rows(result):
    return [dict(row) for row in result.mappings()]


def seed_source(source_id='python-downloads', adapter='python_downloads', enabled=False):
    stamp = now()
    with Session.begin() as db:
        db.execute(text('INSERT INTO technology_sources (id,technology,url,adapter,enabled,interval_seconds,next_due_at,created_at,updated_at) '
                        'VALUES (:id,:technology,:url,:adapter,:enabled,:interval,:due,:stamp,:stamp) ON CONFLICT(id) DO NOTHING'),
                   {'id': source_id, 'technology': 'Python', 'url': 'https://www.python.org/downloads/',
                    'adapter': adapter, 'enabled': int(enabled), 'interval': 3600, 'due': stamp,
                    'stamp': stamp})


def seed_rss_sources():
    stamp = now()
    with Session.begin() as db:
        for source_id, technology, url, _topic in SOURCES:
            interval = 600 if source_id in {'aws-security', 'node-security', 'github-advisories', 'nginx-security', 'apache-httpd-security', 'containerd-advisories', 'docker-engine-advisories'} else 3600 if source_id in HOURLY_SOURCES else 1800
            db.execute(text('INSERT INTO technology_sources (id,technology,url,adapter,enabled,interval_seconds,next_due_at,created_at,updated_at) '
                            'VALUES (:id,:technology,:url,:adapter,:enabled,:interval,:due,:stamp,:stamp) ON CONFLICT(id) DO NOTHING'),
                       {'id': source_id, 'technology': technology, 'url': url,
                        'adapter': SOURCE_ADAPTERS.get(source_id, 'rss'),
                        'enabled': int(source_id not in DISABLED_BY_DEFAULT), 'interval': interval,
                        'due': stamp, 'stamp': stamp})


def seed_lead_sources():
    """Publishers reached only through a specific link, so nothing polls them."""
    stamp = now()
    with Session.begin() as db:
        db.execute(text('INSERT INTO technology_sources (id,technology,url,adapter,enabled,interval_seconds,next_due_at,created_at,updated_at) '
                        "VALUES ('research-papers','Research','https://arxiv.org/','lead',0,86400,NULL,:stamp,:stamp) ON CONFLICT(id) DO NOTHING"),
                   {'stamp': stamp})


def sync_service_incidents(snapshot: dict | None = None, *, cleanup: bool = True) -> int:
    """Create reviewable revisions from official active incidents; never auto-publish."""
    snapshot = snapshot if snapshot is not None else service_snapshot()
    if snapshot.get('offline'):
        return 0
    available = {provider['name'] for provider in snapshot.get('providers', []) if provider.get('available')}
    active_keys = set()
    created = 0
    incident_fallbacks = []
    stamp = now()
    with Session.begin() as db:
        for incident in snapshot.get('incidents', []):
            if incident['provider'] not in available:
                continue
            provider = incident['provider']
            assessed_score, assessed_severity, assessed_reason = assess_incident(incident)
            source_id = 'status:' + re.sub(r'[^a-z0-9]+', '-', provider.casefold()).strip('-')
            db.execute(text('INSERT INTO technology_sources (id,technology,url,adapter,enabled,interval_seconds,next_due_at,created_at,updated_at) '
                            'VALUES (:id,:tech,:url,:adapter,0,300,NULL,:stamp,:stamp) ON CONFLICT(id) DO NOTHING'),
                       {'id': source_id, 'tech': provider, 'url': incident['url'], 'adapter': 'status', 'stamp': stamp})
            version = 'incident-' + sha256(incident['id'].encode()).hexdigest()[:24]
            active_keys.add((source_id, version))
            body = f"{incident['title']}\n{incident.get('summary') or ''}\n{incident.get('status') or ''}\n{incident.get('impact') or ''}"
            digest = sha256(body.encode()).hexdigest()
            release = db.execute(text('SELECT * FROM technology_releases WHERE technology=:tech AND version=:version'),
                                 {'tech': provider, 'version': version}).mappings().first()
            if release and release['latest_hash'] == digest:
                # Scope and duration can become sufficient while the source text is unchanged.
                if automated_pipeline() and assessed_score:
                    previous = db.execute(text("SELECT v.id AS revision_id,b.id AS brief_id FROM release_revisions v "
                        "JOIN tech_briefs b ON b.revision_id=v.id WHERE v.release_id=:release AND v.content_hash=:digest "
                        "AND b.status='discarded' AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) "
                        "AND NOT EXISTS (SELECT 1 FROM pipeline_events e WHERE e.revision_id=v.id AND e.reason LIKE 'discarded: insufficient safe source text; significant provider incident%')"),
                        {'release': release['id'], 'digest': digest}).mappings().first()
                    if previous:
                        analysis = {'rule_version': 'official-status-v2', 'severity': assessed_severity,
                                    'confidence': 'high', 'provider_impact': incident.get('impact'),
                                    'ranking_reason': assessed_reason, 'source_url': incident['url']}
                        db.execute(text("UPDATE tech_briefs SET status='review_required',score=:score,intelligence_json=:analysis,updated_at=:stamp WHERE id=:id"),
                                   {'stamp': stamp, 'id': previous['brief_id'], 'score': assessed_score, 'analysis': json.dumps(analysis)})
                        incident_fallbacks.append(previous['revision_id'])
                continue
            if release:
                release_id = release['id']
                db.execute(text('UPDATE technology_releases SET latest_hash=:digest,updated_at=:stamp,published_at=:published WHERE id=:id'),
                           {'digest': digest, 'stamp': stamp, 'published': incident.get('updated_at') or stamp, 'id': release_id})
            else:
                release_id = uid()
                db.execute(text('INSERT INTO technology_releases (id,technology,version,source_id,canonical_url,release_type,published_at,latest_hash,created_at,updated_at) '
                                'VALUES (:id,:tech,:version,:source,:url,:type,:published,:digest,:stamp,:stamp)'),
                           {'id': release_id, 'tech': provider, 'version': version, 'source': source_id,
                            'url': incident['url'], 'type': 'incident',
                            'published': incident.get('updated_at') or stamp, 'digest': digest, 'stamp': stamp})
            # A status page can return to an earlier state (A → B → A).
            previous_revision = db.execute(text('SELECT id FROM release_revisions WHERE release_id=:release AND content_hash=:digest'),
                                           {'release': release_id, 'digest': digest}).scalar_one_or_none()
            if previous_revision:
                prior = db.execute(text('SELECT id FROM tech_briefs WHERE revision_id=:revision'),
                                   {'revision': previous_revision}).scalar_one_or_none()
                if prior:
                    db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp WHERE release_id=:release AND id<>:id AND status IN ('published','review_required','needs_edit')"),
                               {'stamp': stamp, 'release': release_id, 'id': prior})
                    changed = db.execute(text("UPDATE tech_briefs SET status='review_required',updated_at=:stamp WHERE id=:id AND NOT EXISTS (SELECT 1 FROM review_audit WHERE brief_id=:id)"),
                                         {'stamp': stamp, 'id': prior}).rowcount
                    if changed and automated_pipeline():
                        if assessed_score:
                            db.execute(text("UPDATE tech_briefs SET score=:score,intelligence_json=:analysis WHERE id=:id"),
                                       {'score': assessed_score, 'id': prior, 'analysis': json.dumps({'rule_version': 'official-status-v2', 'severity': assessed_severity, 'confidence': 'high', 'provider_impact': incident.get('impact'), 'ranking_reason': assessed_reason, 'source_url': incident['url']})})
                            incident_fallbacks.append(previous_revision)
                        else:
                            db.execute(text("UPDATE tech_briefs SET status='discarded',updated_at=:stamp WHERE id=:id"), {'stamp': stamp, 'id': prior})
                    created += 1
                    continue
            revision_id = previous_revision or uid()
            if not previous_revision:
                db.execute(text('INSERT INTO release_revisions (id,release_id,content_hash,raw_text,created_at) '
                                'VALUES (:id,:release,:digest,:raw,:stamp)'),
                           {'id': revision_id, 'release': release_id, 'digest': digest, 'raw': body, 'stamp': stamp})
            db.execute(text('INSERT INTO release_facts (id,revision_id,kind,description,evidence_excerpt,evidence_url,confidence) '
                            'VALUES (:id,:revision,:kind,:description,:evidence,:url,:confidence)'),
                       {'id': uid(), 'revision': revision_id, 'kind': 'incident', 'description': (incident.get('summary') or '').strip() if automated_pipeline() else body,
                        'evidence': body[:1000], 'url': incident['url'], 'confidence': 'official_status'})
            impact = str(incident.get('impact') or 'unknown').casefold()
            severity = 'critical' if impact == 'critical' else 'high' if impact == 'major' else 'unknown'
            if automated_pipeline():
                severity = assessed_severity
            analysis = {'rule_version': 'official-status-v2' if automated_pipeline() else 'official-status-v1', 'severity': severity, 'confidence': 'high' if severity != 'unknown' else 'low',
                        'provider_impact': impact, 'ranking_reason': assessed_reason, 'affected_regions': [], 'source_url': incident['url']}
            summary = (incident.get('summary') or '').strip()[:510]
            copy = {'title': incident['title'][:55], 'summary': summary,
                    'why_it_matters': f"{provider} reports an active service issue; check its stated scope.",
                    'next_action': 'Check the official status page for affected services and regions.'}
            status = 'needs_edit' if validate_briefing_copy(copy) else 'review_required'
            db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                            "WHERE release_id=:release AND status IN ('review_required','needs_edit')"),
                       {'stamp': stamp, 'release': release_id})
            db.execute(text('INSERT INTO tech_briefs (id,release_id,revision_id,title,summary,why_it_matters,next_action,score,status,fictional,source_label,source_url,intelligence_json,created_at,updated_at) '
                            'VALUES (:id,:release,:revision,:title,:summary,:why,:action,:score,:status,0,:label,:url,:analysis,:stamp,:stamp)'),
                       {'id': uid(), 'release': release_id, 'revision': revision_id, **copy,
                        'why': copy['why_it_matters'], 'action': copy['next_action'],
                        'score': assessed_score if automated_pipeline() else (90 if severity == 'critical' else 80 if severity == 'high' else 50),
                        'status': status, 'label': f'{provider} official status', 'url': incident['url'],
                        'analysis': json.dumps(analysis), 'stamp': stamp})
            if automated_pipeline():
                if assessed_score:
                    incident_fallbacks.append(revision_id)
                else:
                    db.execute(text("UPDATE tech_briefs SET status='discarded',updated_at=:stamp WHERE revision_id=:revision"),
                               {'stamp': stamp, 'revision': revision_id})
                    db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp WHERE release_id=:release AND status='published'"),
                               {'stamp': stamp, 'release': release_id})
            created += 1
        # An unavailable provider is never interpreted as recovered.
        if available and cleanup:
            previous = rows(db.execute(text("SELECT r.id,r.source_id,r.version,s.technology FROM technology_releases r "
                                            "JOIN technology_sources s ON s.id=r.source_id WHERE s.adapter='status'")))
            for release in previous:
                if release['technology'] in available and (release['source_id'], release['version']) not in active_keys:
                    db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                                    "WHERE release_id=:release AND (status IN ('review_required','needs_edit') "
                                    "OR (:include_published=1 AND status='published'))"),
                               {'stamp': stamp, 'release': release['id'], 'include_published': int(not automated_pipeline())})
    for revision in incident_fallbacks:
        source_only_fallback(revision, 'significant provider incident from official status page')
    return created


def job_priority(kind: str, payload: dict) -> int:
    """Reserve the front of the queue for consequential source and briefing work."""
    if kind == 'verify-brief':
        return 90
    if kind == 'analyze-brief':
        return 80 if payload.get('urgent') else 30
    if kind in ('generate-rss-brief', 'fetch-article'):
        return 70 if payload.get('urgent') or payload.get('kind') in ('security', 'deprecation') else 40
    if kind == 'fetch-index':
        return 60 if payload.get('source_id') in {'aws-security', 'node-security', 'github-advisories', 'nginx-security'} else 50
    return 40


def enqueue(db, kind: str, payload: dict, key: str):
    ident, stamp = uid(), now()
    db.execute(text('INSERT INTO processing_jobs (id,kind,payload,status,attempts,max_attempts,priority,available_at,idempotency_key,created_at,updated_at) '
                    'VALUES (:id,:kind,:payload,:status,0,3,:priority,:stamp,:key,:stamp,:stamp) ON CONFLICT(idempotency_key) DO NOTHING'),
               {'id': ident, 'kind': kind, 'payload': json.dumps(payload), 'status': 'pending',
                'priority': job_priority(kind, payload), 'stamp': stamp, 'key': key})
    return db.execute(text('SELECT id FROM processing_jobs WHERE idempotency_key=:key'), {'key': key}).scalar_one()


def recover_recent_rust_release_announcements(limit: int = 50) -> int:
    """Repair fresh official stable announcements previously classified as updates."""
    if not automated_pipeline():
        return 0
    start = (datetime.now(timezone.utc).date() - timedelta(days=7)).isoformat()
    count = 0
    with Session.begin() as db:
        candidates = db.execute(text("SELECT r.id,r.published_at,v.id AS revision_id,v.raw_text,f.description "
            "FROM technology_releases r JOIN release_revisions v ON v.release_id=r.id AND v.content_hash=r.latest_hash "
            "JOIN release_facts f ON f.revision_id=v.id WHERE r.source_id='rust-blog' AND r.release_type='update' "
            "AND r.published_at>=:start AND NOT EXISTS (SELECT 1 FROM tech_briefs b WHERE b.revision_id=v.id) "
            "ORDER BY r.published_at DESC LIMIT :limit"), {'start': start, 'limit': limit}).mappings().all()
        for row in candidates:
            title = row['raw_text'].split('\n', 1)[0].strip()
            if not re.fullmatch(r'Announcing Rust \d+\.\d+\.\d+', title, re.I):
                continue
            lane, _ = intake_lane(score=72, kind='release', source_id='rust-blog', title=title,
                                  excerpt=row['description'], published_at=row['published_at'])
            key = f"rss-brief:{row['revision_id']}"
            if lane == 'skip' or db.execute(text('SELECT 1 FROM processing_jobs WHERE idempotency_key=:key'), {'key': key}).first():
                continue
            db.execute(text("UPDATE technology_releases SET release_type='release',updated_at=:stamp WHERE id=:id"),
                       {'stamp': now(), 'id': row['id']})
            enqueue(db, 'generate-rss-brief', {'revision_id': row['revision_id'], 'source_id': 'rust-blog',
                    'title': title, 'score': 72, 'urgent': False}, key)
            pipeline_event(db, row['revision_id'], 'info', 'recovered official Rust release announcement')
            count += 1
    return count



def recover_recent_ai_developer_updates(limit: int = 60) -> int:
    """Reconsider only fresh source-backed AI launches skipped before this rule."""
    if not automated_pipeline():
        return 0
    start = (datetime.now(timezone.utc).date() - timedelta(days=7)).isoformat()
    count = 0
    with Session.begin() as db:
        candidates = db.execute(text("SELECT r.source_id,r.release_type,r.published_at,v.id AS revision_id,v.raw_text,f.description "
            "FROM technology_releases r JOIN release_revisions v ON v.release_id=r.id AND v.content_hash=r.latest_hash "
            "JOIN release_facts f ON f.revision_id=v.id WHERE r.published_at>=:start AND r.source_id NOT LIKE 'status:%' "
            "AND NOT EXISTS (SELECT 1 FROM tech_briefs b WHERE b.revision_id=v.id) "
            "ORDER BY r.published_at DESC LIMIT 500"), {'start': start}).mappings().all()
        for row in candidates:
            title = row['raw_text'].split('\n', 1)[0].strip()
            if not noteworthy_ai_update(title, row['description']):
                continue
            key = f"rss-brief:{row['revision_id']}"
            if db.execute(text('SELECT 1 FROM processing_jobs WHERE idempotency_key=:key'), {'key': key}).first():
                continue
            candidate_score = source_score(title, row['release_type'], row['published_at']) if row['release_type'] in ('security', 'deprecation', 'release', 'update') else 0
            lane, _ = intake_lane(score=candidate_score, kind=row['release_type'], source_id=row['source_id'], title=title, excerpt=row['description'], published_at=row['published_at'])
            if lane == 'skip':
                continue
            enqueue(db, 'generate-rss-brief', {'revision_id': row['revision_id'], 'source_id': row['source_id'], 'title': title, 'score': candidate_score, 'urgent': lane == 'high'}, key)
            pipeline_event(db, row['revision_id'], 'info', 'recovered developer AI update')
            count += 1
            if count >= limit:
                break
    return count


def schedule_due():
    stamp = now()
    with Session.begin() as db:
        sql = 'SELECT * FROM technology_sources WHERE enabled=1 AND (next_due_at IS NULL OR next_due_at<=:stamp) ORDER BY id'
        if engine.dialect.name == 'postgresql':
            sql += ' FOR UPDATE SKIP LOCKED'
        due = rows(db.execute(text(sql), {'stamp': stamp}))
        for source in due:
            enqueue(db, 'fetch-index', {'source_id': source['id']}, f"poll:{source['id']}:{source['next_due_at'] or 'initial'}")
            db.execute(text('UPDATE technology_sources SET next_due_at=:due,updated_at=:stamp WHERE id=:id'),
                       {'due': later(source['interval_seconds']), 'stamp': stamp, 'id': source['id']})
    return len(due)


def manual_recheck(source_id: str):
    with Session.begin() as db:
        if not db.execute(text('SELECT id FROM technology_sources WHERE id=:id'), {'id': source_id}).first():
            raise ValueError('unknown source')
        return enqueue(db, 'fetch-index', {'source_id': source_id}, f'manual:{source_id}:{uid()}')


def claim_job():
    stamp = now()
    with Session.begin() as db:
        db.execute(text("UPDATE processing_jobs SET status='failed',last_error='Lease expired after final attempt',updated_at=:stamp "
                        "WHERE status='processing' AND lease_until<=:stamp AND attempts>=max_attempts"), {'stamp': stamp})
        sql = "SELECT * FROM processing_jobs WHERE ((status='pending' AND available_at<=:stamp) OR (status='processing' AND lease_until<=:stamp)) AND attempts<max_attempts ORDER BY priority DESC,available_at,id LIMIT 1"
        if engine.dialect.name == 'postgresql':
            sql += ' FOR UPDATE SKIP LOCKED'
        job = db.execute(text(sql), {'stamp': stamp}).mappings().first()
        if not job:
            return None
        item = dict(job)
        db.execute(text("UPDATE processing_jobs SET status='processing',attempts=attempts+1,lease_until=:lease,updated_at=:stamp WHERE id=:id"),
                   {'lease': later(120), 'stamp': stamp, 'id': item['id']})
        item['attempts'] += 1
        item['payload'] = json.loads(item['payload'])
        return item


def finish_job(job_id: str):
    with Session.begin() as db:
        db.execute(text("UPDATE processing_jobs SET status='succeeded',lease_until=NULL,updated_at=:stamp WHERE id=:id"), {'stamp': now(), 'id': job_id})


def fail_job(job: dict, error: Exception):
    terminal = job['attempts'] >= job['max_attempts']
    with Session.begin() as db:
        db.execute(text('UPDATE processing_jobs SET status=:status,available_at=:due,lease_until=NULL,last_error=:error,updated_at=:stamp WHERE id=:id'),
                   {'status': 'failed' if terminal else 'pending', 'due': later(min(30 * 2 ** job['attempts'], 3600)),
                    'error': f'{type(error).__name__}: {str(error)[:300]}', 'stamp': now(), 'id': job['id']})
        source_id = job['payload'].get('source_id')
        if source_id and job['kind'] in ('fetch-index', 'fetch-release'):
            message = f'{type(error).__name__}: {str(error)[:300]}'
            db.execute(text('UPDATE technology_sources SET last_error=:error,updated_at=:stamp WHERE id=:id'),
                       {'error': message, 'stamp': now(), 'id': source_id})
            url = job['payload'].get('url') or db.execute(text('SELECT url FROM technology_sources WHERE id=:id'),
                                                           {'id': source_id}).scalar_one()
            record_fetch(db, source_id, url, None, None, error=message)


def defer_budget_job(job: dict, error: BudgetUnavailable):
    """A quota pause is not a processing failure or a consumed job attempt."""
    with Session.begin() as db:
        db.execute(text("UPDATE processing_jobs SET status='pending',attempts=0,"
                        "available_at=:due,lease_until=NULL,last_error=:reason,updated_at=:stamp WHERE id=:id"),
                   {'due': error.retry_at, 'reason': str(error), 'stamp': now(), 'id': job['id']})


def source_record(source_id: str):
    with Session() as db:
        row = db.execute(text('SELECT * FROM technology_sources WHERE id=:id'), {'id': source_id}).mappings().first()
        if not row:
            raise ValueError('unknown source')
        return dict(row)


def source_health():
    with Session() as db:
        data = rows(db.execute(text('SELECT s.id,s.technology,s.url,s.adapter,s.enabled,s.interval_seconds,s.next_due_at,s.last_error,s.updated_at, '
                                    '(SELECT MAX(f.fetched_at) FROM source_fetches f WHERE f.source_id=s.id AND f.url=s.url) last_attempt_at, '
                                    '(SELECT MAX(f.fetched_at) FROM source_fetches f WHERE f.source_id=s.id AND f.url=s.url AND f.status_code IN (200,304)) last_success_at '
                                    'FROM technology_sources s ORDER BY s.id')))
    stamp = datetime.now(timezone.utc)
    for source in data:
        if not source['enabled']:
            status = 'disabled'
        elif os.getenv('OFFLINE_MODE') == '1':
            status = 'paused'
        elif source['last_error']:
            status = 'error'
        elif not source['last_success_at']:
            status = 'pending'
        elif stamp - datetime.fromisoformat(source['last_success_at']) > timedelta(seconds=source['interval_seconds'] * 2 + 300):
            status = 'stale'
        else:
            status = 'healthy'
        source['status'] = status
    return data


def configure_source(source_id: str, *, enabled: bool | None = None, interval_seconds: int | None = None):
    if interval_seconds is not None and not 300 <= interval_seconds <= 604800:
        raise ValueError('interval must be between 300 and 604800 seconds')
    with Session.begin() as db:
        if not db.execute(text('SELECT id FROM technology_sources WHERE id=:id'), {'id': source_id}).first():
            raise ValueError('unknown source')
        if enabled is not None:
            db.execute(text('UPDATE technology_sources SET enabled=:enabled,next_due_at=:due,updated_at=:stamp WHERE id=:id'),
                       {'enabled': int(enabled), 'due': now(), 'stamp': now(), 'id': source_id})
        if interval_seconds is not None:
            db.execute(text('UPDATE technology_sources SET interval_seconds=:interval,updated_at=:stamp WHERE id=:id'),
                       {'interval': interval_seconds, 'stamp': now(), 'id': source_id})
    return source_record(source_id)


def get_html(source: dict, url: str, *, index=False):
    if source['adapter'] == 'fixture_python':
        path = FIXTURE_DIR / ('downloads.html' if index else 'release.html')
        return path.read_text(), 200, None, None
    if os.getenv('OFFLINE_MODE') == '1':
        raise RuntimeError('live source fetching is disabled in offline mode')
    if source['adapter'] not in ('python_downloads', 'rss', 'news_html', 'ghsa', 'nginx_news', 'apache_security'):
        raise ValueError('unsupported source adapter')
    result = fetch_html(url, etag=source['etag'] if index else None,
                        last_modified=source['last_modified'] if index else None)
    return result.body, result.status_code, result.etag, result.last_modified


def record_fetch(db, source_id: str, url: str, status: int | None, digest: str | None,
                 error: str | None = None):
    # The page itself is not kept: evidence lives in release_revisions and
    # release_facts, and full pages grew the database by gigabytes.
    db.execute(text('INSERT INTO source_fetches (id,source_id,url,status_code,content_hash,fetched_at,error) '
                    'VALUES (:id,:source,:url,:status,:digest,:stamp,:error)'),
               {'id': uid(), 'source': source_id, 'url': url, 'status': status,
                'digest': digest, 'stamp': now(), 'error': error})


def prune_fetch_history(*, limit: int = 500, keep_days: int = 14) -> int:
    """Clear page copies stored by earlier versions, in small batches. Log rows stay."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat(timespec='seconds')
    with Session.begin() as db:
        return db.execute(text('UPDATE source_fetches SET body_text=NULL WHERE id IN (SELECT id FROM source_fetches '
                               'WHERE body_text IS NOT NULL AND fetched_at<:cutoff LIMIT :limit)'),
                          {'cutoff': cutoff, 'limit': limit}).rowcount


def prune_history(*, limit: int = 5000, keep_days: int = 14) -> int:
    """Delete old fetch log rows and finished fetch jobs, in batches.

    Jobs that write, analyze or verify a story stay: their keys stop the same
    story from being processed, and paid for, twice.
    """
    def before(days):
        return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec='seconds')
    with Session.begin() as db:
        # An oversized page is remembered for 30 days (see process_rss_index).
        fetches = db.execute(text('DELETE FROM source_fetches WHERE id IN (SELECT id FROM source_fetches WHERE fetched_at<:cutoff '
                                  'AND (error IS NULL OR error<>:oversized OR fetched_at<:month) LIMIT :limit)'),
                             {'cutoff': before(keep_days), 'month': before(31), 'oversized': OVERSIZED, 'limit': limit}).rowcount
        jobs = db.execute(text("DELETE FROM processing_jobs WHERE id IN (SELECT id FROM processing_jobs WHERE status IN ('succeeded','cancelled') "
                               "AND kind IN ('fetch-index','fetch-article','fetch-release') AND updated_at<:cutoff LIMIT :limit)"),
                          {'cutoff': before(keep_days), 'limit': limit}).rowcount
    return max(fetches, jobs)


def process_index(job: dict):
    source = source_record(job['payload']['source_id'])
    if source['adapter'] in ('rss', 'news_html', 'ghsa', 'nginx_news', 'apache_security'):
        return process_rss_index(job, source)
    body, status, etag, modified = get_html(source, source['url'], index=True)
    if status == 304:
        with Session.begin() as db:
            record_fetch(db, source['id'], source['url'], 304, source['last_hash'])
            db.execute(text('UPDATE technology_sources SET last_error=NULL,updated_at=:stamp WHERE id=:id'),
                       {'stamp': now(), 'id': source['id']})
            # The index can stay unchanged while existing release notes are revised.
            known = db.execute(text('SELECT version,canonical_url FROM technology_releases '
                                    'WHERE source_id=:source ORDER BY published_at DESC LIMIT 5'),
                               {'source': source['id']}).mappings().all()
            for release in known:
                enqueue(db, 'fetch-release', {'source_id': source['id'], 'version': release['version'],
                                              'url': release['canonical_url']},
                        f"release:{source['id']}:{release['version']}:{job['id']}")
        return
    if not body:
        raise ValueError('empty downloads page')
    digest = sha256(body.encode()).hexdigest()
    links = discover_releases(body, source['url'])
    if not links:
        raise ValueError('no Python release links found; source structure may have changed')
    with Session.begin() as db:
        record_fetch(db, source['id'], source['url'], status, digest)
        db.execute(text('UPDATE technology_sources SET etag=:etag,last_modified=:modified,last_hash=:digest,last_error=NULL,updated_at=:stamp WHERE id=:id'),
                   {'etag': etag, 'modified': modified, 'digest': digest, 'stamp': now(), 'id': source['id']})
        for link in links:
            enqueue(db, 'fetch-release', {'source_id': source['id'], 'version': link.version, 'url': link.url},
                    f"release:{source['id']}:{link.version}:{job['id']}")


def release_title(source: dict, entry: Entry) -> Entry:
    """Some projects title a release with its bare tag; name the product."""
    if re.fullmatch(r'(?:release )?v?\d+(?:\.\d+)+', entry.title.strip(), re.I):
        name = {'transformers-releases': 'Transformers'}.get(source['id'], source['technology'])
        return replace(entry, title=f"{name} {re.sub(r'(?i)^release ', '', entry.title.strip())} released")
    return entry


def process_rss_index(job: dict, source: dict):
    body, status, etag, modified = get_html(source, source['url'], index=True)
    if status == 304:
        with Session.begin() as db:
            record_fetch(db, source['id'], source['url'], 304, source['last_hash'])
            db.execute(text('UPDATE technology_sources SET last_error=NULL,updated_at=:stamp WHERE id=:id'),
                       {'stamp': now(), 'id': source['id']})
        return
    if not body or status != 200:
        raise ValueError('RSS source unavailable')
    digest = sha256(body.encode()).hexdigest()
    stamp = now()
    if digest == source['last_hash']:
        with Session.begin() as db:
            record_fetch(db, source['id'], source['url'], status, digest)
            db.execute(text('UPDATE technology_sources SET etag=:etag,last_modified=:modified,last_error=NULL,updated_at=:stamp WHERE id=:id'),
                       {'etag': etag, 'modified': modified, 'stamp': stamp, 'id': source['id']})
        return
    if source['adapter'] == 'ghsa':
        project_source = source['id'] in {'containerd-advisories', 'docker-engine-advisories'}
        entries = parse_github_advisories(body, limit=100 if project_source else 12,
                                          technology_override=source['technology'] if project_source else None)
    elif source['adapter'] == 'nginx_news':
        entries = parse_nginx_security_news(body)
    elif source['adapter'] == 'apache_security':
        entries = parse_apache_security(body)
    elif source['adapter'] == 'news_html':
        entries = {'kafka-blog': parse_kafka_blog, 'deepseek-updates': parse_deepseek_updates,
                   'xai-release-notes': parse_xai_release_notes}.get(source['id'], parse_anthropic_news)(body)
    elif source['id'] == 'linux-releases':
        entries = parse_kernel_releases(body)
    elif source['id'] == 'mysql-tags':
        entries = parse_mysql_tags(body)
    else:
        entries = parse_feed(body, source['url'], allowed_hosts=ENTRY_HOSTS.get(source['id']),
                             allow_missing_excerpt=source['id'] in ARTICLE_FEEDS,
                             force_release=source['id'] in RELEASE_FEEDS,
                             security_from_excerpt=source['id'] == 'openssl-releases',
                             preserve_blocks=source['id'] in VERSION_FILTERS)
    if source['id'] in VERSION_FILTERS:
        entries = [release_title(source, entry) for entry in entries
                   if re.fullmatch(VERSION_FILTERS[source['id']], entry.url.rstrip('/').rsplit('/', 1)[-1], re.I)]
    with Session.begin() as db:
        record_fetch(db, source['id'], source['url'], status, digest)
        db.execute(text('UPDATE technology_sources SET etag=:etag,last_modified=:modified,last_hash=:digest,last_error=NULL,updated_at=:stamp WHERE id=:id'),
                   {'etag': etag, 'modified': modified, 'digest': digest, 'stamp': stamp, 'id': source['id']})
        if source['id'] in ARTICLE_FEEDS:
            # Some feeds stamp the current time on every response, so a changed feed
            # says little about its entries. A new or edited entry is fetched at once;
            # an unchanged one again after an hour (a day once it is a week old), which
            # still finds edits made only on the article page.
            week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).date().isoformat()
            # Do not download an oversized page again for a month.
            cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec='seconds')
            oversized = {row[0] for row in db.execute(text(
                'SELECT url FROM source_fetches WHERE source_id=:source AND error=:error AND fetched_at>=:cutoff'),
                {'source': source['id'], 'error': OVERSIZED, 'cutoff': cutoff})}
            for entry in entries:
                if entry.url in oversized:
                    continue
                # Avoid fetching known-stale articles. Undated entries still need a fetch.
                if promotional(entry.title) or low_value(entry.title):
                    continue
                if automated_pipeline() and source['id'] in FRESH_ARTICLES_ONLY and entry.published_at:
                    try:
                        age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(entry.published_at[:10]).date()).days
                    except ValueError:
                        age = -1
                    if age < 0 or age > 7:
                        continue
                old = bool(entry.published_at) and entry.published_at[:10] < week_ago
                version = sha256(f'{entry.title}\n{entry.excerpt}\n{entry.published_at}'.encode()).hexdigest()[:16]
                enqueue(db, 'fetch-article', {'source_id': source['id'], 'title': entry.title,
                                               'url': entry.url, 'published_at': entry.published_at,
                                               'kind': entry.kind, 'score': entry.score,
                                               'urgent': bool(RISK_WORDS.search(entry.title))},
                        f"article:{source['id']}:{entry.key}:{version}:{stamp[:10 if old else 13]}")
        else:
            store_entries(db, source, entries, stamp)


def process_article(job: dict):
    payload = job['payload']
    source = source_record(payload['source_id'])
    try:
        body, status, _, _ = get_html(source, payload['url'])
    except ResponseTooLarge:
        with Session.begin() as db:
            record_fetch(db, source['id'], payload['url'], None, None, error=OVERSIZED)
        print(f"Article skipped, {OVERSIZED}: {payload['url']}", flush=True)
        return
    if not body or status != 200:
        raise ValueError('article unavailable')
    if source['id'] == 'linux-releases':
        excerpt, article_date = kernel_changelog_excerpt(body), None
    else:
        excerpt, article_date = article_excerpt(body, source['id'])
    entry = Entry(sha256(payload['url'].encode()).hexdigest()[:24], payload['title'], payload['url'],
                  excerpt, payload['published_at'] or article_date, payload['kind'], payload['score'])
    with Session.begin() as db:
        record_fetch(db, source['id'], payload['url'], status, sha256(body.encode()).hexdigest())
        store_entries(db, source, [entry], now())


def store_entries(db, source: dict, entries: list[Entry], stamp: str):
    for entry in entries:
        existing = db.execute(text('SELECT * FROM technology_releases WHERE canonical_url=:url'),
                              {'url': entry.url}).mappings().first()
        entry_hash = sha256((entry.title + '\n' + entry.excerpt).encode()).hexdigest()
        if existing and existing['latest_hash'] == entry_hash:
            continue
        if existing and automated_pipeline():
            seen_revision = db.execute(text('SELECT id FROM release_revisions WHERE release_id=:id AND content_hash=:hash LIMIT 1'),
                                       {'id': existing['id'], 'hash': entry_hash}).scalar_one_or_none()
            if seen_revision:
                db.execute(text('UPDATE technology_releases SET latest_hash=:digest,release_type=:kind,published_at=:published,technology=:technology,updated_at=:stamp WHERE id=:id'),
                           {'digest': entry_hash, 'kind': entry.kind, 'published': entry.published_at,
                            'technology': entry.technology or source['technology'], 'stamp': stamp, 'id': existing['id']})
                pipeline_event(db, seen_revision, 'info', 'previously seen source revision')
                continue
            # Both checks precede storage, so a skipped version costs no AI call
            # and a later genuine change is still compared with the kept one.
            latest = db.execute(text('SELECT id,raw_text FROM release_revisions WHERE release_id=:id AND content_hash=:hash LIMIT 1'),
                                {'id': existing['id'], 'hash': existing['latest_hash']}).mappings().first()
            if latest and same_story_text(latest['raw_text'], entry.title + '\n' + entry.excerpt):
                continue
            day_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec='seconds')
            analyzed = db.execute(text("SELECT count(DISTINCT a.revision_id) FROM ai_requests a "
                                       "JOIN release_revisions v ON v.id=a.revision_id "
                                       "WHERE v.release_id=:id AND a.created_at>=:since AND a.prompt_version LIKE 'techwatch-%'"),
                                  {'id': existing['id'], 'since': day_ago}).scalar_one()
            if analyzed >= MAX_AI_REVISIONS_PER_DAY:
                pipeline_event(db, latest['id'] if latest else None, 'info', 'story reached its daily AI revision limit')
                continue
        if not existing:
            # A second official feed can syndicate the same story under a different URL.
            normalized = re.sub(r'[^a-z0-9]+', ' ', entry.title.casefold()).strip()
            candidate = db.execute(text("SELECT r.id,v.raw_text FROM technology_releases r JOIN release_revisions v ON v.release_id=r.id "
                                        "WHERE r.published_at=:published AND r.version LIKE 'rss-%'"),
                                   {'published': entry.published_at}).mappings().all()
            if any(re.sub(r'[^a-z0-9]+', ' ', x['raw_text'].split('\n', 1)[0].casefold()).strip() == normalized for x in candidate):
                continue
            release_id = uid()
            db.execute(text('INSERT INTO technology_releases (id,technology,version,source_id,canonical_url,release_type,published_at,latest_hash,created_at,updated_at) '
                            'VALUES (:id,:technology,:version,:source,:url,:kind,:published,:digest,:stamp,:stamp)'),
                       {'id': release_id, 'technology': entry.technology or source['technology'], 'version': f'rss-{entry.key}',
                        'source': source['id'], 'url': entry.url, 'kind': entry.kind,
                        'published': entry.published_at, 'digest': entry_hash, 'stamp': stamp})
        else:
            release_id = existing['id']
            prior = db.execute(text('SELECT raw_text FROM release_revisions WHERE release_id=:id AND content_hash=:hash LIMIT 1'),
                               {'id': release_id, 'hash': existing['latest_hash']}).scalar_one_or_none()
            db.execute(text('UPDATE technology_releases SET latest_hash=:digest,release_type=:kind,published_at=:published,technology=:technology,updated_at=:stamp WHERE id=:id'),
                       {'digest': entry_hash, 'kind': entry.kind, 'published': entry.published_at,
                        'technology': entry.technology or source['technology'],
                        'stamp': stamp, 'id': release_id})
        revision_id = uid()
        db.execute(text('INSERT INTO release_revisions (id,release_id,content_hash,raw_text,created_at) '
                        'VALUES (:id,:release,:digest,:raw,:stamp)'),
                   {'id': revision_id, 'release': release_id, 'digest': entry_hash,
                    'raw': entry.title + '\n' + entry.excerpt, 'stamp': stamp})
        db.execute(text('INSERT INTO release_facts (id,revision_id,kind,description,evidence_excerpt,evidence_url,confidence) '
                        'VALUES (:id,:revision,:kind,:description,:excerpt,:url,:confidence)'),
                   {'id': uid(), 'revision': revision_id, 'kind': entry.kind, 'description': entry.excerpt,
                    'excerpt': entry.excerpt, 'url': entry.url,
                    'confidence': 'official_advisory' if source['adapter'] == 'ghsa' else 'official_source_excerpt'})
        lane = None
        if automated_pipeline():
            lane, reason = intake_lane(score=entry.score, kind=entry.kind, source_id=source['id'],
                                       title=entry.title, excerpt=entry.excerpt, published_at=entry.published_at)
            if lane == 'skip':
                pipeline_event(db, revision_id,
                               'warning' if entry.kind in ('security', 'incident', 'deprecation') else 'info', reason)
                continue
            # Never suppress a security or breaking update on the basis of a short lead.
            if (lane != 'high' and existing and prior and entry.kind in ('update', 'release')
                    and not RISK_WORDS.search(entry.title + ' ' + entry.excerpt)
                    and '\n' in prior and len(prior.split('\n', 1)[1].strip()) >= 130
                    and not (len(entry.excerpt) >= len(prior.split('\n', 1)[1].strip()) + 200)
                    and stable_lead(*prior.split('\n', 1)) == stable_lead(entry.title, entry.excerpt)
                    and db.execute(text("SELECT 1 FROM tech_briefs WHERE release_id=:id AND status='published' LIMIT 1"),
                                   {'id': release_id}).first()):
                pipeline_event(db, revision_id, 'info', 'routine revision has unchanged lead')
                continue
        enqueue(db, 'generate-rss-brief', {'revision_id': revision_id, 'source_id': source['id'],
                                            'title': entry.title, 'score': entry.score,
                                            'urgent': lane == 'high' or bool(RISK_WORDS.search(entry.title + ' ' + entry.excerpt[:500]))},
                f'rss-brief:{revision_id}')


def process_rss_brief(job: dict):
    payload = job['payload']
    with Session.begin() as db:
        row = db.execute(text('SELECT r.release_id,v.technology,v.canonical_url,v.release_type,v.published_at,f.description FROM release_revisions r '
                              'JOIN technology_releases v ON v.id=r.release_id JOIN release_facts f ON f.revision_id=r.id '
                              'WHERE r.id=:id LIMIT 1'), {'id': payload['revision_id']}).mappings().one()
        if db.execute(text('SELECT id FROM tech_briefs WHERE revision_id=:id'), {'id': payload['revision_id']}).first():
            return
        copy = {'title': payload['title'], 'summary': source_summary(row['description']),
                'why_it_matters': f"Official {row['technology']} update; review its relevance to your work.",
                'next_action': 'Read the official source for details.'}
        status = 'needs_edit' if validate_briefing_copy(copy) else 'review_required'
        db.execute(text('INSERT INTO tech_briefs (id,release_id,revision_id,title,summary,why_it_matters,next_action,score,status,fictional,source_label,source_url,intelligence_json,created_at,updated_at) '
                        'VALUES (:id,:release,:revision,:title,:summary,:why,:action,:score,:status,0,:label,:url,:analysis,:stamp,:stamp)'),
                   {'id': uid(), 'release': row['release_id'], 'revision': payload['revision_id'],
                    'title': copy['title'], 'summary': copy['summary'], 'why': copy['why_it_matters'],
                    'action': copy['next_action'], 'score': payload['score'], 'status': status,
                    'analysis': None,
                    'label': ('GitHub reviewed advisory' if payload['source_id'] == 'github-advisories'
                              else f"{row['technology']} official source"),
                    'url': row['canonical_url'], 'stamp': now()})
        should_analyze = intelligence_configured() and intelligence_eligible(row['release_type'], payload['title'],
                                                                payload['source_id'], row['description'], row['published_at'])
        if should_analyze:
            enqueue(db, 'analyze-brief', {'revision_id': payload['revision_id'],
                                          'urgent': payload.get('urgent', False) or row['release_type'] in ('security', 'deprecation')
                                          or bool(RISK_WORDS.search(payload['title'] + ' ' + row['description'][:500]))},
                    f"ai:{payload['revision_id']}:{PROMPT_VERSION}")
    if automated_pipeline() and not should_analyze:
        source_only_fallback(payload['revision_id'], 'AI analysis unavailable or source not eligible')


def schedule_ai_backfill(limit: int = 6) -> int:
    """Select a few recent, untouched official RSS drafts for the existing review backlog."""
    if not intelligence_configured():
        return 0
    with Session.begin() as db:
        candidates = db.execute(text("SELECT b.revision_id,b.title,r.release_type,r.source_id,r.published_at,f.description "
                                     "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id "
                                     "JOIN release_revisions v ON v.id=b.revision_id "
                                     "JOIN release_facts f ON f.revision_id=b.revision_id "
                                     "WHERE b.status IN ('needs_edit','review_required') AND b.intelligence_json IS NULL "
                                     "AND v.content_hash=r.latest_hash AND r.version LIKE 'rss-%' "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) "
                                     "AND NOT EXISTS (SELECT 1 FROM ai_requests a WHERE a.revision_id=b.revision_id "
                                     "AND a.prompt_version=:version) "
                                     "ORDER BY b.score DESC,r.published_at DESC LIMIT 100"),
                                {'version': PROMPT_VERSION}).mappings().all()
        created = 0
        for row in candidates:
            if not intelligence_eligible(row['release_type'], row['title'], row['source_id'],
                                         row['description'], row['published_at']):
                continue
            key = f"ai:{row['revision_id']}:{PROMPT_VERSION}"
            before = db.execute(text('SELECT status FROM processing_jobs WHERE idempotency_key=:key'),
                                {'key': key}).mappings().first()
            if before:
                if before['status'] == 'succeeded':
                    db.execute(text("UPDATE processing_jobs SET status='pending',attempts=0,available_at=:stamp,"
                                    "lease_until=NULL,last_error=NULL,updated_at=:stamp WHERE idempotency_key=:key"),
                               {'stamp': now(), 'key': key})
                    created += 1
                    if created >= limit:
                        break
                continue
            enqueue(db, 'analyze-brief', {'revision_id': row['revision_id'],
                                          'urgent': row['release_type'] in ('security', 'deprecation')
                                          or bool(RISK_WORDS.search(row['title'] + ' ' + row['description'][:500]))}, key)
            created += 1
            if created >= limit:
                break
    return created


def publish_existing_routine_ai(limit: int = 20) -> int:
    """Recheck valid, unedited AI drafts against the current narrow publication policy."""
    if os.getenv('AUTO_PUBLISH_ROUTINE') != '1':
        return 0
    published = 0
    with Session.begin() as db:
        candidates = db.execute(text("SELECT b.id,b.intelligence_json,r.release_type,r.published_at,"
                                     "v.raw_text,f.description FROM tech_briefs b "
                                     "JOIN technology_releases r ON r.id=b.release_id "
                                     "JOIN release_revisions v ON v.id=b.revision_id "
                                     "JOIN release_facts f ON f.revision_id=b.revision_id "
                                     "WHERE b.status='review_required' AND b.intelligence_json IS NOT NULL "
                                     "AND v.content_hash=r.latest_hash "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) "
                                     "ORDER BY b.updated_at DESC LIMIT 100")).mappings().all()
        for row in candidates:
            analysis = json.loads(row['intelligence_json'])
            if not routine_auto_publishable(analysis, source_title=row['raw_text'].split('\n', 1)[0],
                                            source_text=row['description'],
                                            release_type=row['release_type'],
                                            published_at=row['published_at']):
                continue
            result = db.execute(text("UPDATE tech_briefs SET status='published',updated_at=:stamp "
                                     "WHERE id=:id AND status='review_required' "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit WHERE brief_id=:id)"),
                                {'stamp': now(), 'id': row['id']})
            if result.rowcount:
                db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                                "WHERE release_id=(SELECT release_id FROM tech_briefs WHERE id=:id) "
                                "AND id<>:id AND status='published'"),
                           {'stamp': now(), 'id': row['id']})
                db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) '
                                'VALUES (:id,:brief,:action,:actor,:stamp)'),
                           {'id': uid(), 'brief': row['id'], 'action': 'auto_publish',
                            'actor': 'routine-policy-v2', 'stamp': now()})
                published += 1
                if published >= limit:
                    break
    return published


def schedule_verify_existing(limit: int = 6) -> int:
    """Queue a second check for recent consequential AI drafts already held."""
    if not intelligence_configured() or os.getenv('AUTO_PUBLISH_ROUTINE') != '1':
        return 0
    with Session.begin() as db:
        candidates = db.execute(text("SELECT b.id,b.revision_id,b.intelligence_json,v.raw_text,"
                                     "r.release_type,r.published_at,f.description "
                                     "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id "
                                     "JOIN release_revisions v ON v.id=b.revision_id "
                                     "JOIN release_facts f ON f.revision_id=b.revision_id "
                                     "WHERE b.status='review_required' AND b.intelligence_json IS NOT NULL "
                                     "AND v.content_hash=r.latest_hash "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) "
                                     "AND NOT EXISTS (SELECT 1 FROM ai_requests a WHERE a.revision_id=b.revision_id "
                                     "AND a.prompt_version=:version) "
                                     "ORDER BY b.score DESC,r.published_at DESC LIMIT 100"),
                                {'version': VERIFY_VERSION}).mappings().all()
        created = 0
        for row in candidates:
            analysis = json.loads(row['intelligence_json'])
            if 'verification' in analysis:
                continue
            if not needs_second_check(analysis, source_title=row['raw_text'].split('\n', 1)[0],
                                      source_text=row['description'], release_type=row['release_type'],
                                      published_at=row['published_at']):
                continue
            key = f"verify:{row['revision_id']}:{VERIFY_VERSION}"
            before = db.execute(text('SELECT status FROM processing_jobs WHERE idempotency_key=:key'),
                                {'key': key}).mappings().first()
            if before:
                if before['status'] == 'succeeded':
                    db.execute(text("UPDATE processing_jobs SET status='pending',attempts=0,available_at=:stamp,"
                                    "lease_until=NULL,last_error=NULL,updated_at=:stamp WHERE idempotency_key=:key"),
                               {'stamp': now(), 'key': key})
                    created += 1
                    if created >= limit:
                        break
                continue
            enqueue(db, 'verify-brief', {'revision_id': row['revision_id']}, key)
            created += 1
            if created >= limit:
                break
    return created


def publish_existing_verified_ai(limit: int = 20) -> int:
    """Apply the current deterministic gate to stored second-pass verdicts without new calls."""
    if os.getenv('AUTO_PUBLISH_ROUTINE') != '1':
        return 0
    published = 0
    with Session.begin() as db:
        candidates = db.execute(text("SELECT b.id,b.intelligence_json,v.raw_text,r.release_type,"
                                     "r.published_at,f.description FROM tech_briefs b "
                                     "JOIN technology_releases r ON r.id=b.release_id "
                                     "JOIN release_revisions v ON v.id=b.revision_id "
                                     "JOIN release_facts f ON f.revision_id=b.revision_id "
                                     "WHERE b.status='review_required' AND b.intelligence_json IS NOT NULL "
                                     "AND v.content_hash=r.latest_hash "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id) "
                                     "ORDER BY b.updated_at DESC LIMIT 100")).mappings().all()
        for row in candidates:
            analysis = json.loads(row['intelligence_json'])
            verdict = analysis.get('verification')
            if not verdict or not needs_second_check(
                    analysis, source_title=row['raw_text'].split('\n', 1)[0],
                    source_text=row['description'], release_type=row['release_type'],
                    published_at=row['published_at']):
                continue
            if not verified_auto_publishable(analysis, verdict, source_text=row['description']):
                continue
            result = db.execute(text("UPDATE tech_briefs SET status='published',updated_at=:stamp "
                                     "WHERE id=:id AND status='review_required' "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit WHERE brief_id=:id)"),
                                {'stamp': now(), 'id': row['id']})
            if result.rowcount:
                db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                                "WHERE release_id=(SELECT release_id FROM tech_briefs WHERE id=:id) "
                                "AND id<>:id AND status='published'"),
                           {'stamp': now(), 'id': row['id']})
                db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) '
                                'VALUES (:id,:brief,:action,:actor,:stamp)'),
                           {'id': uid(), 'brief': row['id'], 'action': 'auto_publish_verified',
                            'actor': 'two-pass-policy-v2', 'stamp': now()})
                published += 1
                if published >= limit:
                    break
    return published


def process_ai_brief(job: dict):
    revision_id = job['payload']['revision_id']
    with Session() as db:
        row = db.execute(text("SELECT b.id,b.status,b.intelligence_json,b.title,b.summary,b.why_it_matters,b.next_action,b.score,"
                              "r.canonical_url,r.release_type,r.source_id,r.published_at,r.latest_hash,v.content_hash,f.description "
                              "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id "
                              "JOIN release_revisions v ON v.id=b.revision_id "
                              "JOIN release_facts f ON f.revision_id=b.revision_id "
                              "WHERE b.revision_id=:id LIMIT 1"), {'id': revision_id}).mappings().first()
        was_edited = bool(row and db.execute(text('SELECT 1 FROM review_audit WHERE brief_id=:id LIMIT 1'),
                                             {'id': row['id']}).first())
    if (not row or row['status'] not in ('needs_edit', 'review_required') or row['intelligence_json']
            or row['content_hash'] != row['latest_hash'] or was_edited or not intelligence_configured()):
        return
    try:
        reservation = reserve_ai(revision_id, urgent=(automated_pipeline() and row['score'] >= 80) or row['release_type'] in ('security', 'deprecation')
                                 or row['source_id'] == 'github-advisories'
                                 or bool(RISK_WORDS.search(row['title'] + ' ' + row['description'][:500])))
    except BudgetUnavailable as error:
        if not automated_pipeline():
            raise
        source_only_fallback(revision_id, str(error))
        return
    if reservation is None:
        return
    try:
        try:
            analysis = analyze(row['title'], row['description'], row['canonical_url'])
        except AnalysisError as first_error:
            # A malformed quote or oversized card can be repaired without
            # weakening the factual and publication checks.
            repairable = ('evidence is absent from source', 'evidence has no source', 'does not fit card')
            if not any(fragment in str(first_error) for fragment in repairable):
                raise
            settle_ai(reservation, input_tokens=first_error.usage.get('input_tokens'),
                      output_tokens=first_error.usage.get('output_tokens'), error=str(first_error))
            reservation = reserve_ai(revision_id, urgent=True, prompt_version=PROMPT_VERSION + '-repair')
            if reservation is None:
                if automated_pipeline():
                    source_only_fallback(revision_id, 'AI draft repair already attempted')
                return
            analysis = analyze(row['title'], row['description'], row['canonical_url'],
                               repair_reason=str(first_error))
        if not analysis:
            raise AnalysisError('AI is not configured')
        usage = analysis.pop('_usage', {})
        copy = {field: analysis[field] for field in ('title', 'summary', 'why_it_matters', 'next_action')}
        automatic = os.getenv('AUTO_PUBLISH_ROUTINE') == '1' and routine_auto_publishable(
            analysis, source_title=row['title'], source_text=row['description'],
            release_type=row['release_type'], published_at=row['published_at'])
        second_check = os.getenv('AUTO_PUBLISH_ROUTINE') == '1' and not automatic and needs_second_check(
            analysis, source_title=row['title'], source_text=row['description'],
            release_type=row['release_type'], published_at=row['published_at'])
        with Session.begin() as db:
            result = db.execute(text("UPDATE tech_briefs SET title=:title,summary=:summary,why_it_matters=:why,"
                            "next_action=:action,intelligence_json=:analysis,status=:status,updated_at=:stamp "
                            "WHERE id=:id AND status IN ('needs_edit','review_required') AND intelligence_json IS NULL "
                            "AND NOT EXISTS (SELECT 1 FROM review_audit WHERE brief_id=:id) "
                            "AND EXISTS (SELECT 1 FROM technology_releases r JOIN release_revisions v "
                            "ON v.release_id=r.id WHERE v.id=:revision AND r.latest_hash=v.content_hash)"),
                       {'title': copy['title'], 'summary': copy['summary'], 'why': copy['why_it_matters'],
                        'action': copy['next_action'], 'analysis': json.dumps(analysis),
                        'status': 'published' if automatic else 'review_required', 'stamp': now(),
                        'id': row['id'], 'revision': revision_id})
            if result.rowcount and automatic:
                db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                                "WHERE release_id=(SELECT release_id FROM tech_briefs WHERE id=:id) "
                                "AND id<>:id AND status='published'"),
                           {'stamp': now(), 'id': row['id']})
                db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) '
                                'VALUES (:id,:brief,:action,:actor,:stamp)'),
                           {'id': uid(), 'brief': row['id'], 'action': 'auto_publish',
                            'actor': 'routine-policy-v1', 'stamp': now()})
            if result.rowcount and second_check:
                enqueue(db, 'verify-brief', {'revision_id': revision_id},
                        f'verify:{revision_id}:{VERIFY_VERSION}')
            settle_ai(reservation, input_tokens=usage.get('input_tokens'), output_tokens=usage.get('output_tokens'),
                      error=None if result.rowcount else 'draft_changed_during_analysis', db=db)
        if automated_pipeline() and result.rowcount and not automatic and not second_check:
            source_only_fallback(revision_id, 'AI draft did not pass publication eligibility')
    except Exception as error:
        usage = error.usage if isinstance(error, AnalysisError) else {}
        settle_ai(reservation, input_tokens=usage.get('input_tokens'),
                  output_tokens=usage.get('output_tokens'),
                  error=ai_error_category(error), rejected=key_rejected(error))
        if automated_pipeline():
            source_only_fallback(revision_id, 'AI analysis failed: ' + ai_error_category(error))


def process_verify_brief(job: dict):
    revision_id = job['payload']['revision_id']
    with Session() as db:
        row = db.execute(text("SELECT b.id,b.status,b.intelligence_json,b.title,b.summary,b.why_it_matters,"
                              "b.next_action,r.canonical_url,r.release_type,r.published_at,r.latest_hash,"
                              "v.content_hash,v.raw_text,f.description FROM tech_briefs b "
                              "JOIN technology_releases r ON r.id=b.release_id "
                              "JOIN release_revisions v ON v.id=b.revision_id "
                              "JOIN release_facts f ON f.revision_id=b.revision_id "
                              "WHERE b.revision_id=:id LIMIT 1"), {'id': revision_id}).mappings().first()
        was_edited = bool(row and db.execute(text('SELECT 1 FROM review_audit WHERE brief_id=:id LIMIT 1'),
                                             {'id': row['id']}).first())
    if (not row or row['status'] != 'review_required' or not row['intelligence_json']
            or row['content_hash'] != row['latest_hash'] or was_edited
            or not intelligence_configured() or os.getenv('AUTO_PUBLISH_ROUTINE') != '1'):
        return
    analysis = json.loads(row['intelligence_json'])
    if 'verification' in analysis:
        return
    source_title = row['raw_text'].split('\n', 1)[0]
    if not needs_second_check(analysis, source_title=source_title, source_text=row['description'],
                              release_type=row['release_type'], published_at=row['published_at']):
        return
    try:
        reservation = reserve_ai(revision_id, urgent=True, prompt_version=VERIFY_VERSION)
    except BudgetUnavailable as error:
        if not automated_pipeline():
            raise
        source_only_fallback(revision_id, str(error))
        return
    if reservation is None:
        return
    try:
        verdict = verify(source_title, row['description'], row['canonical_url'], analysis)
        if not verdict:
            raise AnalysisError('AI verification is not configured')
        usage = verdict.pop('_usage', {})
        publish = verified_auto_publishable(analysis, verdict, source_text=row['description'])
        analysis['verification'] = verdict
        with Session.begin() as db:
            result = db.execute(text("UPDATE tech_briefs SET intelligence_json=:analysis,status=:status,"
                                     "updated_at=:stamp WHERE id=:id AND status='review_required' "
                                     "AND NOT EXISTS (SELECT 1 FROM review_audit WHERE brief_id=:id) "
                                     "AND EXISTS (SELECT 1 FROM technology_releases r JOIN release_revisions v "
                                     "ON v.release_id=r.id WHERE v.id=:revision AND r.latest_hash=v.content_hash)"),
                                {'analysis': json.dumps(analysis),
                                 'status': 'published' if publish else 'review_required',
                                 'stamp': now(), 'id': row['id'], 'revision': revision_id})
            if result.rowcount and publish:
                db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp "
                                "WHERE release_id=(SELECT release_id FROM tech_briefs WHERE id=:id) "
                                "AND id<>:id AND status='published'"),
                           {'stamp': now(), 'id': row['id']})
                db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) '
                                'VALUES (:id,:brief,:action,:actor,:stamp)'),
                           {'id': uid(), 'brief': row['id'], 'action': 'auto_publish_verified',
                            'actor': 'two-pass-policy-v1', 'stamp': now()})
            settle_ai(reservation, input_tokens=usage.get('input_tokens'), output_tokens=usage.get('output_tokens'),
                      error=None if result.rowcount else 'draft_changed_during_verification', db=db)
        if automated_pipeline() and result.rowcount and not publish:
            source_only_fallback(revision_id, 'independent verification did not support the AI draft')
    except Exception as error:
        usage = error.usage if isinstance(error, AnalysisError) else {}
        settle_ai(reservation, input_tokens=usage.get('input_tokens'),
                  output_tokens=usage.get('output_tokens'),
                  error=ai_error_category(error), rejected=key_rejected(error))
        if automated_pipeline():
            source_only_fallback(revision_id, 'AI verification failed: ' + ai_error_category(error))


def process_release(job: dict):
    source = source_record(job['payload']['source_id'])
    url = job['payload']['url']
    body, status, _, _ = get_html(source, url)
    if not body or status != 200:
        raise ValueError('release page unavailable')
    parsed = parse_release(body, url, job['payload']['version'])
    digest = sha256(body.encode()).hexdigest()
    with Session.begin() as db:
        record_fetch(db, source['id'], url, status, digest)
        release = db.execute(text('SELECT * FROM technology_releases WHERE technology=:tech AND version=:version'),
                             {'tech': 'Python', 'version': parsed.version}).mappings().first()
        stamp = now()
        if release and release['latest_hash'] == digest:
            return
        if release:
            release_id = release['id']
            db.execute(text('UPDATE technology_releases SET latest_hash=:digest,updated_at=:stamp,release_type=:type,published_at=:published WHERE id=:id'),
                       {'digest': digest, 'stamp': stamp, 'type': parsed.release_type,
                        'published': parsed.published_at, 'id': release_id})
        else:
            release_id = uid()
            db.execute(text('INSERT INTO technology_releases (id,technology,version,source_id,canonical_url,release_type,published_at,latest_hash,created_at,updated_at) '
                            'VALUES (:id,:tech,:version,:source,:url,:type,:published,:digest,:stamp,:stamp)'),
                       {'id': release_id, 'tech': 'Python', 'version': parsed.version, 'source': source['id'],
                        'url': parsed.url, 'type': parsed.release_type, 'published': parsed.published_at,
                        'digest': digest, 'stamp': stamp})
        revision_id = uid()
        db.execute(text('INSERT INTO release_revisions (id,release_id,content_hash,raw_text,created_at) VALUES (:id,:release,:digest,:raw,:stamp)'),
                   {'id': revision_id, 'release': release_id, 'digest': digest, 'raw': parsed.raw_text, 'stamp': stamp})
        db.execute(text('INSERT INTO release_facts (id,revision_id,kind,description,evidence_excerpt,evidence_url,confidence) '
                        'VALUES (:id,:revision,:kind,:description,:evidence,:url,:confidence)'),
                   {'id': uid(), 'revision': revision_id, 'kind': parsed.release_type, 'description': parsed.evidence,
                    'evidence': parsed.evidence, 'url': parsed.url, 'confidence': 'source_text'})
        if automated_pipeline() and source['adapter'] != 'fixture_python':
            lane, reason = intake_lane(score=85 if parsed.release_type == 'security' else 75,
                                       kind=parsed.release_type, source_id=source['id'],
                                       title=f'Python {parsed.version} release', excerpt=parsed.evidence,
                                       published_at=parsed.published_at)
            if lane == 'skip':
                pipeline_event(db, revision_id, 'warning' if parsed.release_type == 'security' else 'info', reason)
                return
        enqueue(db, 'generate-brief', {'revision_id': revision_id, 'fictional': source['adapter'] == 'fixture_python'},
                f'brief:{revision_id}')


def first_sentence(value: str) -> str:
    return re.split(r'(?<=[.!?])\s+', value.strip(), maxsplit=1)[0]


def source_summary(value: str, *, max_chars: int = 250) -> str:
    """Keep complete source sentences when they fit; never cut a factual clause."""
    sentences = re.split(r'(?<=[.!?])\s+', value.strip())
    chosen = []
    for sentence in sentences:
        candidate = ' '.join([*chosen, sentence])
        if len(candidate) > max_chars:
            break
        chosen.append(sentence)
        if (summary_word_count(candidate) >= MIN_SUMMARY_WORDS if enforce_summary_word_minimum()
                else len(candidate) >= 150):
            break
    return ' '.join(chosen) if chosen else first_sentence(value)


def process_brief(job: dict):
    revision_id = job['payload']['revision_id']
    with Session.begin() as db:
        row = db.execute(text('SELECT r.id revision_id,r.release_id,v.version,v.release_type,v.canonical_url,v.published_at,v.source_id,f.description '
                              'FROM release_revisions r JOIN technology_releases v ON v.id=r.release_id '
                              'JOIN release_facts f ON f.revision_id=r.id WHERE r.id=:id LIMIT 1'),
                         {'id': revision_id}).mappings().first()
        if not row:
            raise ValueError('revision has no verified source fact')
        row = dict(row)
        fictional = bool(job['payload']['fictional'])
        copy = {
            'title': f"Python {row['version']} {'security release' if row['release_type']=='security' else 'release'}",
            'summary': source_summary(row['description']),
            'why_it_matters': f"Teams following Python {row['version'].rsplit('.', 1)[0]} may need to review this release.",
            'next_action': 'Review the release notes before upgrading.' if not fictional else 'Review the recorded sample evidence.',
        }
        errors = validate_briefing_copy(copy, allow_short_sample=fictional)
        status = 'needs_edit' if errors else ('published' if fictional else 'review_required')
        if db.execute(text('SELECT id FROM tech_briefs WHERE revision_id=:id'), {'id': revision_id}).first():
            return
        stamp = now()
        if status == 'published':
            db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp WHERE release_id=:release AND status='published'"),
                       {'stamp': stamp, 'release': row['release_id']})
        db.execute(text('INSERT INTO tech_briefs (id,release_id,revision_id,title,summary,why_it_matters,next_action,score,status,fictional,source_label,source_url,created_at,updated_at) '
                        'VALUES (:id,:release,:revision,:title,:summary,:why,:action,:score,:status,:fictional,:label,:url,:stamp,:stamp)'),
                   {'id': uid(), 'release': row['release_id'], 'revision': revision_id, **{'title': copy['title'], 'summary': copy['summary']},
                    'why': copy['why_it_matters'], 'action': copy['next_action'],
                    'score': 75 if row['release_type']=='security' else 50, 'status': status,
                    'fictional': int(fictional), 'label': 'Fictional recorded sample' if fictional else 'Python.org official release',
                    'url': None if fictional else row['canonical_url'], 'stamp': stamp})
        should_analyze = not fictional and intelligence_configured() and intelligence_eligible(
                row['release_type'], copy['title'], row['source_id'], row['description'], row['published_at'])
        if should_analyze:
            enqueue(db, 'analyze-brief', {'revision_id': revision_id},
                    f'ai:{revision_id}:{PROMPT_VERSION}')
    if automated_pipeline() and not fictional and not should_analyze:
        source_only_fallback(revision_id, 'AI analysis unavailable or source not eligible')


def run_once():
    job = claim_job()
    if not job:
        return False
    try:
        {'fetch-index': process_index, 'fetch-release': process_release, 'fetch-article': process_article,
         'generate-brief': process_brief,
         'generate-rss-brief': process_rss_brief,
         'analyze-brief': process_ai_brief, 'verify-brief': process_verify_brief}[job['kind']](job)
        finish_job(job['id'])
    except BudgetUnavailable as error:
        defer_budget_job(job, error)
    except Exception as error:
        fail_job(job, error)
    return True


BRIEF_ITEM_SQL = ("SELECT b.*,r.technology,r.version,r.release_type,r.published_at,r.source_id,r.created_at AS first_seen_at "
                  "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id ")


def brief_item(x: dict) -> dict:
    return {'id': x['id'], 'release_id': x['release_id'], 'type': x['release_type'], 'technology': x['technology'], 'source_id': x['source_id'], 'title': plain_text(x['title']),
            'summary': plain_text(x['summary']), 'why_it_matters': plain_text(x['why_it_matters']), 'next_action': plain_text(x['next_action']),
            'source_label': x['source_label'], 'source_url': x['source_url'], 'fictional': bool(x['fictional']),
            'topic': ('Security' if x['release_type'] == 'security' else
                      'Reliability & observability' if x['source_id'].startswith('status:') else
                      'AI models & APIs' if developer_ai_relevant(x['title'], x['summary'], x['technology']) else
                      next((s[3] for s in SOURCES if s[0] == x['source_id']), 'Backend & APIs')),
            'published_at': x['published_at'], 'updated_at': x['updated_at'], 'first_seen_at': x['first_seen_at'],
            'score': x['score'], 'intelligence': json.loads(x['intelligence_json']) if x['intelligence_json'] else None}


def published_items():
    with Session() as db:
        data = rows(db.execute(text(BRIEF_ITEM_SQL + "WHERE b.status='published' "
                                    'ORDER BY COALESCE(r.published_at,b.created_at) DESC,b.score DESC')))
    return [brief_item(x) for x in data]


def saved_items(ids: set[str]) -> list[dict]:
    """Saved stories in their current version, keeping the saved copy if none is published.

    A publisher's edit replaces a briefing with a new id. Withdrawn or rejected
    briefings stay hidden.
    """
    if not ids:
        return []
    with Session() as db:
        saved = rows(db.execute(text(BRIEF_ITEM_SQL + "WHERE b.id IN :ids AND b.status IN ('published','superseded') "
                                     'ORDER BY COALESCE(r.published_at,b.created_at) DESC,b.created_at DESC')
                                .bindparams(bindparam('ids', expanding=True)), {'ids': sorted(ids)}))
        if not saved:
            return []
        current = {x['release_id']: x for x in rows(db.execute(text(
            BRIEF_ITEM_SQL + "WHERE b.release_id IN :releases AND b.status='published'")
            .bindparams(bindparam('releases', expanding=True)), {'releases': sorted({x['release_id'] for x in saved})}))}
    items, seen = [], set()
    for x in saved:
        if x['release_id'] not in seen:
            seen.add(x['release_id'])
            items.append(brief_item(current.get(x['release_id'], x)))
    return items


def event_detail(brief_id: str):
    with Session() as db:
        brief = db.execute(text("SELECT b.*,r.technology,r.version,r.release_type,r.published_at FROM tech_briefs b "
                                "JOIN technology_releases r ON r.id=b.release_id WHERE b.status='published' "
                                # An older link opens the current version of the same story.
                                "AND b.release_id=(SELECT release_id FROM tech_briefs WHERE id=:id "
                                "AND status IN ('published','superseded')) LIMIT 1"),
                           {'id': brief_id}).mappings().first()
        if not brief:
            return None
        facts = rows(db.execute(text('SELECT kind,description,evidence_excerpt,evidence_url,confidence '
                                     'FROM release_facts WHERE revision_id=:id ORDER BY id'),
                                {'id': brief['revision_id']}))
        return {'id': brief['id'], 'technology': brief['technology'], 'version': None if brief['version'].startswith('rss-') else brief['version'],
                'type': brief['release_type'], 'title': plain_text(brief['title']), 'summary': plain_text(brief['summary']),
                'why_it_matters': plain_text(brief['why_it_matters']), 'next_action': plain_text(brief['next_action']),
                'source_label': brief['source_label'], 'source_url': brief['source_url'],
                'fictional': bool(brief['fictional']), 'published_at': brief['published_at'],
                'status': brief['status'], 'facts': facts}


def review_queue():
    with Session() as db:
        result = rows(db.execute(text("SELECT b.id,b.title,b.summary,b.status,b.source_url,b.source_label,b.score,b.created_at,b.intelligence_json,"
                                    "r.technology,r.release_type,r.published_at,substr(f.evidence_excerpt,1,320) evidence_preview "
                                    'FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id '
                                    'JOIN release_facts f ON f.revision_id=b.revision_id '
                                    "WHERE b.status IN ('review_required','needs_edit') ORDER BY b.score DESC,b.created_at DESC LIMIT 200")))
        for item in result:
            item['intelligence'] = json.loads(item.pop('intelligence_json')) if item['intelligence_json'] else None
        return result


def attention_queue(limit: int = 50):
    """Recent high-impact candidates held for operator attention."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).date().isoformat()
    with Session() as db:
        result = rows(db.execute(text("SELECT b.id,b.title,b.summary,b.status,b.source_url,b.source_label,"
                                      "b.score,b.created_at,b.intelligence_json,r.technology,r.release_type,"
                                      "r.published_at,substr(f.evidence_excerpt,1,320) evidence_preview "
                                      "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id "
                                      "JOIN release_facts f ON f.revision_id=b.revision_id "
                                      "WHERE b.status IN ('review_required','needs_edit') "
                                      "AND r.published_at>=:cutoff "
                                      "AND (r.release_type IN ('incident','security','deprecation') OR b.score>=70) "
                                      "ORDER BY CASE r.release_type WHEN 'incident' THEN 0 "
                                      "WHEN 'security' THEN 1 WHEN 'deprecation' THEN 2 ELSE 3 END, "
                                      "b.score DESC,r.published_at DESC LIMIT :limit"),
                                 {'cutoff': cutoff, 'limit': limit}))
    for item in result:
        item['intelligence'] = json.loads(item.pop('intelligence_json')) if item['intelligence_json'] else None
        if not item['intelligence']:
            item['hold_reason'] = 'Analysis or editorial review is pending; check source evidence and processing status.'
        elif (item['intelligence'].get('verification') or {}).get('supported') is False:
            item['hold_reason'] = 'Independent verification did not support the draft.'
        else:
            item['hold_reason'] = 'Publication or editorial review is pending.'
    return result


def draft_detail(brief_id: str):
    with Session() as db:
        brief = db.execute(text('SELECT b.*,r.technology,r.version,r.release_type,r.published_at '
                                'FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id WHERE b.id=:id'),
                           {'id': brief_id}).mappings().first()
        if not brief:
            return None
        facts = rows(db.execute(text('SELECT kind,description,evidence_excerpt,evidence_url,confidence '
                                     'FROM release_facts WHERE revision_id=:id ORDER BY id'),
                                {'id': brief['revision_id']}))
        result = dict(brief)
        result['intelligence'] = json.loads(result.pop('intelligence_json')) if result['intelligence_json'] else None
        return {**result, 'facts': facts}


def review_decision(brief_id: str, action: str, actor: str = 'local-admin'):
    if action not in ('publish', 'reject', 'withdraw'):
        raise ValueError('invalid review action')
    with Session.begin() as db:
        row = db.execute(text('SELECT * FROM tech_briefs WHERE id=:id'), {'id': brief_id}).mappings().first()
        if not row:
            raise ValueError('brief not found')
        row = dict(row)
        allowed = ('published',) if action == 'withdraw' else ('review_required', 'needs_edit')
        if row['status'] not in allowed:
            raise ValueError('brief is not awaiting review')
        if action == 'publish':
            errors = validate_briefing_copy(row)
            if errors:
                raise ValueError('brief copy needs editing: ' + ', '.join(errors))
            if not db.execute(text('SELECT id FROM release_facts WHERE revision_id=:id'), {'id': row['revision_id']}).first():
                raise ValueError('brief has no source evidence')
        status = {'publish': 'published', 'reject': 'rejected', 'withdraw': 'withdrawn'}[action]
        if status == 'published':
            db.execute(text("UPDATE tech_briefs SET status='superseded',updated_at=:stamp WHERE release_id=:release AND status='published'"),
                       {'stamp': now(), 'release': row['release_id']})
        db.execute(text('UPDATE tech_briefs SET status=:status,updated_at=:stamp WHERE id=:id'),
                   {'status': status, 'stamp': now(), 'id': brief_id})
        db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) VALUES (:id,:brief,:action,:actor,:stamp)'),
                   {'id': uid(), 'brief': brief_id, 'action': action, 'actor': actor, 'stamp': now()})
    return {'id': brief_id, 'status': status}


def edit_brief(brief_id: str, changes: dict, actor: str = 'local-admin'):
    copy_fields = {'title', 'summary', 'why_it_matters', 'next_action'}
    rank_fields = {'rank_score', 'rank_reason', 'rank_until'}
    allowed = copy_fields | {'severity', 'evidence_quote'} | rank_fields
    if not changes or set(changes) - allowed:
        raise ValueError('unsupported briefing edit field')
    if ('severity' in changes) != ('evidence_quote' in changes):
        raise ValueError('severity and exact evidence quote must be provided together')
    if rank_fields & changes.keys():
        if not rank_fields <= changes.keys() or 'severity' not in changes:
            raise ValueError('ranking override requires score, reason, expiry and evidence-backed severity')
        if type(changes['rank_score']) is not int or not 0 <= changes['rank_score'] <= 100:
            raise ValueError('ranking score must be an integer from 0 to 100')
        if not isinstance(changes['rank_reason'], str) or not 15 <= len(changes['rank_reason'].strip()) <= 300:
            raise ValueError('ranking reason must be 15–300 characters')
        try:
            expiry = datetime.strptime(changes['rank_until'], '%Y-%m-%d').date()
        except (TypeError, ValueError):
            raise ValueError('ranking expiry must be a date in YYYY-MM-DD format')
        today = datetime.now(timezone.utc).date()
        if not today <= expiry <= today + timedelta(days=30):
            raise ValueError('ranking expiry must be within the next 30 days')
    with Session.begin() as db:
        row = db.execute(text('SELECT * FROM tech_briefs WHERE id=:id'), {'id': brief_id}).mappings().first()
        if not row or row['status'] not in ('review_required', 'needs_edit', 'published'):
            raise ValueError('brief is not awaiting review')
        copy = {key: changes.get(key, row[key]) for key in copy_fields}
        errors = validate_briefing_copy(copy)
        if errors:
            raise ValueError(', '.join(errors))
        analysis = json.loads(row['intelligence_json']) if row['intelligence_json'] else None
        retained_analysis = row['intelligence_json'] if analysis and analysis.get('rule_version') in ('official-status-v1', 'editorial-evidence-v1') else None
        if 'severity' in changes:
            if changes['severity'] not in ('critical', 'high', 'medium', 'low', 'unknown'):
                raise ValueError('invalid severity')
            quote = changes['evidence_quote'].strip()
            raw = db.execute(text('SELECT raw_text FROM release_revisions WHERE id=:id'),
                             {'id': row['revision_id']}).scalar_one()
            if len(quote) < 20 or len(quote) > 500 or quote not in raw:
                raise ValueError('severity evidence must be an exact 20–500 character source quote')
            editorial = {'rule_version': 'editorial-evidence-v1',
                         'severity': changes['severity'], 'confidence': 'reviewed',
                         'evidence_quote': quote, 'actor': actor}
            if rank_fields <= changes.keys():
                editorial['ranking_override'] = {'score': changes['rank_score'],
                    'reason': changes['rank_reason'].strip(), 'until': changes['rank_until']}
            retained_analysis = json.dumps(editorial)
        db.execute(text('UPDATE tech_briefs SET title=:title,summary=:summary,why_it_matters=:why,next_action=:action,status=:status,intelligence_json=:analysis,updated_at=:stamp WHERE id=:id'),
                   {'title': copy['title'], 'summary': copy['summary'], 'why': copy['why_it_matters'],
                    'action': copy['next_action'], 'status': 'review_required', 'analysis': retained_analysis,
                    'stamp': now(), 'id': brief_id})
        db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) VALUES (:id,:brief,:action,:actor,:stamp)'),
                   {'id': uid(), 'brief': brief_id, 'action': 'edit', 'actor': actor, 'stamp': now()})
    return {'id': brief_id, 'status': 'review_required'}
