"""Editorial quality and length budget for one complete briefing card.

Short source excerpts remain drafts; editors add facts only after checking the source.
"""

import os
import re

FIELD_LIMITS = {
    'title': 55,
    'summary': 510,
    'why_it_matters': 110,
    'next_action': 95,
}
MIN_SUMMARY = 130
MIN_SUMMARY_WORDS = 35
MAX_TITLE_WORDS = 9
TOTAL_LIMIT = 760


def summary_word_count(value: str) -> int:
    """Count whitespace-separated words, keeping package names and versions intact."""
    return len(value.split())


def enforce_summary_word_minimum() -> bool:
    """Leave the gate off during the shadow rollout; enable explicitly after review."""
    return os.getenv('EDITORIAL_ENFORCE_MIN_WORDS') == '1'


def validate_briefing_copy(item: dict, *, allow_short_sample: bool = False) -> list[str]:
    errors = []
    for field, limit in FIELD_LIMITS.items():
        value = item.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f'{field} required')
            continue
        if len(value) > limit:
            errors.append(f'{field} exceeds {limit} characters')
        if field == 'title' and enforce_summary_word_minimum() and not allow_short_sample:
            if summary_word_count(value) > MAX_TITLE_WORDS:
                errors.append(f'title exceeds {MAX_TITLE_WORDS} words')
            if value.rstrip().endswith(('…', '...')):
                errors.append('title must be complete')
        if field == 'summary' and len(value) < MIN_SUMMARY and not allow_short_sample:
            errors.append(f'summary needs at least {MIN_SUMMARY} source-backed characters')
        if (field == 'summary' and enforce_summary_word_minimum()
                and summary_word_count(value) < MIN_SUMMARY_WORDS and not allow_short_sample):
            errors.append(f'summary needs at least {MIN_SUMMARY_WORDS} source-backed words')
        if value != value.strip() or '\n' in value:
            errors.append(f'{field} must be a single trimmed line')

    if isinstance(item.get('why_it_matters'), str) and re.fullmatch(
            r'Official .+ update; review its relevance to your work\.', item['why_it_matters']):
        errors.append('why_it_matters needs a specific implication')
    if item.get('next_action') == 'Read the official source for details.':
        errors.append('next_action needs a concrete check')

    if all(isinstance(item.get(field), str) for field in FIELD_LIMITS):
        total = sum(len(item[field]) for field in FIELD_LIMITS)
        if total > TOTAL_LIMIT:
            errors.append(f'briefing copy exceeds {TOTAL_LIMIT} characters total')
    return errors


SECTION_LABELS = r'(?:Summary|Impact|Details?|Description|Overview|Background|Vulnerability Details?)'


def plain_text(value: str | None) -> str | None:
    """Card text without Markdown symbols, for display only.

    Stored copy keeps the publisher's exact text, which the evidence checks
    compare against. Version bounds such as "> 1.2" and names such as
    __init__ or *args are content, so only unambiguous markup is removed.
    """
    if not value or not re.search(r'[`#\[]|\*\*', value):
        return value
    # Code is set aside first: symbols inside it belong to the code.
    code: list[str] = []
    def keep(match):
        code.append(match.group(2).strip())
        return f'\0{len(code) - 1}\0'
    result = re.sub(r'(`+)([^`]+)\1', keep, value)
    result = re.sub(rf'(?:^|(?<=\s))#{{1,6}}\s+{SECTION_LABELS}:?(?=\s+[A-Z\0*])', '', result)
    result = re.sub(r'(?:^|(?<=\s))#{1,6}\s+(?=[A-Za-z\0*])', '', result)
    result = re.sub(r'(?:^|(?<=\s))>\s+(?=\*\*|\[!)', '', result)
    result = re.sub(r'\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]', '', result)
    result = re.sub(r'!?\[([^\]]+)\]\(https?://[^)\s]+\)', r'\1', result)
    result = re.sub(r'\*\*(?=\S)(.+?)(?<=\S)\*\*', r'\1', result)
    result = re.sub(r'\0(\d+)\0', lambda match: code[int(match.group(1))], result)
    return re.sub(r'\s+', ' ', result).strip()
