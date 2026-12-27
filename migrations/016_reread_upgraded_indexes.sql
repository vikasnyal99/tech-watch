-- An unchanged page is skipped, so pages with an improved parser must be read once more.
UPDATE technology_sources SET etag=NULL,last_modified=NULL,last_hash=NULL
 WHERE id IN ('anthropic-news','google-deepmind-blog','openai-news')
