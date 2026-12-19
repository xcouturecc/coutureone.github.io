  function normalizeBlogAssetUrl(url) {
    if (!url) return url;
    return url
      .replace('https://cdn.jsdelivr.net/gh/coutureone/gitblog@main/', 'https://cdn.jsdelivr.net/gh/coutureone/gitblog@master/')
      .replace('https://raw.githubusercontent.com/xcouturecc/gitblog/main/', 'https://raw.githubusercontent.com/xcouturecc/gitblog/master/');
  }

  function normalizeBlogImages(root = document) {
    const images = root.matches && root.matches('img')
      ? [root]
      : Array.from(root.querySelectorAll('img'));

    images.forEach((img) => {
      const canonicalSrc = img.getAttribute('data-canonical-src');
      const normalizedCanonical = normalizeBlogAssetUrl(canonicalSrc);
      const currentSrc = img.getAttribute('src');
      const normalizedSrc = normalizeBlogAssetUrl(currentSrc);

      if (normalizedCanonical && normalizedCanonical !== canonicalSrc) {
        img.setAttribute('data-canonical-src', normalizedCanonical);
        img.src = normalizedCanonical;
      } else if (normalizedSrc && normalizedSrc !== currentSrc) {
        img.src = normalizedSrc;
      }

      if (!img.loading) {
        img.loading = 'lazy';
      }
      img.decoding = 'async';
    });
  }

// The document already contains all article text; only comments require a request.
document.querySelectorAll('.load-comments').forEach(button => {
  let page = 1;
  button.addEventListener('click', async () => {
    const section = button.closest('#comments');
    const list = section.querySelector('.comments-list');
    if (button.dataset.count === '0') {
      list.textContent = '暂无评论。';
      button.hidden = true;
      return;
    }
    button.disabled = true;
    button.textContent = 'Loading…';
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(`/comments/${section.dataset.issue}/${page}.json`, {signal: controller.signal});
      if (!response.ok) throw new Error('Comments unavailable');
      const comments = await response.json();
      list.querySelector('.comments-status')?.remove();
      let commentList = list.querySelector('.comment-list');
      if (!commentList) {
        commentList = document.createElement('ul');
        commentList.className = 'comment-list';
        list.append(commentList);
      }
      for (const comment of comments) {
        const user = comment.user || {login: 'ghost', html_url: 'https://github.com/ghost'};
        const item = document.createElement('li');
        const avatarLink = document.createElement('a');
        avatarLink.className = 'author';
        avatarLink.href = user.html_url;
        if (user.avatar_url) {
          const avatar = document.createElement('img');
          avatar.src = user.avatar_url;
          avatar.alt = user.login;
          avatar.loading = 'lazy';
          avatar.width = 48;
          avatar.height = 48;
          avatarLink.append(avatar);
        }
        const panel = document.createElement('div');
        panel.className = 'comment-body';
        const author = document.createElement('a');
        author.href = user.html_url;
        author.target = '_blank';
        author.rel = 'noopener noreferrer';
        author.textContent = user.login;
        const date = document.createElement('span');
        date.textContent = ' on ' + new Date(comment.updated_at).toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric'});
        const body = document.createElement('div');
        body.className = 'markdown-body';
        if (comment.body_html) {
          const parsed = new DOMParser().parseFromString(comment.body_html, 'text/html');
          parsed.querySelectorAll('script, style, iframe, object, embed, form, link, meta').forEach(node => node.remove());
          parsed.body.querySelectorAll('*').forEach(node => {
            for (const attribute of [...node.attributes]) {
              if (/^on/i.test(attribute.name) || attribute.name === 'srcdoc') node.removeAttribute(attribute.name);
              if (['href', 'src', 'xlink:href'].includes(attribute.name) && !/^(https?:|mailto:|#|\/)/i.test(attribute.value.trim())) node.removeAttribute(attribute.name);
            }
          });
          body.append(...parsed.body.childNodes);
        } else {
          body.style.whiteSpace = 'pre-wrap';
          body.textContent = comment.body || '';
        }
        panel.append(author, date, body);
        item.append(avatarLink, panel);
        commentList.append(item);
        normalizeBlogImages(body);
      }
      page += 1;
      button.hidden = comments.length < 20;
      button.textContent = `Load More (${Math.max(0, Number(button.dataset.count) - (page - 1) * 20)} / ${button.dataset.count})`;
      if (!comments.length && !list.children.length) list.textContent = 'No comments.';
      if (comments.length < 20 && !section.querySelector('.add-comment')) {
        const add = document.createElement('a');
        add.className = 'button add-comment';
        add.href = `https://github.com/xcouturecc/gitblog/issues/${section.dataset.issue}#new_comment_field`;
        add.target = '_blank';
        add.rel = 'noopener noreferrer';
        add.textContent = 'Add Comments';
        section.insertBefore(add, section.querySelector('#footer'));
      }
    } catch (_) {
      let status = list.querySelector('.comments-status');
      if (!status) {
        status = document.createElement('p');
        status.className = 'comments-status';
        list.append(status);
      }
      status.textContent = '评论暂时无法加载，可重试或前往 GitHub 查看。';
      button.textContent = 'Retry';
    } finally {
      clearTimeout(timeout);
      button.disabled = false;
    }
  });
});
