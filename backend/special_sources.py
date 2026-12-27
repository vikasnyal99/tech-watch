"""Official sources that need article extraction or structured JSON parsing."""
import json
import re
from datetime import date, datetime
from hashlib import sha256
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import feedparser

from backend.rss_source import Entry, canonical_url, clean, classify, score


TECH_BY_ECOSYSTEM = {
    'npm': 'Node.js', 'pip': 'Python', 'maven': 'Java', 'composer': 'PHP',
    'go': 'Go', 'rust': 'Rust', 'rubygems': 'Ruby', 'nuget': '.NET',
    'swift': 'Swift', 'actions': 'GitHub',
}


def parse_apache_security(html: str, limit: int = 200) -> list[Entry]:
    """Extract individual Apache HTTP Server advisories, retaining only explicit release dates."""
    soup = BeautifulSoup(html, 'html.parser')
    items = []
    for heading in soup.select('dt > h3[id^="CVE-"]'):
        cve = heading.get('id', '')
        detail = heading.parent.find_next_sibling('dd')
        name = heading.find('name')
        if not re.fullmatch(r'CVE-\d{4}-\d{4,}', cve) or not detail or not name:
            continue
        dates = []
        for row in detail.select('tr'):
            label, value = row.select_one('.cve-header'), row.select_one('.cve-value')
            if not label or not value or not re.search(r'\breleased\b', label.get_text(' ', strip=True), re.I):
                continue
            date = value.get_text(' ', strip=True)
            try:
                if re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
                    dates.append(datetime.fromisoformat(date).date().isoformat())
            except ValueError:
                pass
        published = max(dates) if dates else None
        title = f"Apache HTTP Server {cve}: {clean(name.get_text(' ', strip=True))}"
        url = f'https://httpd.apache.org/security/vulnerabilities_24.html#{cve}'
        items.append(Entry(cve, title[:500], url, clean(str(detail))[:4000], published,
                           'security', score(title, 'security', published), 'Apache HTTP Server'))
    if not items:
        raise ValueError('Apache security page has no recognizable CVE advisories')
    items.sort(key=lambda entry: entry.published_at or '', reverse=True)
    return items[:limit]


def parse_nginx_security_news(html: str, limit: int = 12) -> list[Entry]:
    """Extract dated, CVE-bearing notices from nginx's official news page."""
    soup = BeautifulSoup(html, 'html.parser')
    entries = []
    seen = set()
    for row in soup.select('tr'):
        date_cell = row.select_one('td.date')
        content = row.find_all('td')
        if date_cell is None or len(content) < 2:
            continue
        date = date_cell.get_text(' ', strip=True)
        anchor = date_cell.find('a', attrs={'name': date})
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not anchor or date in seen:
            continue
        try:
            datetime.fromisoformat(date)
        except ValueError:
            continue
        excerpt = clean(str(content[-1]))
        if not re.search(r'\bCVE-\d{4}-\d{4,}\b', excerpt, re.I):
            continue
        versions = list(dict.fromkeys(re.findall(r'\bnginx-(\d+(?:\.\d+)+)\b', excerpt, re.I)))
        title = ('NGINX security update: ' + ' and '.join(versions[:2])) if versions else f'NGINX security update: {date}'
        url = canonical_url(f'https://nginx.org/news.html#{date}', 'https://nginx.org/news.html')
        entries.append(Entry(date, title[:500], url, excerpt[:4000], date, 'security',
                             score(title, 'security', date), 'NGINX'))
        seen.add(date)
        if len(entries) >= limit:
            break
    if not entries:
        raise ValueError('NGINX news page has no dated security notices')
    return entries


MONTH_DAY = re.compile(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2})(?:, (20\d\d))?\b')


def written_date(value: str) -> str | None:
    match = MONTH_DAY.search(value)
    if not match or not match.group(3):
        return None
    try:
        return datetime.strptime(' '.join(match.groups()), '%b %d %Y').date().isoformat()
    except ValueError:
        return None


def parse_anthropic_news(html: str, limit: int = 12) -> list[Entry]:
    """Newsroom stories; major launches live at the site root, not under /news/."""
    soup = BeautifulSoup(html, 'html.parser')
    found: dict[str, dict] = {}
    for link in soup.select('a[href^="/"]'):
        heading = link.find(['h2', 'h3'])
        if not heading:
            continue
        title = clean(heading.get_text(' ', strip=True))
        if not re.search(r'\b(?:claude|model|models|api|developer|agent|agents|tool|tools|research|security|safety|ai|cryptography|mcp)\b', title, re.I):
            continue
        url = canonical_url(urljoin('https://www.anthropic.com', link['href']),
                            'https://www.anthropic.com/news')
        if not url:
            continue
        # The date sits beside the link, inside the same small block.
        published = None
        for parent in list(link.parents)[:3]:
            if len({a['href'] for a in parent.select('a[href]') if a.find(['h2', 'h3'])}) > 1:
                break
            published = written_date(parent.get_text(' ', strip=True))
            if published:
                break
        entry = found.setdefault(url, {'title': title, 'published': None})
        entry['published'] = entry['published'] or published
    items = []
    for url, entry in list(found.items())[:limit]:
        title, published = entry['title'], entry['published']
        items.append(Entry(sha256(url.encode()).hexdigest()[:24], title[:500], url, '', published,
                           classify(title), score(title, classify(title), published)))
    if not items:
        raise ValueError('Anthropic newsroom has no matching article links')
    return items


def _section_text(heading, stops) -> str:
    parts = []
    for element in heading.find_all_next(['p', 'li', 'h2', 'h3']):
        if element.name in stops:
            break
        if element.find_parent('li') is None or element.name == 'li':
            value = clean(element.get_text(' ', strip=True)).replace('\u200b', '').strip()
            if value and value not in parts:
                parts.append(value)
    return ' '.join(parts)[:4000]


def _changelog_entry(page: str, vendor: str, heading, published: str, text: str) -> Entry | None:
    title = clean(heading.get_text(' ', strip=True)).replace('\u200b', '').strip()
    if not title or len(text) < 60:
        return None
    if vendor.casefold() not in title.casefold():
        title = f'{vendor}: {title}'
    url = f"{page}#{heading.get('id') or published}"
    kind = 'deprecation' if re.search(r'\b(?:end of life|retired|deprecat\w*)\b', title, re.I) else classify(title)
    return Entry(sha256(url.encode()).hexdigest()[:24], title[:500], url, text, published, kind,
                 score(title, kind, published))


def parse_deepseek_updates(html: str, limit: int = 6) -> list[Entry]:
    body = BeautifulSoup(html, 'html.parser').find(['article', 'main'])
    entries, published = [], None
    for heading in body.find_all(['h2', 'h3']) if body else []:
        if heading.name == 'h2':
            match = re.search(r'\b(20\d\d-\d\d-\d\d)\b', heading.get_text(' ', strip=True))
            published = match.group(1) if match else None
        elif published:
            entry = _changelog_entry('https://api-docs.deepseek.com/updates/', 'DeepSeek', heading, published,
                                     _section_text(heading, {'h2', 'h3'}))
            if entry:
                entries.append(entry)
        if len(entries) >= limit:
            break
    if not entries:
        raise ValueError('DeepSeek change log has no dated updates')
    return entries


def parse_xai_release_notes(html: str, limit: int = 8, today: date | None = None) -> list[Entry]:
    """Entries show month and day only, newest first, so the year is inferred."""
    today = today or date.today()
    body = BeautifulSoup(html, 'html.parser').find(['article', 'main'])
    entries, previous = [], today
    for heading in body.find_all('h3') if body else []:
        label = heading.find_previous(string=lambda value: bool(value and re.fullmatch(MONTH_DAY.pattern, value.strip())))
        match = MONTH_DAY.fullmatch(label.strip()) if label else None
        if not match:
            continue
        try:
            day = datetime.strptime(f'{match.group(1)} {match.group(2)} {previous.year}', '%b %d %Y').date()
            if day > previous:
                day = day.replace(year=day.year - 1)
        except ValueError:
            continue
        previous = day
        entry = _changelog_entry('https://docs.x.ai/developers/release-notes', 'xAI', heading, day.isoformat(),
                                 # The page breaks names such as grok-4.7 into separate text runs.
                                 re.sub(r'(?<=\d)\. (?=\d)|(?<=\w_) (?=\w)', lambda m: m.group(0).strip(),
                                        _section_text(heading, {'h2', 'h3'})))
        if entry:
            entries.append(entry)
        if len(entries) >= limit:
            break
    if not entries:
        raise ValueError('xAI release notes have no dated entries')
    return entries


def article_excerpt(html: str, source_id: str) -> tuple[str, str | None]:
    soup = BeautifulSoup(html, 'html.parser')
    article, main = soup.find('article'), soup.find('main')
    if source_id.startswith('anthropic-') or source_id in {'ollama-blog', 'supabase-blog', 'meta-engineering'}:
        body = article
    elif source_id == 'google-developers':
        body = main or soup.body  # This site has neither landmark.
    else:
        body = main or article if source_id in {'claude-articles', 'deno-blog', 'nvidia-developer', 'pytorch-blog', 'foundry-blog'} else main
    if body is None:
        raise ValueError('article body missing')
    heading = body.find('h1')
    heading_text = heading.get_text(' ', strip=True) if heading else ''
    # Anthropic's launch pages carry their date only in a <time> beside the heading.
    published = re.search(r'"datePublished":\s*"(20\d\d-\d\d-\d\d)', html)
    stamped = published.group(1) if published else None
    if source_id.startswith('anthropic-'):
        tag = soup.find('time', datetime=re.compile(r'^20\d\d-\d\d-\d\d'))
        stamped = tag['datetime'][:10] if tag else stamped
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
    if source_id == 'kubernetes-blog':
        match = re.search(r'\(([A-Za-z][A-Za-z0-9_-]{3,})\)', heading_text)
        if match and match.group(1).casefold() not in {'alpha', 'beta', 'stable', 'preview'}:
            anchor = match.group(1).casefold()
            first_relevant = next((i for i, part in enumerate(parts) if anchor in part.casefold()), None)
            if first_relevant is not None:
                parts = parts[first_relevant:]
                sentences = re.split(r'(?<=[.!?])\s+', parts[0])
                first_sentence = next((i for i, sentence in enumerate(sentences) if anchor in sentence.casefold()), 0)
                parts[0] = ' '.join(sentences[first_sentence:])
    excerpt = ' '.join(parts)[:4000]
    if len(excerpt) < 80:
        raise ValueError('article has too little source text')
    date = None
    meta = soup.find('meta', attrs={'property': 'article:published_time'})
    if meta and meta.get('content'):
        try:
            date = datetime.fromisoformat(meta['content'].replace('Z', '+00:00')).date().isoformat()
        except ValueError:
            pass
    return excerpt, date or stamped


def parse_github_advisories(raw: str, limit: int = 12, technology_override: str | None = None) -> list[Entry]:
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError('GitHub advisories response is not a list')
    items = []
    for advisory in data:
        if advisory.get('withdrawn_at') or advisory.get('severity') not in ('high', 'critical'):
            continue
        url = canonical_url(advisory.get('html_url', ''), 'https://github.com/advisories', {'github.com'})
        title = clean(advisory.get('summary', ''))
        if not url or not title:
            continue
        vulnerabilities = advisory.get('vulnerabilities') or []
        first = next((v for v in vulnerabilities if isinstance(v, dict) and v.get('package')), {})
        package = first.get('package') or {}
        technology = technology_override or TECH_BY_ECOSYSTEM.get(package.get('ecosystem'), 'Security advisories')
        details = []
        if package.get('name'):
            details.append(f"Package: {package['name']} ({package.get('ecosystem', 'unknown')}).")
        if first.get('vulnerable_version_range'):
            details.append(f"Affected versions: {first['vulnerable_version_range']}.")
        if first.get('first_patched_version'):
            patched = first['first_patched_version']
            if isinstance(patched, dict):
                patched = patched.get('identifier')
            if patched:
                details.append(f"First patched version: {patched}.")
        description = clean(advisory.get('description', ''))
        excerpt = f"{title}. {' '.join(details)} {description}".strip()[:4000]
        published = advisory.get('published_at')
        try:
            published = datetime.fromisoformat(published.replace('Z', '+00:00')).date().isoformat() if published else None
        except ValueError:
            published = None
        key = advisory.get('ghsa_id') or sha256(url.encode()).hexdigest()[:24]
        items.append(Entry(key, title[:500], url, excerpt, published, 'security',
                           95 if advisory['severity'] == 'critical' else 88, technology))
        if len(items) >= limit:
            break
    return items


def parse_kernel_releases(xml: str, limit: int = 8) -> list[Entry]:
    """Use distinct official changelogs; kernel.org feed items all link to its homepage."""
    entries = []
    for item in feedparser.parse(xml).entries:
        summary = item.get('summary', '')
        link = next((a for a in BeautifulSoup(summary, 'html.parser').select('a[href]')
                     if a.get_text(' ', strip=True).casefold().startswith('changelog-')), None)
        url = canonical_url(link['href'], 'https://cdn.kernel.org/', {'cdn.kernel.org'}) if link else None
        if not url:
            continue
        title = clean(item.get('title', ''))
        match_title = re.fullmatch(r'(\d+(?:\.\d+){2,3}):\s*(stable|longterm|mainline)', title, re.I)
        if not match_title:
            continue
        title = f"Linux {match_title.group(1)} {match_title.group(2).lower()} update"
        excerpt = clean(summary)
        if not title or not excerpt:
            continue
        date = None
        match = re.search(r'Released:\s*(\d{4}-\d{2}-\d{2})', excerpt)
        if match:
            date = match.group(1)
        entries.append(Entry(sha256(url.encode()).hexdigest()[:24], title[:500], url,
                             excerpt[:4000], date, 'release', score(title, 'release', date)))
        if len(entries) >= limit:
            break
    if not entries:
        raise ValueError('kernel feed has no official changelog links')
    return entries


def kernel_changelog_excerpt(raw: str) -> str:
    """Retain actual commit descriptions as examples, not a release-wide assessment."""
    sections = re.split(r'(?m)^commit [0-9a-f]{40}\s*$', raw)
    selected = []
    for section in sections[1:]:
        lines = section.splitlines()
        content = [line.strip() for line in lines if line.startswith('    ') and line.strip()]
        if not content:
            continue
        subject = content[0]
        if re.fullmatch(r'Linux \d+(?:\.\d+){2,3}', subject, re.I):
            continue
        details = []
        for line in content[1:]:
            if re.match(r'(?i)^(?:signed-off-by|reviewed-by|tested-by|acked-by|reported-by|'
                        r'fixes|link|cc|commit|upstream commit|\[ upstream)', line):
                continue
            details.append(line)
        paragraph = re.sub(r'\s+', ' ', ' '.join(details)).strip()
        if len(subject) < 12 or len(paragraph) < 45:
            continue
        part = f'{subject}. {paragraph}'
        if sum(map(len, selected)) + len(part) > 3600:
            break
        selected.append(part)
        if len(selected) >= 4:
            break
    if not selected:
        raise ValueError('kernel changelog has no substantive commit descriptions')
    return 'Examples from the official changelog, not an exhaustive list: ' + ' '.join(selected)


def parse_kafka_blog(html: str, limit: int = 8) -> list[Entry]:
    soup = BeautifulSoup(html, 'html.parser')
    entries, seen = [], set()
    for link in soup.select('.td-blog-posts-list__body h5 a[href]'):
        title = clean(link.get_text(' ', strip=True))
        if 'release announcement' not in title.casefold():
            continue
        url = canonical_url(urljoin('https://kafka.apache.org', link['href']),
                            'https://kafka.apache.org/blog/')
        if not url or url in seen:
            continue
        date_match = re.search(r'/blog/(\d{4})/(\d{2})/(\d{2})/', url)
        published = '-'.join(date_match.groups()) if date_match else None
        entries.append(Entry(sha256(url.encode()).hexdigest()[:24], title[:500], url, '',
                             published, 'release', score(title, 'release', published)))
        seen.add(url)
        if len(entries) >= limit:
            break
    if not entries:
        raise ValueError('Kafka blog has no official release announcements')
    return entries


def parse_mysql_tags(xml: str, limit: int = 8) -> list[Entry]:
    """Source tags are discovery leads, not a claim that binaries are available."""
    entries = []
    for item in feedparser.parse(xml).entries:
        match = re.match(r'(mysql-\d[^:\s]*)', clean(item.get('title', '')))
        url = canonical_url(item.get('link', ''), 'https://github.com/mysql/mysql-server/tags.atom')
        if not match or not url:
            continue
        version = match.group(1).removeprefix('mysql-')
        excerpt = clean(item.get('summary', ''))
        if not excerpt:
            continue
        published = None
        if item.get('updated_parsed'):
            published = datetime(*item.updated_parsed[:3]).date().isoformat()
        title = f'MySQL {version} source tag'
        entries.append(Entry(sha256(url.encode()).hexdigest()[:24], title, url,
                             f'Official MySQL Server source tag {version}. Associated commit: {excerpt}'[:4000],
                             published, 'update', score(title, 'update', published)))
        if len(entries) >= limit:
            break
    if not entries:
        raise ValueError('MySQL tags feed has no server version tags')
    return entries
