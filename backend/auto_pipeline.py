"""Low-cost intake decisions; a priority is not a severity assessment."""
from datetime import date
import re

from backend.publication_policy import EDITORIAL_NOISE, RISK_WORDS
from backend.ai_editorial import noteworthy_ai_update
from backend.content_quality import AI_LAB_SOURCES, low_value, promotional, worth_reading

DIRECT_SECURITY_SOURCES = frozenset({'nginx-security', 'apache-httpd-security',
    'aws-security', 'node-security', 'github-advisories', 'containerd-advisories',
    'docker-engine-advisories'})

# OpenAI's feed mixes in many business stories, so it must pass the normal rules.
FIRST_PARTY_AI = AI_LAB_SOURCES - {'openai-news'}
# Frequent small product notes: take only AI news and high-scoring releases.
BUSY_CHANGELOGS = frozenset({'vercel-changelog', 'supabase-blog'})


def intake_lane(*, score: int, kind: str, source_id: str, title: str,
                excerpt: str, published_at: str | None, today: date | None = None) -> tuple[str, str]:
    try:
        age = ((today or date.today()) - date.fromisoformat((published_at or '')[:10])).days
    except ValueError:
        return 'skip', 'missing source date'
    if age < 0 or age > 7:
        return 'skip', 'outside fresh processing window'
    risk = bool(RISK_WORDS.search(title + ' ' + excerpt[:500]))
    protected = kind in ('security', 'incident', 'deprecation') or source_id in DIRECT_SECURITY_SOURCES or risk
    if protected:
        return 'high', 'protected security, outage or breaking-change signal'
    if EDITORIAL_NOISE.search(title):
        return 'skip', 'editorial noise'
    if promotional(title) or low_value(title):
        return 'skip', 'customer story or low-value post'
    if noteworthy_ai_update(title, excerpt):
        return 'standard', 'developer AI launch, release or integration'
    if score >= 80:
        return 'high', 'score at least 80'
    if score >= 72 and kind == 'release':
        return 'standard', 'selected release scoring 72–79'
    if source_id in FIRST_PARTY_AI and len(excerpt.strip()) >= 200:
        return 'standard', 'AI lab announcement'
    if source_id not in BUSY_CHANGELOGS and worth_reading(title, excerpt):
        return 'standard', 'useful developer change'
    return 'skip', 'below automated processing threshold'


def stable_lead(title: str, excerpt: str) -> str:
    """Only use for routine updates: ignore changes after the first full sentence."""
    sentence = re.split(r'(?<=[.!?])\s+', excerpt.strip(), maxsplit=1)[0]
    return re.sub(r'\s+', ' ', (title.strip() + '\n' + sentence).casefold()).strip()


# Text that varies between fetches without the publisher changing the story.
VOLATILE = re.compile(r'(?:\b\w+_block\s+)?<ListValue: \[.*?\]>|<ListValue:.*\Z|\b0x[0-9a-f]{6,}\b'
                      r'|\(opens in a new window\)|[\u200b-\u200d\u2060\ufeff]', re.I | re.S)
EXCERPT_LIMIT = 4000


def same_story_text(old: str, new: str) -> bool:
    """Compare stored source text, ignoring fetch noise; punctuation still counts.

    Version bounds such as "<" and "<=" are material, so only whitespace, case
    and known noise are normalized.
    """
    a, b = (re.sub(r'\s+', ' ', VOLATILE.sub(' ', value).casefold()).strip() for value in (old, new))
    if a == b:
        return True
    # Noise removed ahead of the excerpt cut-off only shifts where it falls.
    if min(len(old), len(new)) < EXCERPT_LIMIT - 20:
        return False
    shared = min(len(a), len(b))
    return shared >= EXCERPT_LIMIT // 2 and a[:shared] == b[:shared]
