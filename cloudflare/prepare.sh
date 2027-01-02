#!/bin/sh
# Cloudflare Pages publishes the same generated files as Vercel.
set -eu
cd "$(dirname "$0")/../docs"
for file in index.html feed.xml sitemap.xml robots.txt stats/index.html archive/index.html search/index.html build-report.json; do
  if [ ! -s "$file" ]; then
    echo "Missing generated blog file: $file" >&2
    exit 1
  fi
done
grep -Fqx 'Sitemap: https://blog.xcouture.cc/sitemap.xml' robots.txt
if grep -Eiq '^[[:space:]]*Disallow:[[:space:]]*/[[:space:]]*$' robots.txt; then
  echo "Refusing to publish a test robots.txt" >&2
  exit 1
fi
# Only change the Pages build workspace. A root 404 disables the SPA fallback.
cp ../cloudflare/_headers _headers
if [ ! -f 404.html ]; then
  printf '%s\n' '<!doctype html><meta charset="utf-8"><title>404</title>404' > 404.html
fi
