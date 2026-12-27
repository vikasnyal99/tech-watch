"""Turn discovery leads into existing jobs only using verified official pages."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup
from sqlalchemy import text

from backend.db import Session
from backend.fetcher import fetch_html
from backend.rss_source import Entry, classify, score, clean
from backend.engine import store_entries, now

# Exact hosts AND article paths, tied to an already registered official publisher.
SOURCES = {
    'nodejs.org': [('/en/blog/', 'node-blog')],
    'github.blog': [('/changelog/', 'github-changelog')],  # redirects to blog.github.com
    'blog.github.com': [('/changelog/', 'github-changelog')],
    'aws.amazon.com': [('/about-aws/whats-new/', 'aws-news'), ('/blogs/aws/', 'aws-news'), ('/security/security-bulletins/', 'aws-security')],
    'blog.cloudflare.com': [('/', 'cloudflare-blog')],
    'openai.com': [('/index/', 'openai-news')],
    'claude.com': [('/resources/articles/', 'claude-articles')],
    'cloud.google.com': [('/blog/products/', 'gcp-blog')],
    'www.anthropic.com': [('/news/', 'anthropic-news'), ('/research/', 'anthropic-news'), ('/engineering/', 'anthropic-news'), ('/claude-', 'anthropic-news')],
    'deepmind.google': [('/blog/', 'google-deepmind-blog')],
    'mistral.ai': [('/news/', 'mistral-news')],
    'huggingface.co': [('/blog/', 'huggingface-blog')],
    'developer.nvidia.com': [('/blog/', 'nvidia-developer')],
    'blog.modelcontextprotocol.io': [('/posts/', 'mcp-blog')],
    'cursor.com': [('/changelog/', 'cursor-changelog')],
    'pytorch.org': [('/blog/', 'pytorch-blog')],
    'engineering.fb.com': [('/', 'meta-engineering')],
    'vercel.com': [('/changelog/', 'vercel-changelog'), ('/blog/', 'vercel-changelog')],
    'supabase.com': [('/blog/', 'supabase-blog')],
    'bun.com': [('/blog/', 'bun-blog')],
    'deno.com': [('/blog/', 'deno-blog')],
    'arxiv.org': [('/abs/', 'research-papers')],
    'eprint.iacr.org': [('/', 'research-papers')],
    'go.dev': [('/blog/', 'go-blog')],
    'blog.rust-lang.org': [('/', 'rust-blog')],
    'www.postgresql.org': [('/about/news/', 'postgresql-news')],
    'devblogs.microsoft.com': [('/typescript/', 'typescript-blog'), ('/dotnet/', 'dotnet-blog'), ('/foundry/', 'foundry-blog')],
    'kubernetes.io': [('/blog/', 'kubernetes-blog')],
    'redis.io': [('/blog/', 'redis-blog')],
    'grafana.com': [('/blog/', 'grafana-blog')],
    'cloudblog.withgoogle.com': [('/products/', 'gcp-blog')],
}


def source_for(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443):
            return None
        for prefix, source_id in SOURCES.get(parsed.hostname or '', []):
            if parsed.path.startswith(prefix) and len(parsed.path.rstrip('/')) > len(prefix.rstrip('/')):
                return source_id
    except ValueError:
        pass
    return None


def normalized_url(url):
    parsed = urlsplit(url)
    return urlunsplit(('https', parsed.hostname.lower(), parsed.path.rstrip('/') or '/', '', ''))


def extract_official(html, source_id):
    # Neither title nor date nor excerpt is taken from the model's response.
    soup = BeautifulSoup(html, 'html.parser')
    heading = soup.select_one('article h1, main h1, h1')
    title = heading.get_text(' ', strip=True) if heading else ''
    if not title and source_id == 'aws-security' and soup.title:
        # AWS security bulletins render their heading as plain main text.
        title = soup.title.get_text(' ', strip=True)
    if not title or len(title) > 500:
        raise ValueError('official article headline missing')
    article_date = None
    if not article_date:
        for selector in ('meta[property="article:published_time"]', 'meta[name="date"]', 'time[datetime]'):
            tag = soup.select_one(selector)
            raw = tag.get('content') or tag.get('datetime') if tag else None
            if raw:
                try:
                    article_date = datetime.fromisoformat(raw.replace('Z', '+00:00')).date().isoformat()
                    break
                except ValueError:
                    continue
    if not article_date:
        # Structured data is the only date on several publishers' pages.
        match = re.search(r'"datePublished":\s*"(20\d\d-\d\d-\d\d)', html)
        article_date = match.group(1) if match else None
    body = (soup.find('main') if source_id == 'huggingface-blog' else None) or soup.find('article') or soup.find('main')
    if body is None:
        raise ValueError('official article body missing')
    if not article_date and source_id == 'aws-news':
        # AWS What's New pages expose their publication date in the page body,
        # rather than the metadata used by most publishers.
        for element in body.select('.wn-body'):
            match = re.search(r'\bPosted\s+on:\s*([A-Za-z]+\s+\d{1,2},\s+\d{4})\b', element.get_text(' ', strip=True), re.I)
            if match:
                for fmt in ('%b %d, %Y', '%B %d, %Y'):
                    try:
                        article_date = datetime.strptime(match.group(1), fmt).date().isoformat()
                        break
                    except ValueError:
                        pass
                if article_date:
                    break
    if not article_date and source_id == 'aws-security':
        match = re.search(r'Publication Date:\s*(\d{1,2}/\d{1,2}/\d{4})', body.get_text(' ', strip=True), re.I)
        if match:
            article_date = datetime.strptime(match.group(1), '%m/%d/%Y').date().isoformat()
    for element in body.select('script,style,nav,footer,aside,header'):
        element.decompose()
    parts = []
    for element in body.select('p,li'):
        if element.find_parent(['p', 'li']) is not None:
            continue
        value = clean(element.get_text(' ', strip=True))
        if len(value) >= 25 and value not in parts:
            parts.append(value)
        if sum(map(len, parts)) >= 3900:
            break
    # Lead with the source paragraph that actually describes a named launch,
    # rather than a generic anecdote that would make a poor source-only card.
    match = re.match(r'^(?:introducing|announcing)\s+(.{3,60})$', title, re.I)
    if match:
        subject = match.group(1).strip(' :.!')
        for index, part in enumerate(parts):
            if len(part) >= 80 and re.search(r'(?<!\w)' + re.escape(subject) + r'(?!\w)', part, re.I):
                parts = parts[index:]
                break
    excerpt = ' '.join(parts)[:4000]
    if len(excerpt) < 100:
        raise ValueError('official article has too little source text')
    if not article_date:
        raise ValueError('official publication date missing')
    age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(article_date).date()).days
    if not 0 <= age <= 7:
        raise ValueError('official article outside freshness window')
    return title, excerpt, article_date


def extract_paper(html):
    """Title, abstract and date from a paper's own citation metadata."""
    soup = BeautifulSoup(html, 'html.parser')
    def meta(*names):
        for name in names:
            tag = soup.find('meta', attrs={'name': name}) or soup.find('meta', attrs={'property': name})
            if tag and tag.get('content'):
                return clean(tag['content'])
        return ''
    title, excerpt = meta('citation_title'), meta('citation_abstract', 'og:description')
    stamp = meta('article:published_time', 'citation_online_date', 'citation_date').replace('/', '-')[:10]
    if not title or len(excerpt) < 200:
        raise ValueError('paper has no usable abstract')
    try:
        age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(stamp).date()).days
    except ValueError:
        raise ValueError('official publication date missing') from None
    if not 0 <= age <= 7:
        raise ValueError('official article outside freshness window')
    return title[:500], excerpt[:4000], stamp


def ingest_official(url, *, popular=False):
    """Fetch one lead from its publisher and queue it; returns status, reason, release id."""
    status, reason, release_id = 'rejected', None, None
    try:
        url = normalized_url(url)
        source_id = source_for(url)
        if not source_id:
            raise ValueError('source not in official article registry')
        with Session() as db:
            source = db.execute(text("SELECT * FROM technology_sources WHERE id=:id AND (enabled=1 OR adapter='lead')"), {'id': source_id}).mappings().first()
            duplicate = db.execute(text('SELECT id FROM technology_releases WHERE rtrim(canonical_url,\'/\')=:url LIMIT 1'), {'url': url.rstrip('/')}).scalar()
        if not source:
            raise ValueError('official source not enabled')
        if duplicate:
            return 'duplicate', None, duplicate
        response = fetch_html(url)
        if response.status_code != 200 or not response.body or source_for(response.final_url) != source_id:
            raise ValueError('official article unavailable or redirected outside publisher')
        final_url = normalized_url(response.final_url)
        title, excerpt, date = (extract_paper(response.body) if source_id == 'research-papers'
                                else extract_official(response.body, source_id))
        kind = classify(title)
        value = score(title, kind, date)
        entry = Entry(sha256(final_url.encode()).hexdigest()[:24], title, final_url, excerpt, date, kind,
                      max(value, 80) if popular else value)
        with Session.begin() as db:
            # A concurrent RSS poll may have already ingested this source URL.
            existing = db.execute(text('SELECT id FROM technology_releases WHERE rtrim(canonical_url,\'/\')=:url LIMIT 1'), {'url': final_url.rstrip('/')}).scalar()
            if existing:
                return 'duplicate', None, existing
            store_entries(db, dict(source), [entry], now())
            release_id = db.execute(text('SELECT id FROM technology_releases WHERE canonical_url=:url LIMIT 1'), {'url': final_url}).scalar()
            status = 'ingested' if release_id else 'duplicate'
    except Exception as error:
        reason = str(error)[:180] if isinstance(error, ValueError) else type(error).__name__
    return status, reason, release_id


def process_candidate(candidate_id):
    with Session.begin() as db:
        claimed = db.execute(text("UPDATE ai_discovery_candidates SET intake_status='processing',intake_updated_at=:stamp WHERE id=:id AND intake_status='pending'"), {'id': candidate_id, 'stamp': now()})
        if not claimed.rowcount:
            return 'already_claimed'
        url = db.execute(text('SELECT source_url FROM ai_discovery_candidates WHERE id=:id'), {'id': candidate_id}).scalar_one()
    status, reason, release_id = ingest_official(url)
    with Session.begin() as db:
        db.execute(text('UPDATE ai_discovery_candidates SET intake_status=:status,intake_reason=:reason,intake_updated_at=:stamp,matched_release_id=:release WHERE id=:id'), {'status': status, 'reason': reason, 'stamp': now(), 'release': release_id, 'id': candidate_id})
    return status


def process_pending(limit=30):
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(timespec='seconds')
    with Session.begin() as db:
        db.execute(text("UPDATE ai_discovery_candidates SET intake_status='pending' WHERE intake_status='processing' AND intake_updated_at<:cutoff"), {'cutoff': cutoff})
        ids = [r[0] for r in db.execute(text("SELECT id FROM ai_discovery_candidates WHERE intake_status='pending' ORDER BY created_at LIMIT :limit"), {'limit': limit})]
    return {ident: process_candidate(ident) for ident in ids}
