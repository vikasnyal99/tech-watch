-- Quiet sources: at most about a dozen stories a month, and neither security nor AI.
UPDATE technology_sources SET interval_seconds=3600
 WHERE interval_seconds=1800 AND id IN ('akamai-blog', 'angular-blog', 'azure-blog', 'bun-blog', 'deno-blog', 'django-news', 'dotnet-blog',
  'elasticsearch-releases', 'go-blog', 'grafana-blog', 'hashicorp-blog', 'kafka-blog', 'kubernetes-blog',
  'laravel-releases', 'meta-engineering', 'mongodb-updates', 'mysql-tags', 'nextjs-blog', 'php-news',
  'python-blog', 'react-releases', 'ruby-news', 'rust-blog', 'supabase-blog', 'swift-blog',
  'terraform-releases', 'typescript-blog', 'vue-releases')
