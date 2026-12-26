"""Deterministic selection for the four briefing sections.

Only reviewed, published items enter here. Importance is inferred from the
publisher-backed briefing copy, never from fabricated view or popularity counts.
"""

import re
from collections import Counter
from datetime import date


ROLE_TOPICS = {
    'Software engineer': {'Backend & APIs', 'Frontend & Web', 'CI/CD & Developer tools', 'Security'},
    'Platform engineer': {'Cloud infrastructure', 'Kubernetes & containers', 'CI/CD & Developer tools', 'Reliability & observability', 'Security'},
    'DevOps / cloud / SRE': {'Cloud infrastructure', 'Kubernetes & containers', 'CI/CD & Developer tools', 'Reliability & observability', 'Security'},
    'DevOps / cloud engineer': {'Cloud infrastructure', 'Kubernetes & containers', 'CI/CD & Developer tools', 'Reliability & observability', 'Security'},
    'SRE': {'Reliability & observability', 'Cloud infrastructure', 'Kubernetes & containers', 'Security'},
    'Product manager': {'AI models & APIs', 'Architecture & strategy', 'Security', 'Frontend & Web'},
    'Engineering leader': {'Architecture & strategy', 'Security', 'AI models & APIs', 'Cloud infrastructure', 'CI/CD & Developer tools'},
}

SECURITY = re.compile(r'\b(?:security (?:release|advisory|update|fix)|critical vulnerabilit(?:y|ies)|cve-\d+|remote code execution|compromis(?:e|ed)|out-of-band security)\b', re.I)
BREAKING = re.compile(r'\b(?:breaking change|deprecat\w*|discontinu\w*|end.of.support|end.of.life|blocked by default|remov(?:e|ed|al)\s+apis?)\b', re.I)
MAJOR_TITLE = re.compile(r'\b(?:general availability|generally available|major release|stable release|reaches? ga|launch(?:ed|es)?|now available)\b', re.I)
MAJOR_BODY = re.compile(r'\b(?:general availability|generally available|reaches? ga)\b', re.I)
BARE_RELEASE_TITLE = re.compile(r'v?\d+(?:\.\d+){1,3}(?::\s*(?:version|stable|longterm|mainline))?', re.I)


def metadata_only_release(item: dict) -> bool:
    """Do not confuse a download listing with a source-backed news summary."""
    if item.get('type') != 'release':
        return False
    if BARE_RELEASE_TITLE.fullmatch(item.get('title', '').strip()):
        return True
    summary = item.get('summary', '')
    if re.search(r'https?://\S+', summary, re.I):
        without_links = re.sub(r'https?://\S+', ' ', summary, flags=re.I)
        without_labels = re.sub(r'\b(?:downloads?|release|notes?|source|changelog|patch|signature|version)\b',
                                ' ', without_links, flags=re.I)
        if not re.search(r'[a-z]{3,}', without_labels, re.I):
            return True
    return bool(item.get('source_id') == 'linux-releases'
                and re.search(r'\bVersion:\s*\d', summary, re.I)
                and re.search(r'\bChangeLog:\s*ChangeLog-', summary, re.I))


def freshness(item: dict, today: date) -> int:
    try:
        age = max(0, (today - date.fromisoformat(item['published_at'][:10])).days)
    except (KeyError, TypeError, ValueError):
        return 0
    return 12 if age <= 2 else 8 if age <= 7 else 4 if age <= 14 else 0 if age <= 30 else -12


def recent_for_trending(item: dict, today: date) -> bool:
    if item.get('fictional'):
        return True  # Recorded offline examples do not represent live recency.
    if (item.get('intelligence') or {}).get('rule_version') == 'official-status-v1':
        return True  # Still-active incidents are withdrawn when the provider resolves them.
    try:
        return (today - date.fromisoformat(item['published_at'][:10])).days <= 30
    except (KeyError, TypeError, ValueError):
        return False


def diverse_order(items: list[dict], value, *, technology_penalty: int = 9) -> list[dict]:
    """Keep strong stories first while avoiding a run from one vendor or topic."""
    remaining = list(items)
    ordered = []
    technologies: Counter[str] = Counter()
    topics: Counter[str] = Counter()
    while remaining:
        best = max(range(len(remaining)), key=lambda index: (
            value(remaining[index]) - technology_penalty * technologies[remaining[index]['technology']]
            - 3 * topics[remaining[index]['topic']],
            remaining[index].get('published_at') or '',
            -index,
        ))
        item = remaining.pop(best)
        ordered.append(item)
        technologies[item['technology']] += 1
        topics[item['topic']] += 1
    return ordered


def personal_feed(items: list[dict], preferences, today: date | None = None,
                  include_all: bool = False) -> list[dict]:
    """Rank the default interests, or rank all candidates for a temporary view filter."""
    today = today or date.today()
    follows = set(preferences.follows)
    topics = set(preferences.topics)
    if include_all:
        selected = items
    elif follows or topics:
        selected = [item for item in items if item['technology'] in follows or item['topic'] in topics
                    or ('AI models' in follows and item['topic'] == 'AI models & APIs')]
    else:
        role_topics = set().union(*(ROLE_TOPICS.get(role, set()) for role in preferences.roles))
        selected = [item for item in items if item['topic'] in role_topics] if role_topics else items

    def value(item):
        return ((item.get('score') or 0) // 3 + freshness(item, today)
                + (38 if item['technology'] in follows else 0)
                + (26 if item['topic'] in topics else 0))

    return diverse_order(selected, value)


def importance(item: dict) -> int:
    """110 breaking, 85 high, 70/65 notable, 0 routine or unproven.

    A keyword alone cannot establish a widespread incident or active exploit.
    """
    intelligence = item.get('intelligence') or {}
    if intelligence.get('rule_version') == 'official-status-v1':
        return {'critical': 85, 'high': 85}.get(intelligence.get('severity'), 0)
    if intelligence.get('rule_version') == 'official-status-v2':
        return {'high': 85, 'medium': 70}.get(intelligence.get('severity'), 0)
    if intelligence.get('rule_version') == 'editorial-evidence-v1':
        return {'critical': 110, 'high': 85, 'medium': 70}.get(intelligence.get('severity'), 0)
    if intelligence.get('rule_version') in ('ai-evidence-v1', 'ai-evidence-v2') and 'severity' in intelligence:
        if intelligence.get('confidence') == 'low':
            return 0
        if intelligence['severity'] == 'critical':
            # Consequential AI briefs only reach publication through the
            # source-backed second check. Preserve this guard for older data.
            return 110 if (intelligence.get('verification') or {}).get('supported') else 85
        return {'high': 85, 'medium': 70, 'low': 0,
                'unknown': 0}.get(intelligence['severity'], 0)
    text = f"{item['title']} {item['summary']}"
    if item.get('source_id') == 'github-advisories' or SECURITY.search(text):
        return 85
    if item['type'] == 'deprecation' or BREAKING.search(text):
        return 85
    if MAJOR_TITLE.search(item['title']) or MAJOR_BODY.search(item['summary']):
        return 70
    if item['type'] == 'release' and (item.get('score') or 0) >= 70:
        return 65
    return 0


# Curated broad-use categories, not measurements of installations or users.
BROAD_TECHNOLOGIES = frozenset({
    'NGINX', 'Apache HTTP Server', 'OpenSSL', 'Linux', 'Python', 'PHP', 'Java',
    'Node.js', 'JavaScript', 'TypeScript', 'Kubernetes', 'Docker', 'containerd',
    'AWS', 'Google Cloud', 'Azure', 'Cloudflare', 'GitHub', 'PostgreSQL',
    'MySQL', 'Redis', 'OpenAI', 'Anthropic', 'React', '.NET', 'Go',
})


def editorial_score(item: dict, today: date | None = None) -> int:
    """Version 1 of a reproducible 100-point score for published stories.

    AI signals are source-based assessments, never evidence of exploitation or
    actual adoption. Older published stories retain conservative fallbacks.
    """
    analysis = item.get('intelligence') or {}
    override = analysis.get('ranking_override') or {}
    if analysis.get('rule_version') == 'editorial-evidence-v1':
        try:
            if (today or date.today()) <= date.fromisoformat(override.get('until', '')) and type(override.get('score')) is int and 0 <= override['score'] <= 100 and override.get('reason'):
                return override['score']
        except (TypeError, ValueError):
            pass
    tier = importance(item)
    impact = {110: 35, 85: 27, 70: 20, 65: 16}.get(tier, 0)
    technology = item.get('technology', '')
    # Global package advisories are mapped by ecosystem (for example, a Go
    # library is not necessarily a Go runtime vulnerability).
    ecosystem_only = item.get('source_id') == 'github-advisories' and not re.search(
        r'(?<!\w)' + re.escape(technology) + r'(?!\w)', item.get('title', ''), re.I)
    if ecosystem_only:
        # An advisory for a package in an ecosystem is not a runtime-wide issue.
        impact = min(impact, 12)
    breadth = 3 if ecosystem_only else 25 if technology in BROAD_TECHNOLOGIES else 12
    # A maintenance changelog describes individual subsystems; Linux's broad
    # use alone does not establish that each patch affects all Linux users.
    if item.get('source_id') == 'linux-releases' and item.get('type') == 'release' and tier < 85:
        breadth = min(breadth, 10)
    urgency = {'high': 15, 'medium': 9, 'low': 3, 'unknown': 0}.get(analysis.get('urgency'), 0)
    change = {'high': 10, 'medium': 6, 'low': 2, 'unknown': 0}.get(analysis.get('change_significance'), 0)
    verified = (analysis.get('verification') or {}).get('supported') is True
    rule = analysis.get('rule_version')
    evidence = 15 if verified or rule in ('official-status-v1', 'official-status-v2', 'editorial-evidence-v1') else 10 if analysis.get('evidence_quote') else 5
    return impact + breadth + urgency + evidence + change


def period_trending(items: list[dict], period: str, today: date | None = None, *, extended: bool = True) -> list[dict]:
    """Rank a rolling UTC-date window; only published input belongs here."""
    today = today or date.today()
    days = {'latest': 3, 'week': 7, 'month': 30}[period]
    candidates = []
    for item in items:
        tier = importance(item)
        if tier < 65:
            continue
        # Bare version labels have no intelligible change for a top-news card.
        if metadata_only_release(item):
            continue
        # Pre-release builds are not top news solely because they are releases.
        if item.get('type') == 'release' and tier < 85 and re.search(r'(?i)(?:^|[.\s_-])(?:rc|alpha|beta|preview)(?:[.\s_-]|\d|$)', item.get('title', '')):
            continue
        try:
            age = (today - date.fromisoformat(item['published_at'][:10])).days
        except (KeyError, TypeError, ValueError):
            continue
        # Fill sparse periods using older significant stories, with dates shown.
        outer_days = (90 if period == 'month' else 14 if period == 'week' else 7) if extended else (7 if period == 'latest' else days)
        if 0 <= age < outer_days:
            candidates.append((item, age))
    def ranking(pair):
        item, age = pair
        return (editorial_score(item, today) + (max(0, 6 - 2 * age) if period == 'latest' else 0),
                item.get('published_at') or '', item.get('id') or '')
    # Honour each chosen period first; only fill a shortage with older stories.
    fresh = sorted((x for x in candidates if x[1] < days), key=ranking, reverse=True)
    older = sorted((x for x in candidates if x[1] >= days), key=ranking, reverse=True)
    if period == 'latest':
        older = [(item, (today - date.fromisoformat(item['published_at'][:10])).days)
                 for item in diverse_order([item for item, _ in older], lambda item: editorial_score(item, today),
                                           technology_penalty=18)]
    candidates = fresh + older
    selected, seen_cves, seen_titles = [], set(), set()
    for item, age in candidates:
        if len(selected) >= (30 if extended else 10):
            break
        if period == 'latest' and age >= days and item.get('source_id') == 'github-advisories' and editorial_score(item, today) < 70:
            continue
        title_key = re.sub(r'[^a-z0-9]+', ' ', item.get('title', '').casefold()).strip()
        if title_key and title_key in seen_titles:
            continue
        identifiers = {(item.get('technology'), cve.upper()) for cve in re.findall(
            r'\bCVE-\d{4}-\d{4,}\b', item.get('title', '') + ' ' + item.get('summary', ''), re.I)}
        if identifiers & seen_cves:
            seen_cves.update(identifiers)
            continue
        selected.append({**item, 'latest_fallback': True} if age >= days else item)
        seen_cves.update(identifiers)
        if title_key:
            seen_titles.add(title_key)
    return selected


def trending_feed(items: list[dict], signals: list[str] | None = None, today: date | None = None) -> list[dict]:
    today = today or date.today()
    signals = set(signals or [])
    candidates = [item for item in items if importance(item) >= 65 and recent_for_trending(item, today)
                  and not metadata_only_release(item)]

    def value(item):
        tier = importance(item)
        bonus = (8 if 'Security' in signals and tier in (110, 85) and item.get('type') == 'security' else 0)
        bonus += 8 if 'Breaking changes' in signals and tier == 85 else 0
        bonus += 5 if 'Major releases' in signals and tier in (65, 70) else 0
        return tier + (item.get('score') or 0) // 5 + freshness(item, today) + bonus

    # Diversity is useful within a severity tier, but must never bury a critical
    # advisory or confirmed major incident beneath a less consequential story.
    ordered = []
    for tier in (110, 85, 70, 65):
        ordered.extend(diverse_order([item for item in candidates if importance(item) == tier], value))
    return ordered


def breaking_attention(items: list[dict], today: date | None = None) -> list[dict]:
    """Only recent, published, non-fictional top-tier stories need persistence."""
    today = today or date.today()
    selected = []
    for item in items:
        if item.get('fictional') or importance(item) != 110:
            continue
        try:
            age = (today - date.fromisoformat(item['published_at'][:10])).days
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= age <= 3:
            selected.append(item)
    return diverse_order(selected, lambda item: importance(item) + freshness(item, today))
