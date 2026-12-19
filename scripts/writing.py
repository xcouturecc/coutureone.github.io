"""Build the writing archive from the same published issues as the blog."""
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
import json
import re
from zoneinfo import ZoneInfo
from rcssmin import cssmin
from rjsmin import jsmin

SITE = Path(__file__).resolve().parents[1] / 'site'
TZ = ZoneInfo('Asia/Shanghai')


def statistics(issues, index, tag_url):
    texts = {row['url']: row['text'] for row in index}
    posts = []
    tags = Counter()
    for item in issues:
        url = f"/posts/{item['number']}/"
        stamp = datetime.fromisoformat(item['created_at'].replace('Z', '+00:00')).astimezone(TZ)
        words = len(re.findall(r'[\u3400-\u9fff]|[a-zA-Z0-9]+', texts[url]))
        comments = item.get('comments', 0)
        reactions = item.get('reactions', {}).get('total_count', 0)
        tags.update(label['name'] for label in item['labels'])
        posts.append(dict(url=url, title=item['title'], date=stamp.date().isoformat(),
                          weekday=stamp.weekday(), hour=stamp.hour, words=words,
                          comments=comments, reactions=reactions, interactions=comments+reactions))
    posts.sort(key=lambda p: p['date'], reverse=True)
    first = posts[-1]['date']
    days = Counter(p['date'] for p in posts)
    months = Counter(day[:7] for day in (p['date'] for p in posts))
    totals = [('文章', len(posts)), ('正文字数', sum(p['words'] for p in posts)),
              ('发文天数', len(days)), ('标签', len(tags)),
              ('评论', sum(p['comments'] for p in posts)), ('表情回应', sum(p['reactions'] for p in posts))]
    metrics = ''.join(f'<div><dt>{name}</dt><dd>{value:,}</dd></div>' for name,value in totals)
    years = sorted({d[:4] for d in days}, reverse=True)
    options = ''.join(f'<option>{y}</option>' for y in years)
    matrix = '<b>年份</b>'+''.join(f'<span>{i}</span>' for i in range(1,13))+'<b>合计</b>'
    for y in years:
        matrix += f'<b>{y}</b>'
        for i in range(1,13):
            key = f'{y}-{i:02}'
            n = months[key]
            matrix += (f'<button data-month="{key}" aria-label="{y}年{i}月，{n}篇">{n}</button>'
                       if n else '<span>·</span>')
        matrix += f'<b>{sum(v for k,v in months.items() if k.startswith(y))}</b>'

    def bars(pairs):
        peak = max((v for _,v in pairs),default=0) or 1
        return ''.join(f'<div class="bar">{name}<i style="--size:{100*v/peak:.2f}%"></i>{v}</div>'
                       for name,v in pairs)

    weekdays = Counter(p['weekday'] for p in posts)
    hours = Counter(p['hour']//4 for p in posts)
    week = bars([(f'周{x}',weekdays[i]) for i,x in enumerate('一二三四五六日')])
    times = bars([(f'{i*4:02}–{i*4+4:02} 时',hours[i]) for i in range(6)])
    labels = ''.join(f'<a href="{tag_url(t)}">{escape(t)} <small>{n}</small></a>' for t,n in tags.most_common())
    lists = ''
    for key, title in [('interactions','互动最多'),('comments','评论最多'),('words','篇幅最长')]:
        ranking = sorted((p for p in posts if p[key]),key=lambda p:p[key],reverse=True)[:5]
        rows = ''.join(f"""<a class="entry" href="{p['url']}"><span>{escape(p['title'])}</span>
                       <small>{p[key]:,} {'字' if key=='words' else '次'}</small></a>""" for p in ranking)
        lists += f'<h2>{title}</h2>{rows or "暂无记录"}'
    data = json.dumps([{k:p[k] for k in ('url','title','date')} for p in posts],
                      ensure_ascii=False).replace('<',r'\u003c')
    return f"""
<style>{cssmin((SITE/'stats.css').read_text())}</style>
<div id="writing">
<p class="since">从 <time>{first.replace('-', '.')}</time> 开始记录<span id="elapsed"></span></p>
<dl>{metrics}</dl>
<h2>发文日历<select id="year" aria-label="选择年份">{options}</select></h2>
<div id="calendar"></div>
<div class="legend"><span id="annual"></span>少 <i></i><i></i><i></i><i></i> 多</div>
<h2>每月发文</h2><div class="matrix">{matrix}</div>
<div id="selection" aria-live="polite"></div>
<div class="habits"><div><h2>星期分布</h2>{week}</div><div><h2>发布时段</h2>{times}</div></div>
<h2>常写的话题</h2><div class="topics">{labels}</div>
{lists}
<p class="meta">按北京时间统计公开文章。字数按汉字和连续英文、数字估算，互动为评论与表情回应之和。</p>
<script type="application/json" id="records">{data}</script>
<script>{jsmin((SITE/'stats.js').read_text())}</script></div>"""
