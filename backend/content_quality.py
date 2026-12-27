"""Deterministic story-quality rules shared by intake and ranking.

These judge usefulness to developers, never whether a claim is true.
"""
import re

# Labs announcing their own work. A launch here is first-party news.
AI_LAB_SOURCES = frozenset({'openai-news', 'anthropic-news', 'anthropic-models', 'claude-articles',
                            'google-deepmind-blog', 'mistral-news', 'deepseek-updates', 'xai-release-notes'})
MODEL = (r'(?:GPT|Claude|Opus|Sonnet|Haiku|Fable|Mythos|Gemini|Gemma|Llama|Muse|Mistral|Devstral|Codestral|Magistral|'
         r'Qwen|DeepSeek|Grok|Kimi|GLM|Nemotron|Olmo|Phi|Codex|Sora|Veo)')
MODEL_VERSION = re.compile(rf'\b{MODEL}(?:[ -](?:[A-Z][\w]*[ -]){{0,2}}|(?=\d))v?\d+(?:\.\d+)*(?!D\b)', re.I)
LAUNCH = re.compile(r'\b(?:introduc\w*|announc\w*|launch\w*|releas\w*|unveil\w*|rolls? out|debuts?|'
                    r'(?:now|generally|is|are) available|meet)\b', re.I)
NOT_A_LAUNCH = re.compile(r'\b(?:partner\w*|deprecat\w*|retir\w*|end.of.life|safety cases?|joint statement|office|'
                          r'system card|risk report)\b', re.I)

# A named customer using a product is promotion unless it reports a technical finding.
_CUSTOMER = re.compile(
    r'\bROI\b|\bcase study\b|\bcustomer (?:story|stories|spotlight)\b|'
    r"^How (?!we\b|our\b|to\b|the\b|it\b|a\b)[A-Z][\w.&’'-]*(?: [\w.&()’'-]+){0,4} "
    r'(?:us(?:es|ed|ing)|built|builds|brings|brought|cuts?|saves?|ships?|puts|runs|scale[sd]?|transform\w*)\b|'
    r'^How a \w+(?: \w+){0,3} (?:uses|puts|built)\b|'
    r'^At [A-Z]\w+, |\bhelped\b|'
    r'^[A-Z][\w&’-]+(?: [A-Z][\w&’-]+){0,2} (?:is making|works with|reviews code|cuts?|saves?|boosts?|tests|adopts|chooses|selects)\b|'
    r'\b\d+% (?:fewer|faster|more|less|lower)\b.*\b(?:with|using)\b|\bearliest-stage startups\b|\bwebinar\b')
_FINDING = re.compile(r'\b(?:bugs?|vulnerab\w*|security|CVE-\d+|open.?sourc\w*|outage|incident|post-?mortem)\b', re.I)
LOW_VALUE = re.compile(
    r'\b(?:this week in|episode \d+|code of conduct|board election|election results?|election report|new members|'
    r'opening an? .* office|year in review|predictions|holiday\w*|how-to guides|tips and prompts|top \d+|\d+\+? top|'
    r'field notes|quick user group|meetups?|roundup|transparency report|'
    r'what[’\']s new with google|startups? partners?)\b', re.I)
USEFUL_CHANGE = re.compile(
    r'\b(?:introduc\w*|announc\w*|launch\w*|releas\w*|available|availability|preview|beta|alpha|GA|supports?|adds?|'
    r'new in|what[’\']s new (?:in|for)|now|changes?|migrat\w*|rate limit\w*|API|SDK|open.?sourc\w*|'
    r'v?\d+\.\d+(?:\.\d+)?|faster|performance|benchmark\w*|safeguards?|constitution|vulnerab\w*)\b', re.I)
_BARE_VERSION = re.compile(r'^(?:[\w .+-]{2,40}? )?v?\d+(?:\.\d+){1,3}(?: (?:is )?(?:now )?(?:released|available|source tag|update))?[.!]?$', re.I)


def plain(title: str) -> str:
    return re.sub(r'[‐‑‒–—−]', '-', title or '').strip()


def promotional(title: str) -> bool:
    title = plain(title)
    return bool(_CUSTOMER.search(title)) and not _FINDING.search(title)


def low_value(title: str) -> bool:
    return bool(LOW_VALUE.search(plain(title)))


def worth_reading(title: str, excerpt: str) -> bool:
    """Routine updates that still tell a developer something changed."""
    return (len(excerpt.strip()) >= 200 and bool(USEFUL_CHANGE.search(plain(title)))
            and not low_value(title) and not promotional(title))


def ai_launch(item: dict) -> bool:
    """A lab introducing its own model, not coverage of one or a customer story."""
    title = plain(item.get('title', ''))
    if (item.get('source_id') not in AI_LAB_SOURCES or item.get('type') in ('security', 'deprecation', 'incident')
            or NOT_A_LAUNCH.search(title) or promotional(title)):
        return False
    if not MODEL_VERSION.search(title):
        return False
    return bool(LAUNCH.search(title) or LAUNCH.search(plain(item.get('summary', ''))[:200]))


def lab_announcement(item: dict) -> bool:
    title = plain(item.get('title', ''))
    return (item.get('source_id') in AI_LAB_SOURCES and bool(LAUNCH.search(title))
            and not NOT_A_LAUNCH.search(title) and not promotional(title) and not low_value(title))


def bare_version(title: str) -> bool:
    return bool(_BARE_VERSION.fullmatch(plain(title)))


SECURITY_STORY = re.compile(r'\b(?:security|vulnerab\w*|flaws?|CVE-\d+)\b', re.I)


def security_story(item: dict) -> bool:
    return item.get('type') == 'security' or bool(SECURITY_STORY.search(item.get('title', '')))


def incomplete_card(item: dict) -> bool:
    """Cut-off headline or a summary too thin to be worth opening."""
    title = (item.get('title') or '').rstrip()
    return title.endswith(('…', '...')) or len((item.get('summary') or '').split()) < 35
