"""Curated official RSS/Atom sources and conservative entry extraction."""
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from urllib.parse import urlparse, urlunparse
import re

import feedparser
from bs4 import BeautifulSoup


SOURCES = (
    ('kubernetes-blog', 'Kubernetes', 'https://kubernetes.io/feed.xml', 'Kubernetes & containers'),
    ('github-mcp-releases', 'GitHub', 'https://github.com/github/github-mcp-server/releases.atom', 'AI models & APIs'),
    ('nvidia-openshell-releases', 'NVIDIA', 'https://github.com/NVIDIA/OpenShell/releases.atom', 'AI models & APIs'),
    ('github-changelog', 'GitHub', 'https://blog.github.com/changelog/feed/', 'CI/CD & Developer tools'),
    ('aws-news', 'AWS', 'https://aws.amazon.com/blogs/aws/feed/', 'Cloud infrastructure'),
    ('aws-security', 'AWS', 'https://aws.amazon.com/security/security-bulletins/rss/feed/', 'Security'),
    ('cloudflare-blog', 'Cloudflare', 'https://blog.cloudflare.com/rss/', 'Cloud infrastructure'),
    ('postgresql-news', 'PostgreSQL', 'https://www.postgresql.org/news.rss', 'Data & databases'),
    ('openai-news', 'OpenAI', 'https://openai.com/news/rss.xml', 'AI models & APIs'),
    ('google-deepmind-blog', 'Google DeepMind', 'https://deepmind.google/blog/rss.xml', 'AI models & APIs'),
    ('gcp-blog', 'Google Cloud', 'https://cloudblog.withgoogle.com/rss/', 'Cloud infrastructure'),
    ('azure-blog', 'Azure', 'https://azure.microsoft.com/en-us/blog/feed/', 'Cloud infrastructure'),
    ('akamai-blog', 'Akamai', 'https://feeds.feedburner.com/akamai/blog', 'Cloud infrastructure'),
    ('python-blog', 'Python', 'https://blog.python.org/feeds/posts/default', 'Backend & APIs'),
    ('go-blog', 'Go', 'https://go.dev/blog/feed.atom', 'Backend & APIs'),
    ('java-news', 'Java', 'https://inside.java/feed.xml', 'Backend & APIs'),
    ('react-releases', 'React', 'https://github.com/react/react/releases.atom', 'Frontend & Web'),
    ('django-news', 'Django', 'https://www.djangoproject.com/rss/weblog/', 'Backend & APIs'),
    ('php-news', 'PHP', 'https://www.php.net/feed.atom', 'Backend & APIs'),
    ('rust-blog', 'Rust', 'https://blog.rust-lang.org/feed.xml', 'Backend & APIs'),
    ('ruby-news', 'Ruby', 'https://www.ruby-lang.org/en/feeds/news.rss', 'Backend & APIs'),
    ('typescript-blog', 'TypeScript', 'https://devblogs.microsoft.com/typescript/feed/', 'Frontend & Web'),
    ('redis-blog', 'Redis', 'https://redis.io/blog/feed/', 'Data & databases'),
    ('grafana-blog', 'Grafana', 'https://grafana.com/blog/index.xml', 'Reliability & observability'),
    ('dotnet-blog', '.NET', 'https://devblogs.microsoft.com/dotnet/feed/', 'Backend & APIs'),
    ('kotlin-blog', 'Kotlin', 'https://blog.jetbrains.com/kotlin/feed/', 'Backend & APIs'),
    ('swift-blog', 'Swift', 'https://www.swift.org/atom.xml', 'Backend & APIs'),
    ('spring-blog', 'Spring', 'https://spring.io/blog.atom', 'Backend & APIs'),
    ('angular-blog', 'Angular', 'https://blog.angular.dev/feed', 'Frontend & Web'),
    ('nextjs-blog', 'Next.js', 'https://nextjs.org/feed.xml', 'Frontend & Web'),
    ('hashicorp-blog', 'HashiCorp', 'https://www.hashicorp.com/blog/feed.xml', 'Cloud infrastructure'),
    ('docker-blog', 'Docker', 'https://www.docker.com/feed/', 'Kubernetes & containers'),
    ('node-blog', 'Node.js', 'https://nodejs.org/en/feed/blog.xml', 'Backend & APIs'),
    ('node-security', 'Node.js', 'https://nodejs.org/en/feed/vulnerability.xml', 'Security'),
    ('anthropic-news', 'Anthropic', 'https://www.anthropic.com/news', 'AI models & APIs'),
    ('anthropic-models', 'Anthropic', 'https://www.anthropic.com/news/models', 'AI models & APIs'),
    ('claude-articles', 'Anthropic', 'https://claude.com/resources/articles/rss.xml', 'AI models & APIs'),
    ('mistral-news', 'Mistral', 'https://mistral.ai/news/rss', 'AI models & APIs'),
    ('deepseek-updates', 'DeepSeek', 'https://api-docs.deepseek.com/updates/', 'AI models & APIs'),
    ('xai-release-notes', 'xAI', 'https://docs.x.ai/developers/release-notes', 'AI models & APIs'),
    ('huggingface-blog', 'Hugging Face', 'https://huggingface.co/blog/feed.xml', 'AI models & APIs'),
    ('nvidia-developer', 'NVIDIA', 'https://developer.nvidia.com/blog/feed/', 'AI models & APIs'),
    ('google-developers', 'Google AI', 'https://developers.googleblog.com/feeds/posts/default/', 'AI models & APIs'),
    ('foundry-blog', 'Azure', 'https://devblogs.microsoft.com/foundry/feed/', 'AI models & APIs'),
    ('mcp-blog', 'Model Context Protocol', 'https://blog.modelcontextprotocol.io/index.xml', 'AI models & APIs'),
    ('cursor-changelog', 'Cursor', 'https://cursor.com/changelog/rss.xml', 'AI models & APIs'),
    ('ollama-blog', 'Ollama', 'https://ollama.com/blog/rss.xml', 'AI models & APIs'),
    ('vllm-releases', 'vLLM', 'https://github.com/vllm-project/vllm/releases.atom', 'AI models & APIs'),
    ('transformers-releases', 'Hugging Face', 'https://github.com/huggingface/transformers/releases.atom', 'AI models & APIs'),
    ('pytorch-blog', 'PyTorch', 'https://pytorch.org/feed/', 'AI models & APIs'),
    ('meta-engineering', 'Meta Engineering', 'https://engineering.fb.com/feed/', 'Architecture & strategy'),
    ('vercel-changelog', 'Vercel', 'https://vercel.com/atom', 'Frontend & Web'),
    ('supabase-blog', 'Supabase', 'https://supabase.com/rss.xml', 'Data & databases'),
    ('bun-blog', 'Bun', 'https://bun.sh/rss.xml', 'Backend & APIs'),
    ('deno-blog', 'Deno', 'https://deno.com/feed', 'Backend & APIs'),
    ('fastapi-releases', 'FastAPI', 'https://github.com/fastapi/fastapi/releases.atom', 'Backend & APIs'),
    ('vue-releases', 'Vue', 'https://github.com/vuejs/core/releases.atom', 'Frontend & Web'),
    ('terraform-releases', 'Terraform', 'https://github.com/hashicorp/terraform/releases.atom', 'Cloud infrastructure'),
    ('laravel-releases', 'Laravel', 'https://github.com/laravel/framework/releases.atom', 'Backend & APIs'),
    ('elasticsearch-releases', 'Elasticsearch', 'https://github.com/elastic/elasticsearch/releases.atom', 'Data & databases'),
    ('linux-releases', 'Linux', 'https://www.kernel.org/feeds/kdist.xml', 'Cloud infrastructure'),
    ('github-advisories', 'Security advisories', 'https://api.github.com/advisories?type=reviewed&sort=updated&per_page=50', 'Security'),
    ('nginx-security', 'NGINX', 'https://nginx.org/news.html', 'Security'),
    ('apache-httpd-security', 'Apache HTTP Server', 'https://httpd.apache.org/security/vulnerabilities_24.html', 'Security'),
    ('openssl-releases', 'OpenSSL', 'https://github.com/openssl/openssl/releases.atom', 'Security'),
    ('containerd-advisories', 'containerd', 'https://api.github.com/repos/containerd/containerd/security-advisories?per_page=100', 'Security'),
    ('docker-engine-advisories', 'Docker', 'https://api.github.com/repos/moby/moby/security-advisories?per_page=100', 'Security'),
    ('mongodb-updates', 'MongoDB', 'https://www.mongodb.com/products/updates/rss/', 'Data & databases'),
    ('kafka-blog', 'Kafka', 'https://kafka.apache.org/blog/', 'Data & databases'),
    ('mysql-tags', 'MySQL', 'https://github.com/mysql/mysql-server/tags.atom', 'Data & databases'),
)

ENTRY_HOSTS = {
    'gcp-blog': {'cloud.google.com'},
    'akamai-blog': {'www.akamai.com'},
    'github-advisories': {'github.com'},
    'bun-blog': {'bun.com', 'bun.sh'},
}

SOURCE_ADAPTERS = {'anthropic-news': 'news_html', 'anthropic-models': 'news_html',
                   'kafka-blog': 'news_html', 'deepseek-updates': 'news_html', 'xai-release-notes': 'news_html',
                   'github-advisories': 'ghsa', 'containerd-advisories': 'ghsa',
                   'docker-engine-advisories': 'ghsa', 'nginx-security': 'nginx_news',
                   'apache-httpd-security': 'apache_security'}
ARTICLE_FEEDS = {'google-deepmind-blog', 'node-blog', 'node-security', 'anthropic-news', 'anthropic-models', 'kafka-blog', 'openai-news', 'linux-releases', 'kubernetes-blog',
                 'claude-articles', 'mistral-news', 'huggingface-blog', 'google-developers', 'nvidia-developer', 'cursor-changelog',
                 'ollama-blog', 'pytorch-blog', 'meta-engineering', 'supabase-blog', 'bun-blog', 'deno-blog', 'foundry-blog'}
# Feeds that also list years of posts: fetch only what is still news.
FRESH_ARTICLES_ONLY = ARTICLE_FEEDS - {'node-blog', 'node-security', 'kafka-blog', 'openai-news',
                                       'linux-releases', 'kubernetes-blog'}
RELEASE_FEEDS = {'github-mcp-releases', 'nvidia-openshell-releases', 'fastapi-releases', 'vue-releases', 'terraform-releases', 'laravel-releases',
                 'elasticsearch-releases', 'linux-releases', 'openssl-releases', 'vllm-releases', 'transformers-releases'}
# Skip candidates, sub-packages and patch builds in busy release feeds.
VERSION_FILTERS = {'github-mcp-releases': r'v?\d+\.\d+\.\d+', 'nvidia-openshell-releases': r'v?\d+\.\d+\.\d+',
                   'vllm-releases': r'v?\d+\.\d+\.\d+', 'transformers-releases': r'v?\d+\.\d+\.0'}

# This endpoint alternates between valid responses and TLS handshake failures here.
DISABLED_BY_DEFAULT = {'docker-blog'}
# At most about a dozen stories a month each: checked hourly. Security, AI and
# busier sources keep their faster schedule. Existing rows: migration 018.
HOURLY_SOURCES = {'akamai-blog', 'angular-blog', 'azure-blog', 'bun-blog', 'deno-blog', 'django-news', 'dotnet-blog',
                  'elasticsearch-releases', 'go-blog', 'grafana-blog', 'hashicorp-blog', 'kafka-blog', 'kubernetes-blog',
                  'laravel-releases', 'meta-engineering', 'mongodb-updates', 'mysql-tags', 'nextjs-blog', 'php-news',
                  'python-blog', 'react-releases', 'ruby-news', 'rust-blog', 'supabase-blog', 'swift-blog',
                  'terraform-releases', 'typescript-blog', 'vue-releases'}


@dataclass(frozen=True)
class Entry:
    key: str
    title: str
    url: str
    excerpt: str
    published_at: str | None
    kind: str
    score: int
    technology: str | None = None


def clean(value: str) -> str:
    soup = BeautifulSoup(value or '', 'html.parser')
    # Google's blog feed leaks its CMS objects as text, including a memory
    # address that differs between fetches of an unchanged article.
    for block in soup.select('dl'):
        detail = block.find('dd')
        if detail and detail.get_text().lstrip().startswith('<ListValue:'):
            block.decompose()
    return re.sub(r'\s+', ' ', soup.get_text(' ', strip=True)).strip()


def release_note_excerpt(value: str) -> str:
    """Preserve the boundaries of source list items as readable sentences."""
    soup = BeautifulSoup(value or '', 'html.parser')
    parts = []
    for node in soup.select('p, li'):
        if node.find_parent(['p', 'li']):
            continue
        part = clean(str(node))
        if len(part) >= 12:
            parts.append(part.rstrip('. ') + '.')
    return ' '.join(parts) if parts else clean(value)


def canonical_url(value: str, feed_url: str, allowed_hosts: set[str] | None = None) -> str | None:
    parsed, feed = urlparse(value), urlparse(feed_url)
    if parsed.scheme != 'https' or parsed.hostname not in (allowed_hosts or {feed.hostname}) or parsed.username or parsed.password:
        return None
    return urlunparse((parsed.scheme, parsed.netloc.lower(), parsed.path.rstrip('/') or '/', '', '', parsed.fragment))


def classify(title: str) -> str:
    lower = title.casefold()
    if any(word in lower for word in ('cve-', 'vulnerab', 'security advisory', 'security release', 'security update', 'security fix')):
        return 'security'
    if any(word in lower for word in ('deprecat', 'breaking change', 'end of support', 'end-of-life')):
        return 'deprecation'
    if any(word in lower for word in ('release', 'general availability', 'now available', 'launch')):
        return 'release'
    return 'update'


def score(title: str, kind: str, published: str | None, stamp: datetime | None = None) -> int:
    value = {'security': 85, 'deprecation': 75, 'release': 65, 'update': 40}[kind]
    lower = title.casefold()
    if any(word in lower for word in ('major', 'general availability', 'stable', 'critical')):
        value += 10
    if any(word in lower for word in ('webinar', 'podcast', 'event', 'conference', 'hiring')):
        value -= 30
    if published:
        age = ((stamp or datetime.now(timezone.utc)).date() - datetime.fromisoformat(published).date()).days
        value += 10 if age <= 2 else (5 if age <= 7 else (-10 if age > 30 else 0))
    return max(0, min(100, value))


def parse_feed(xml: str, feed_url: str, limit: int = 12, allowed_hosts: set[str] | None = None,
               allow_missing_excerpt: bool = False, force_release: bool = False,
               security_from_excerpt: bool = False, preserve_blocks: bool = False) -> list[Entry]:
    parsed = feedparser.parse(xml)
    if parsed.bozo and not parsed.entries:
        raise ValueError('invalid RSS or Atom feed')
    if not parsed.entries:
        raise ValueError('feed has no entries')
    accepted = []
    seen = set()
    for item in parsed.entries:
        title = clean(item.get('title', ''))
        url = canonical_url(item.get('link', ''), feed_url, allowed_hosts)
        description = item.get('summary', '') or item.get('description', '')
        excerpt = release_note_excerpt(description) if preserve_blocks else clean(description)
        if not title or not url or (not excerpt and not allow_missing_excerpt) or url in seen:
            continue
        published = None
        for key in ('published', 'updated'):
            try:
                if item.get(key):
                    published = parsedate_to_datetime(item[key]).astimezone(timezone.utc).date().isoformat()
                    break
            except (TypeError, ValueError, OverflowError):
                pass
        if not published:
            for key in ('published_parsed', 'updated_parsed'):
                if item.get(key):
                    published = datetime(*item[key][:3], tzinfo=timezone.utc).date().isoformat()
                    break
        kind = 'release' if force_release else classify(title)
        # Rust's official stable announcements omit the word 'release'.
        rust_stable = urlparse(feed_url).hostname == 'blog.rust-lang.org' and bool(re.fullmatch(r'Announcing Rust \d+\.\d+\.\d+', title, re.I))
        if rust_stable:
            kind = 'release'
        if security_from_excerpt and re.search(r'\bCVE-\d{4}-\d{4,}\b|\bsecurity (?:patch|release|update)\b', excerpt, re.I):
            kind = 'security'
        accepted.append(Entry(sha256(url.encode()).hexdigest()[:24], title[:500], url,
                              excerpt[:4000], published, kind, max(72, score(title, kind, published)) if rust_stable else score(title, kind, published)))
        seen.add(url)
        if len(accepted) >= limit:
            break
    if not accepted:
        raise ValueError('feed has no usable same-host entries with excerpts')
    return accepted
