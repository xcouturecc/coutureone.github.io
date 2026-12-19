import json, hashlib, re
from collections import defaultdict
from datetime import datetime
from html import escape
from bs4 import BeautifulSoup

def enhance(root, api, repo, origin, search_url, issues):
    titles = {}
    tags = defaultdict(list)
    index = []
    months = defaultdict(list)
    counts = {}
    def tag_url(tag):
        return '/tags/' + hashlib.sha256(tag.encode()).hexdigest()[:12] + '/'
    def tag_link(tag, chip=False):
        name = '#' + escape(tag)
        if chip:
            name = '<span>'+name+'</span>'
        return f'<a href="{tag_url(tag)}">{name}</a>'
    icons = ''
    for slug,label,shape in [
        ('stats','Stats','<path d="M5 19v-5M12 19V5M19 19V9"/>'),
        ('search','Search','<circle cx="10" cy="10" r="7"/><line x1="15" y1="15" x2="21" y2="21"/>'),
        ('archive','Archive','<rect x="2" y="4" width="20" height="5" rx="1"/><rect x="4" y="9" width="16" height="12" rx="1"/><line x1="10" y1="13" x2="14" y2="13"/>')]:
        icons += f'<a href="/{slug}/" title="{label}" aria-label="{label}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">{shape}</svg></a>'
    for path in [root/'index.html',*sorted(root.glob('page/*/index.html'),key=lambda p:int(p.parent.name))]:
        raw=path.read_text()
        def row(match):
            url,title,labels,date=match.groups()
            titles[url]=title
            day=datetime.strptime(date,'%b %d, %Y')
            entry=f'<a class="entry" href="{url}"><time>{day:%m-%d}</time><span>{title}</span></a>'
            months[day.strftime('%B %Y')].append(entry)
            names=[s.text[1:] for s in BeautifulSoup(labels,'html.parser').select('span')]
            for name in names:
                tags[name].append(entry.replace('<time>',f'<time>{day:%Y}-'))
            return f'<div class="post"><a href="{url}"><h2>{title}</h2><p>{date}</p></a><div>'+''.join(tag_link(n,True) for n in names)+'</div></div>'
        raw=re.sub(r'<a class="post" href="([^"]+)"><h2>(.*?)</h2><div>(.*?)</div><p>(.*?)</p></a>',row,raw)
        path.write_text(raw)
    urls=list(titles)
    for i,url in enumerate(urls):
        path=root/url.strip('/')/'index.html'
        raw=path.read_text()
        soup=BeautifulSoup(raw,'html.parser')
        names=[a.text[1:] for a in soup.select('#post > .labels a')]
        title=soup.select_one('#post > h1').text
        for notice in soup.select('.unavailable-image'):
            notice.decompose()
        index.append(dict(title=title,url=url,key=' '.join([title]+names).lower(),text=soup.select_one('.markdown-body').get_text(' ',strip=True)))
        nav=''
        for j,label,cls in [(i+1,'上一篇','prev'),(i-1,'下一篇','next')]:
            if 0<=j<len(urls):
                nav+=f'<a class="{cls}" href="{urls[j]}"><small>{label}</small>{titles[urls[j]]}</a>'
        raw=re.sub(r'<div class="labels">.*?</div><section id="comments"',lambda m:'<div class="labels">'+''.join(map(tag_link,names))+'</div><nav class="neighbors">'+nav+'</nav><section id="comments"',raw)
        path.write_text(raw)
        if soup.select_one('.load-comments'):
            counts[int(url.split('/')[2])]=[]
    if counts:
        page=1
        while True:
            batch=api(f'repos/{repo}/issues/comments?per_page=100&page={page}')
            for c in batch:
                number=int(c['issue_url'].split('/')[-1])
                if number in counts:
                    user=c.get('user') or {}
                    counts[number].append(dict(user={k:user.get(k) for k in ('login','html_url','avatar_url')} or None,updated_at=c['updated_at'],body_html=c['body_html']))
            if len(batch)<100:break
            page+=1
        for n,comments in counts.items():
            folder=root/'comments'/str(n)
            folder.mkdir(parents=True,exist_ok=True)
            for offset in range(0,len(comments)+1,20):
                (folder/f'{offset//20+1}.json').write_text(json.dumps(comments[offset:offset+20],ensure_ascii=False))
    template=(root/'index.html').read_text()
    pages=[]
    def save(url,title,body):
        folder=root/url.strip('/')
        folder.mkdir(parents=True,exist_ok=True)
        head=template.split('<main')[0].replace(origin+'/"',origin+url+'"').replace('Couture&#x27;s Blog',escape(title)+' · Couture&#x27;s Blog')
        tail=template[template.index('<div id="footer">'):]
        links = [('/', 'Home'), ('/stats/', 'Stats'), ('/archive/', 'Archive'), ('/search/', 'Search')]
        nav = ''.join(f'<a href="{href}">{name}</a>' for href,name in links if href != url)
        heading = f'<header class="library-head"><h1>{escape(title)}</h1><nav aria-label="Main">{nav}</nav></header>'
        description = 'Writing activity, topics and post statistics' if url == '/stats/' else escape(title) + ' · Couture’s Blog'
        head = head.replace('lang="zh-CN"', 'lang="en"').replace('切换明暗主题', 'Toggle theme').replace('用于记录一些琐碎', description)
        (folder/'index.html').write_text(head+'<main class="page"><div><section class="library">'+heading+body+'</section>'+tail.replace('</div></div></div></main>','</div></div></main>'))
        pages.append(url)
    if __package__:
        from .writing import statistics
    else:
        from writing import statistics
    save('/stats/', 'Stats', statistics(issues, index, tag_url))
    filters=''.join(tag_link(t) for t in tags)
    save('/archive/','Archive',f'<p class="since">{len(index)} posts</p><div class="meta">'+filters+'</div>'+''.join('<h2>'+m+'</h2>'+''.join(rows) for m,rows in months.items()))
    for tag,rows in tags.items():
        save(tag_url(tag),'#'+tag,''.join(rows))
    data=json.dumps(index,ensure_ascii=False).replace('<',r'\u003c')
    save('/search/','Search',f'<input type="search" autofocus aria-label="Search posts" placeholder="Search posts, tags or text…"><div id="results" aria-live="polite"></div><script type="application/json" id="index">{data}</script><script defer src="{search_url}"></script>')
    portrait = '#user .portrait{display:block;position:relative;width:100px;height:100px;margin-top:75px;margin-bottom:5px;border-radius:50%;overflow:hidden;box-shadow:0 0 0 4px var(--bg-color),0 0 0 5px #eaeaea;margin-inline:5px;vertical-align:baseline}#user .portrait img{position:absolute;top:-3%;left:-5%;width:105%;height:105%;max-width:none;border:0;padding:0;margin:0;border-radius:0}@media(max-width:800px){#user .portrait{width:75px;height:75px;margin-top:45px}}'
    spacing = '#posts>.button{margin-top:16px}#posts>#footer{margin-top:40px;padding-bottom:36px}'
    for path in [root/'index.html', *root.glob('page/*/index.html')]:
        path.write_text(path.read_text().replace('</style>', spacing+portrait+'</style>', 1).replace('<body>', '<body><nav class="home-tools" aria-label="Site navigation">'+icons+'</nav>', 1))
    return pages
