"""Deterministic signals for developer-focused AI updates, not factual verification."""
import re
from datetime import date
from backend.content_quality import ai_launch, bare_version, incomplete_card, lab_announcement, low_value, promotional
from backend.feed_selection import attention, diverse_order, freshness, importance, package_advisory

AI_SUBJECT = re.compile(r'\b(?:artificial intelligence|AI|LLMs?|large language models?|machine learning|generative AI|model context protocol|(?:coding|autonomous) agents?|agent skills?|MCP|OpenShell|Claude|Anthropic|OpenAI|ChatGPT|GPT(?:-\w+)?|Gemini|Copilot|Cursor|Codex|Antigravity|Fable|Mythos|Sonnet|Opus|DeepMind|Llama|Mistral|Devstral|Codestral|Qwen\d*|DeepSeek|Grok|Kimi|GLM|Gemma|Nemotron|Muse Spark|Hugging Face|PyTorch|vLLM|Ollama|Foundry)\b', re.I)
DEVELOPER = re.compile(r'\b(?:model|models|API|SDK|developer\w*|engineer\w*|code|coding|programming|agent\w*|server|tool\w*|runtime|inference|embedding\w*|integration|platform|security|vulnerab\w*|CVE-\d+|release\w*|launch\w*|introduc\w*|available|availability|preview|deploy\w*|service degraded|outage|incident|version|v?\d+\.\d+(?:\.\d+)?)\b', re.I)
CHANGE = re.compile(r'\b(?:introduc\w*|launch\w*|announc\w*|releas\w*|available|availability|general availability|generally available|public preview|supports?|integration|deprecat\w*|security|vulnerab\w*|CVE-\d+|v?\d+\.\d+(?:\.\d+)?)\b', re.I)
NOISE = re.compile(r'\b(?:webinar|newsletter|podcast|conference|awards?|gartner|leader quadrant|hiring|careers?|research fellowship|sponsorship|giveaway|gift guide)\b', re.I)


def developer_ai_relevant(title: str, summary: str = '', technology: str = '') -> bool:
    subject = title
    if NOISE.search(title):
        return False
    # AI context must be central to the title or product, not an incidental
    # company credit buried in a security advisory or long summary.
    named_ai = AI_SUBJECT.search(subject)
    model_with_context = re.search(r'\bmodels?\b', title, re.I) and AI_SUBJECT.search(summary[:300])
    return bool((named_ai or model_with_context) and DEVELOPER.search(title + ' ' + summary[:300]))


def noteworthy_ai_update(title: str, excerpt: str = '', technology: str = '') -> bool:
    return developer_ai_relevant(title, excerpt, technology) and bool(CHANGE.search(title))


def ai_editorial_value(item: dict) -> int:
    title = item.get('title', '')
    value = 25 if CHANGE.search(title) else 0
    if re.search(r'\b(?:model|API|SDK|MCP|coding|developer|agent|inference|security|vulnerab\w*)\b', title, re.I):
        value += 15
    if ai_launch(item):
        value += 60
    elif lab_announcement(item):
        value += 20
    if incomplete_card(item) or bare_version(title):
        value -= 25
    if item.get('type') == 'security' and item.get('source_id') == 'github-advisories':
        value -= 20
    return value + attention(item)


def period_ai(items: list[dict], period: str, today: date | None = None, *, extended: bool = True) -> list[dict]:
    """Rank published AI updates within the chosen UTC-date window."""
    today = today or date.today()
    days = {'latest': 3, 'week': 7, 'month': 30}[period]
    outer_days = ({'latest': 7, 'week': 14, 'month': 90}[period] if extended else days)
    fresh, older = [], []
    for item in items:
        if promotional(item.get('title', '')) or low_value(item.get('title', '')):
            continue
        try:
            age = (today - date.fromisoformat(item.get('published_at', '')[:10])).days
        except (TypeError, ValueError):
            continue
        if 0 <= age < outer_days:
            (fresh if age < days else older).append(item)
    def rank(item):
        return ai_editorial_value(item) + freshness(item, today) + importance(item) // 8
    ordered = diverse_order(fresh, rank) + [dict(item, latest_fallback=True) for item in diverse_order(older, rank)]
    limit = 30 if extended else 10
    selected, overflow = [], []
    packages = 0
    for item in ordered:
        packages += package_advisory(item)
        (overflow if package_advisory(item) and packages > max(1, limit // 10) else selected).append(item)
    return (selected + overflow)[:limit]
