**<p align="center">[Couture's Blog](https://blog.xcouture.cc)</p>**
=====================================================================

**<p align="center">用于记录一些琐碎的事情</p>**

## Static site

The blog reads public Issues from `xcouturecc/gitblog` at build time. Generated
HTML, CSS, images, RSS and sitemap are committed to `docs/`. Cloudflare Pages
and Vercel publish this same folder. Reading articles requires no GitHub API
request or API token.

```sh
# Build dependencies: Node 22, Chrome and a CJK font.
npm ci --ignore-scripts
python3 -m venv .venv
.venv/bin/pip install -r requirements-build.txt
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/build.py
python3 -m http.server 8766 --directory docs
```

GitHub Actions checks for new/edited Issues every 30 minutes, and can also be
started with **Actions → Refresh static blog → Run workflow**. Scheduled runs
may be delayed by GitHub. Keep this workflow enabled on `main`. A failed build
leaves the last published site intact.

Cloudflare Pages project `couture-blog` watches `docs/*` and `cloudflare/*` on
`main`. Set the build root to `docs`, the command to `sh ../cloudflare/prepare.sh`
and the output directory to `.`. The script validates the published files and
adds cache headers, indexing rules for pages.dev and a fallback 404 in the
Pages build workspace. Vercel continues deploying `docs/` independently.
See [hosting rollback](ROLLBACK.md#hosting-rollback) for the cutover procedure.

Comments load only when requested. If GitHub is unavailable, article text remains
readable and the comment section offers a GitHub link. Old `/#/posts/NUMBER` links
redirect to `/posts/NUMBER/`. Comment Markdown formatting and avatars are retained; executable HTML is filtered. Repository and GitHub attachment images are downloaded at build
time and served from the site's own origin. JPEG photos get responsive WebP
widths of 800, 1080 and 1600 pixels when useful. Other formats keep the 800
and 1600 pixel options. Zoom opens the largest available version.
Animated and failed image downloads retain their original URL. Image
cache refreshes every six hours and output filenames include a content hash.

Mermaid blocks are rendered into theme-specific static SVGs by a build-only
Chrome session with network requests blocked. A syntax error retains readable
source. The original diagram text is also available in the feed and for copying.

Mirror is no longer required for this static build. Do not copy its older
`docs/` output over this site.

## Friends

The source repository publishes the approved list in
[gitblog/friends/index.json](https://github.com/xcouturecc/gitblog/blob/master/friends/index.json)
alongside ready-to-serve avatars. Publish those files before enabling this build.
Only the source repository handles approvals and avatar refreshes. During the
static build, the site reads the directory and copies the verified WebP bytes
to the existing immutable /assets/versioned/ path. Visitors fetch no directory
or avatar from GitHub. Missing avatars use the first character of the name.
A failed download or checksum mismatch stops publication and retains the last build.
