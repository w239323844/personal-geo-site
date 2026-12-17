#!/usr/bin/env python3
"""Build the static site with Python 3 and the standard library."""
import argparse
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
AUTHOR = '悲情大菠萝'
def load(name):
    return json.loads((ROOT/'content'/f'{name}.json').read_text())
CFG=load('site')
NAV=CFG['nav']
DEFAULT_URL=CFG['base']
LEGACY_PAGES = {
    'lighting-av': 'services', 'portfolio': 'projects', 'ai-solutions': 'projects',
    'cooperation': 'about', 'future-lab': 'lab',
}
def write(path, content):
    if not path.exists() or path.read_text(encoding='utf-8') != content:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content, encoding='utf-8')


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + '\n'


def read_post(path):
    front = re.fullmatch(r'---\s*\n(.*?)\n---[ \t]*\n(.*)', path.read_text(encoding='utf-8'), re.S)
    if not front:
        raise ValueError(f'{path.name}: missing frontmatter')
    metadata = {'tags': []}
    field = None
    for line in front[1].splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        item = re.fullmatch(r'\s+-\s+(.+)', line)
        if item and field == 'tags':
            metadata['tags'].append(item[1].strip().strip('"\''))
            continue
        key, sep, value = line.partition(':')
        if not sep or not re.fullmatch(r'[a-z_][a-z0-9_-]*', key):
            raise ValueError(f'{path.name}: invalid frontmatter line {line!r}')
        field = key
        value = value.strip()
        if key == 'tags':
            if value and not (value.startswith('[') and value.endswith(']')):
                raise ValueError(f'{path.name}: tags must be a list')
            metadata[key] = [tag.strip().strip('"\'') for tag in value[1:-1].split(',') if tag.strip()]
        else:
            metadata[key] = value.strip('"\'')
    for key in ('title', 'slug', 'date', 'updated', 'author', 'category', 'summary', 'source'):
        if not metadata.get(key):
            raise ValueError(f'{path.name}: missing {key}')
    for key in ('date', 'updated'):
        if date.fromisoformat(metadata[key]).isoformat() != metadata[key]:
            raise ValueError(f'{path.name}: expected YYYY-MM-DD for {key}')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', metadata['slug']):
        raise ValueError(f'{path.name}: invalid slug')
    if not front[2].strip():
        raise ValueError(f'{path.name}: empty article')
    return metadata, front[2]


INLINE = re.compile(r'(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|\[[^\]]+\]\([^\s)]+\))')


def inline(value):
    parts = []
    for i, part in enumerate(INLINE.split(value)):
        if i % 2 == 0:
            parts.append(escape(part))
        elif part.startswith('`'):
            parts.append(f'<code>{escape(part[1:-1])}</code>')
        elif part.startswith('**'):
            parts.append(f'<strong>{escape(part[2:-2])}</strong>')
        elif part.startswith('*'):
            parts.append(f'<em>{escape(part[1:-1])}</em>')
        else:
            label, url = part[1:-1].split('](', 1)
            if urlsplit(url).scheme.lower() in ('', 'https', 'http') and '\\' not in url and not url.startswith('//'):
                parts.append(f'<a href="{escape(url)}">{escape(label)}</a>')
            else:
                parts.append(escape(part))
    return ''.join(parts)


BLOCK = re.compile(r'^(#{1,6})\s+(.+)$|^(-{3,})$|^(\d+\.|[-+*])\s+(.+)$|^>\s?(.*)$|^```|^!\[([^\]]*)\]\(([^\s)]+)\)\s*$')


def markdown_block(body, title):
    """Render headings, paragraphs, lists, quotes, rules and fenced code."""
    lines = body.strip().splitlines()
    if lines and lines[0] == '# ' + title:
        lines.pop(0)
    result, pending = [], []
    kind = 'p'
    for line in lines + ['']:
        if kind == 'pre':
            if line.strip() == '```':
                result.append('<pre><code>' + escape('\n'.join(pending)) + '</code></pre>')
                kind, pending = 'p', []
            else:
                pending.append(line)
            continue
        match = BLOCK.match(line)
        new_kind = 'p'
        if match:
            if match[1] or match[3] or match[8]:
                new_kind = ''
            elif match[4]:
                new_kind = 'ol' if match[4].endswith('.') else 'ul'
            elif match[6] is not None:
                new_kind = 'blockquote'
            else:
                new_kind = 'pre'
        if pending and (not line.strip() or new_kind != kind):
            content = '\n'.join(pending) if kind in ('ol', 'ul') else inline('\n'.join(pending))
            result.append(f'<{kind}>{content}</{kind}>')
            pending = []
        kind = new_kind
        if not match:
            if line.strip():
                pending.append(line.strip())
        elif match[1]:
            level = max(2, len(match[1]))
            result.append(f'<h{level}>{inline(match[2])}</h{level}>')
        elif match[3]:
            result.append('<hr>')
        elif match[4]:
            pending.append(f'<li>{inline(match[5])}</li>')
        elif match[6] is not None:
            pending.append(match[6])
        elif match[8]:
            alt_text = escape(match[7] or "文章配图")
            img_url = match[8]
            if re.fullmatch(r'(?:\.\./)?assets/[a-zA-Z0-9_./-]+', img_url) and '..' not in img_url.removeprefix('../') and '\\' not in img_url:
                if not img_url.startswith('../'):img_url='../'+img_url
                cap = f'<figcaption>{alt_text}</figcaption>' if alt_text else ''
                result.append(f'<figure class="article-figure"><img src="{escape(img_url)}" alt="{alt_text}" loading="lazy">{cap}</figure>')
            else:
                result.append(f'<p>{escape(line)}</p>')
    if kind == 'pre':
        raise ValueError('Unclosed Markdown code fence')
    return '\n'.join(result)



def markdown(body,title):
    blocks,buffer=[],[]
    lines=body.splitlines()
    code=False
    def flush():
        blocks.append(markdown_block('\n'.join(buffer),title))
        buffer.clear()
    def cells(line):return line.strip().strip('|').split('|')
    i=0
    while i<len(lines):
        row=lines[i]
        if row.startswith(chr(96)*3):code=not code
        if not code and '|' in row and i+1<len(lines) and '|' in lines[i+1] and all(re.fullmatch(':?-{3,}:?',x.strip()) for x in cells(lines[i+1])):
            flush()
            th=''.join('<th scope="col">'+inline(c.strip())+'</th>' for c in cells(row))
            i+=2
            rows=''
            while i<len(lines) and '|' in lines[i]:
                rows+='<tr>'+''.join('<td>'+inline(c.strip())+'</td>' for c in cells(lines[i]))+'</tr>'
                i+=1
            blocks.append(f'<div class="table" role="region" aria-label="数据表" tabindex="0"><table><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table></div>')
        else:buffer.append(row);i+=1
    flush()
    return '\n'.join(blocks)

def e(t):return escape(str(t),quote=True)
def url(v):
    if not re.fullmatch(r'https://[A-Za-z0-9.-]+(?:/[^\\\s]*)?',v):raise ValueError('invalid public link')
    return e(v)
def photo(n,alt,lazy=True):
    if not re.fullmatch('[a-z0-9-]+',n):raise ValueError('photo slug')
    return f'<img src="assets/photos/{n}.webp" alt="{e(alt)}" loading="{"lazy" if lazy else "eager"}">'
def opts(values,first=''):
    return (f'<option value="">{e(first)}</option>' if first else '')+''.join(f'<option>{e(v)}</option>' for v in dict.fromkeys(values))
def link(href,t,css='line'):
    return f'<a class="{css}" href="{e(href)}">{e(t)}</a>'
def heading(k,t,sub='',extra=''):
    return f'<div class="heading"><div><div class="eyebrow">{e(k)}</div><h1>{e(t)}</h1>{f"<p>{e(sub)}</p>" if sub else ""}</div>{extra}</div>'
def section(t,en,more=''):
    return f'<div class="cap"><h2>{e(t)} <small lang="en">{e(en)}</small></h2>{more}</div>'
def status(s):return f'<span class="status">{e(s)}</span>'
def cta(s,t='提交需求'):
    return link('inquiry.html?service='+s,t,'btn')
CREDITS=load('credits')
def credit_list(body,cover=''):
    seen,items=[],[]
    scan=body+(' '+cover if cover.startswith('assets/photos/') else '')
    for name,ext in re.findall(r'assets/photos/([a-z0-9-]+)\.(webp|jpg|png)',scan):
        key=name+'.'+ext
        if key in seen:continue
        if key not in CREDITS:raise ValueError('missing credit entry for assets/photos/'+key)
        seen.append(key);items.append(CREDITS[key])
    return items
def credit_block(body,prefix,cover=''):
    items=credit_list(body,cover)
    if not items:return ''
    rows=''.join(f'<li><a href="{e(c["url"])}" rel="noopener">{e(c["author"])}</a><span>{e(c["license"])}</span></li>' for c in items)
    lic=link('https://unsplash.com/license','Unsplash License','credit-link')
    return (f'<details class="credits" id="credits"><summary>图片来源 <span>共 {len(items)} 张</span></summary>'
            f'<ul>{rows}</ul><p>摄影作品依 {lic} 使用，按版面做尺寸适配；文章插图与抖音封面沿用原发布素材。</p></details>')
def cover(src,alt,kicker='',prefix='',klass=''):
    extra=(' '+klass) if klass else ''
    mark=f'<div class="mark"><span>{e(kicker)}</span></div>' if kicker else ''
    return f'<figure class="cover{extra}"><img src="{prefix}{e(src)}" alt="{e(alt)}" loading="lazy">{mark}</figure>'
def plain(text):return unescape(re.sub('<[^>]+>','',text))
def svg(k):
    paths={'rss':'<circle cx="5" cy="19" r="1.5" fill="currentColor"/><path d="M4 11a9 9 0 0 1 9 9M4 4a16 16 0 0 1 16 16"/>',
           'search':'<circle cx="10.8" cy="10.8" r="7.2"/><path d="m16 16 5 5"/>',
           'menu':'<path d="M2 8h20M2 16h20"/>',
           'bookmark':'<path d="M6 3h12v18l-6-4-6 4z"/>'}
    return '<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'+paths[k]+'</svg>'

def page(path,active,title,desc,body,cover='assets/photos/share.jpg',schema=None,klass='',canonical=None,absolute=False,noindex=False):
    prefix=base+'/' if absolute else '../'*path.count('/')
    path_url=base+('/' if path=='index.html' else '/'+path)
    canon=base+'/'+canonical if canonical else path_url
    name=CFG['brand']
    brand=f'<a class="logo" href="{prefix}index.html" lang="en">{e(name)}</a>'
    header=''
    for slug,label in NAV.items():
        current=' aria-current="page"' if slug==active else ''
        header+=f'<a{current} href="{prefix}{slug}.html">{e(label)}</a>'
    ld=[{'@context':'https://schema.org','@type':'WebSite' if path=='index.html' else 'WebPage','name':title,'url':canon,'description':desc,'inLanguage':'zh-CN','author':{'@type':'Person','name':AUTHOR}}]
    if path!='index.html':
        crumb=[('首页',base+'/')]
        if path!=active+'.html' and not canonical:crumb.append((NAV[active],base+'/'+active+'.html'))
        crumb.append((title,canon))
        ld.append({'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':n,'name':label,'item':target}for n,(label,target) in enumerate(crumb,1)]})
    if schema:
        for item in schema if isinstance(schema,list) else [schema]:
            ld.append(dict({'@context':'https://schema.org','url':canon},**item))
    data=json.dumps(ld,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    full=e(title+' · '+name)
    robots='<meta name="robots" content="noindex,follow">' if noindex else ''
    kind='article' if active=='blog' and prefix else 'website'
    extra=f'<meta property="article:published_time" content="{e(schema["datePublished"])}">' if kind=='article' else ''
    pages[path]=f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{full}</title><meta name="description" content="{e(desc)}"><meta name="author" content="{AUTHOR}">{robots}
<meta name="referrer" content="strict-origin-when-cross-origin"><meta name="theme-color" content="#f4f3ef">
<link rel="canonical" href="{e(canon)}"><link rel="alternate" type="application/rss+xml" title="{e(name)} RSS" href="{prefix}rss.xml">
<meta property="og:type" content="{kind}"><meta property="og:locale" content="zh_CN"><meta property="og:site_name" content="{e(name)}">
<meta property="og:title" content="{full}"><meta property="og:url" content="{e(canon)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{e(base+'/'+cover)}"><meta property="og:image:alt" content="{e(title)}"><meta name="twitter:card" content="summary_large_image">{extra}
<link rel="icon" href="{prefix}assets/mark.svg"><link rel="stylesheet" href="{prefix}assets/style.css?v=22"><script defer src="{prefix}assets/blog.js?v=22"></script>
<script type="application/ld+json">{data}</script></head>
<body class="{klass}"><a href="#main" class="skip">跳到正文</a><header><div class="wrap bar">{brand}
<nav id="nav" aria-label="主导航">{header}</nav><div class="tools"><a href="{prefix}blog.html#query" aria-label="搜索文章">{svg('search')}</a><a class="feed" aria-label="订阅 RSS" href="{prefix}feed.html">{svg('rss')}</a><button id="menu" aria-label="切换导航" aria-expanded="false" aria-controls="nav">{svg('menu')}</button></div></div></header>
<main id="main">{body}</main>
<footer><div class="wrap"><div>{brand}<p>© {year} 悲情大菠萝</p></div>{credit_block(body,prefix,cover)}<div class="footlinks"><a href="{prefix}about.html#contact">联系我</a><a href="{prefix}about.html#credits">图像来源</a><a href="{prefix}privacy.html">隐私说明</a><a href="{prefix}feed.html">RSS 订阅</a><a href="#main">回到顶部</a></div></div></footer></body></html>
"""
def entry_cover(p):
    real=p['cover'].startswith('assets/images/')
    kicker='原创插图' if real else '主题配图'
    return cover(p['cover'],p['title']+' · '+kicker,kicker)
def article_list(items,home=False):
    result=''
    for p in items:
        dt=p['date'].replace('-','.')
        brief=p['summary']
        if len(brief)>84:brief=brief[:82].rstrip('，。')+'…'
        result+=f"""<article data-post="{p['slug']}" class="entry"><div class="entry-side"><time datetime="{p['date']}">{dt}</time>{entry_cover(p)}</div>
<div><h{3 if home else 2}><a href="{p['path']}">{e(p['title'])}</a></h{3 if home else 2}><p>{e(brief)}</p><div class="meta">{e(p['category'])} <span>·</span> {p['minutes']} 分钟阅读</div></div></article>"""
    return '<div class="entries">'+result+'</div>'

def homepage():
    lines=e(CFG['title']).replace('，','，<br class="mobile">',1)
    stuff=''.join(f'<a href="projects/{x["id"]}.html"><strong>{e(x["title"])}</strong><span>{e(x["background"])}</span>{status(x["status"])}</a>' for x in projects[:4])
    subtitle=e(CFG["subtitle"]).replace("，以及",'，<br>以及')
    page("index.html","index",CFG['title'],CFG['description'],f"""
<section class="hero"><picture><source media="(max-width:650px)" srcset="assets/photos/shore-mobile.webp">
<img src="assets/photos/shore.webp" fetchpriority="high" alt="薄雾下的潮滩，远处有一个独自行走的人"></picture>
<div class="wrap"><div class="hero-copy"><div class="byline"><i></i>悲情大菠萝 <span>PERSONAL JOURNAL</span></div>
<h1>{lines}</h1><p>{subtitle}</p>
<div class="actions">{link('blog.html','阅读文章','btn')}{link('projects.html','查看作品','btn ghost')}</div></div></div>
<a class="credit" href="about.html#credits">Photograph by Graddes</a></section>
<div class="wrap narrow"><section class="block">{section('最近的思考','Latest writing',link('blog.html','全部文章'))}{article_list(posts[:4],True)}</section>
<section class="block">{section('正在做的事情','In progress',link('projects.html','全部项目'))}<div class="ongoing">{photo('desk','黄昏窗边的一张书桌')}<div>{stuff}</div></div></section>
<section class="block">{section('我能提供什么','Services')}<div class="two"><article><h3>企业服务</h3><p>如果同一张报价单要录入三遍，我愿意先陪你走一遍流程，再决定哪里值得改。</p>{link('services.html','了解企业服务')}</article>
<article><h3>多管局 · 干事小王</h3><p>电脑数码、AI 部署、智能硬件、创意拍摄、驾驶陪练咨询与生活照护。清远、广州线下，全国线上。</p><p class="cat-pills"><a href="personal-services.html?cat=电脑与数码#directory">数码技术</a> · <a href="personal-services.html?cat=AI%20教学与技术服务#directory">AI 技术</a> · <a href="personal-services.html?cat=智能硬件#directory">智能硬件</a> · <a href="personal-services.html?cat=文案、设计与内容创作#directory">创意制作</a> · <a href="personal-services.html?cat=汽车与摩托车#directory">驾驶服务</a> · <a href="personal-services.html?cat=宠物照护#directory">生活服务</a></p>{link('personal-services.html','进入多管局服务目录')}</article></div></section>
<section class="block about-strip"><div><h2>关于这个空间</h2><p>{e(CFG['intro'])}</p>{link("about.html","认识我")}&emsp;{link("about.html#contact","联系我")}</div>{photo('fog','雾中安静的远山')}</section></div>""",klass="home")


def blog():
    cats=[p['category'] for p in posts]+[c for c in ['生活与思考','成为自己的FDE','企业AI落地','历史工程实践','AI实践与独立开发','AI时代的自我审视'] if any(c in p['tags'] for p in posts)]
    tags=[tag for p in posts for tag in p['tags']]
    body=f"""<div class="wrap narrow">{heading('Journal','博客','写下亲手做过的事，也留一些位置给尚未想明白的问题。',link("rss.xml","RSS 订阅"))}
<form id="filters" class="filter"><label class="search">{svg('search')}<input type="search" id="query" aria-label="搜索标题或正文" placeholder="搜索标题或正文"></label><select id="category" aria-label="按栏目筛选">{opts(cats,"全部栏目")}</select><select id="tag" aria-label="按标签筛选">{opts(tags,"全部标签")}</select><select id="sort" aria-label="按时间排序">{opts(['最新在前','最早在前'])}</select><button type="reset">重置</button></form>
<p class="hint" id="count" role="status">共 {len(posts)} 篇文章</p>{article_list(posts)}</div>"""
    page('blog.html','blog','博客 · 文章与随笔','搜索悲情大菠萝的个人随笔、AI 自我审视、工程实践与企业 AI 落地记录。',body)
    for n,p in enumerate(posts):
        title=p['title']
        headings=[]
        def anchor(m):
            k=len(headings)+1
            headings.append(f'<a href="#s{k}">{m[2]}</a>')
            return f'<h{m[1]} id="s{k}">{m[2]}</h{m[1]}>'
        text=re.sub(r'<h([23])>(.*?)</h\1>',anchor,bodies[p['slug']])
        toc='<details class="toc"><summary>文章目录 · '+str(len(headings))+' 节</summary>'+''.join(headings)+'</details>' if headings else ''
        neighbours=''
        for j,label in ((n+1,'上一篇'),(n-1,'下一篇')):
            if 0<=j<len(posts):
                nxt=posts[j]
                neighbours+=f'<a href="{nxt["slug"]}.html"><span>{label}</span>{e(nxt["title"])}</a>'
        others=[x for x in posts if x!=p]
        def score(x):return 3*(x["category"]==p["category"])+len(set(x["tags"])&set(p["tags"]))+len(set(x["title"])&set(p["title"]))/10
        related=''.join(link(x['slug']+'.html',x['title'],'related') for x in sorted(others,key=score,reverse=True)[:2])
        social=''.join(link(x['url'],'抖音'+x['kind']+' · '+x['title'],'related') for x in media if x['post']==p['slug'])
        tags=''.join(link('../blog.html?tag='+tag,'# '+tag,'tag') for tag in p['tags'])
        body=f"""<div class="progress" aria-hidden="true"></div><article class="reader"><div class="eyebrow"><a href="../blog.html">博客</a>　 /　 {e(p['category'])}</div>
<h1>{e(title)}</h1><div class="meta">{AUTHOR}　·　<time datetime="{p['date']}">{p['date'].replace('-','.')}</time>　·　{p['minutes']} 分钟阅读</div>
{toc}<div class="prose">{text}</div><div class="tags">{tags}</div><div class="actions">{link('../rss.xml','RSS 订阅')}<button id="copy" class="line">复制文章链接</button><span id="copy-state" role="status"></span></div><div class="neighbours">{neighbours}</div><h2>延伸阅读</h2>{related}{social}</article>"""
        schema={'@type':'BlogPosting','headline':title,'datePublished':p['date'],'dateModified':p['updated'],'author':{'@type':'Person','name':AUTHOR,'url':base+'/about.html'},'articleSection':p['category'],'image':base+'/'+p['cover'],'description':p['summary'],'mainEntityOfPage':p['url'],'publisher':{'@type':'Organization','name':CFG['brand']}}
        page(p['path'],'blog',p.get('seo_title') or title,p.get('seo_description') or p['summary'],body,p['cover'],schema,'reading')
        page_lastmod[p['path']]=p['updated']

def reference(slug,prefix=''):
    if slug not in index:return ''
    return link(prefix+index[slug]['path'],index[slug]['title'],'related')
def work():
    tiles=''
    for p in projects:
        sid=p['id']
        tiles+=f"""<article class="tile"><a href="projects/{sid}.html">{photo(p['cover'],p['title']+' · 主题配图')}<div>{status(p['status'])}<h2>{e(p['title'])}</h2><p>{e(p['background'])}</p></div></a></article>"""
        detail=''.join('<h2>'+s+'</h2><p>'+e(p[k])+'</p>'for k,s in [('background','项目背景'),('problem','遇到的问题'),('method','解决方式'),('result','实际成果'),('next','接下来')])
        body=f"""<article class="reader"><div class="eyebrow">{link('../projects.html','项目')}&emsp;{status(p['status'])}</div><h1>{e(p['title'])}</h1><div class="prose">{detail}</div><h2>公开记录</h2>{reference(p['post'],'../') or '<p>暂未发布相关文章。</p>'}</article>"""
        page(f'projects/{sid}.html','projects',p['title'],p['problem']+p['result'],body,'assets/photos/'+p['cover']+'.webp')
    page('projects.html','projects','项目与实践','从 Personal AIOS 到 SeekAtlas，再到身边的自动化实践。',f'<div class="wrap narrow">{heading("Selected work","项目","从工作台到工程现场。这里写下问题从哪里来，做到了哪一步。")}<div class="tiles">{tiles}</div></div>')
    experiments=''
    for p in labs:
        trial=link(p['url'],'开始体验','btn') if p['url'] and p['status']=='已使用' and url(p['url']) else ''
        experiments+=f'<article class="labrow" id="{p["id"]}"><div>{status(p["status"])}　v{e(p["version"])}</div><div><h2>{e(p["title"])}</h2><p>{e(p["detail"])}</p>{reference(p["post"])}{trial}</div></article>'
    page('lab.html','lab','实验室','可复查的个人实验记录，涉及写作排版、资料备份和报价核算。',f'<div class="wrap narrow">{heading("Field notes","实验室","记录一次试验、一个意外，或一个仍值得追问的结果。")}{experiments}</div>')
    playlist=''
    for m in media:
        label='原封面' if m['cover']=='douyin-essay' else '主题封面'
        visual=cover('assets/photos/'+m['cover']+'.webp',m['title']+' · '+label,m['kind']+' · '+label)
        playlist+=f"""<article class="film" data-kind="{e(m['kind'])}"><div>{visual}</div><div><div class="meta">{e(m['kind'])}　 /　 抖音　 {e(m['time'])}</div><h2><a href="{url(m['url'])}">{e(m['title'])}</a></h2><div class="actions">{link(m['url'],"在抖音查看")}{link(index[m["post"]]["path"],"关联文章") if m['post'] in index else ""}</div></div></article>"""
    page('videos.html','videos','视频与图文','悲情大菠萝在抖音发布的视频、长文章和博客延伸阅读。',f"""<div class="wrap narrow">{heading('On screen','视频与图文','抖音原作与延伸阅读。有原发布封面的用原封面，其余按主题配图重新排版。')}<div class="switch">{''.join(f'<button aria-pressed="{str(i==0).lower()}">{x}</button>' for i,x in enumerate(['全部','视频','图文']))}</div>{playlist}<p id="empty" role="status" hidden>暂无这一类作品。</p></div>""")


def save_button(sid):
    return f'<button class="save" type="button" data-save="{sid}" aria-pressed="false" aria-label="加入待选清单">{svg("bookmark")}</button>'
def service_data(s):
    return {'@type':'Service','name':s['title'],'description':s['detail'],'serviceType':s['category'],'provider':{'@type':'Person','name':AUTHOR if s['type']=='企业' else '多管局干事小王'},'areaServed':(['广州','清远'] if '线下' in s['mode'] else [])+(['全国线上'] if '线上' in s['mode'] else [])}
def services():
    groups={}
    by_id={s['id']:s for s in catalog}
    business=''
    bizschema=[]
    for s in catalog:
        sid=s['id']
        if s['type']=='个人':
            groups.setdefault(s['category'],[]).append(s)
            continue
        action=cta(sid,'咨询这个项目') if s['status']!='暂停' else '暂不受理'
        business+=f"""<details id="{sid}"><summary>{e(s['title'])}<small>{e(s['delivery'])}</small></summary><p>{e(s['detail'])}</p><p>{e(s['billing'])}　·　{e(s['mode'])}</p>{action}</details>"""
        bizschema.append(service_data(s))
    page('services.html','services','企业服务 · 业务诊断与数字化','面向中小企业的 AI 应用诊断、FDE、非标数字化、办公自动化与独立声光电技术咨询。',f"""<div class="wrap narrow">{heading('For business','企业服务','把每天最耽误时间的那一步，拿出来一起看看。',cta('enterprise','企业咨询'))}
<div class="biz-intro">{photo('desk','日落时分的工作台',False)}<div><h2>从一张报价单开始</h2><p>销售在聊天记录里找型号，采购翻旧表核对成本，最后又有人把数字抄一遍。这样的事，每天要花你多久？</p><p>我会先和实际操作的人走一遍流程，估算改动的价值，再约定交付物和验收方法。部分 GEO 项目由合作方参与实施，会在报价前说明分工。</p></div></div>
{section('可以一起解决的问题','Scope')}<div class="business">{business}</div><section class="block flow"><h2>从需求到验收</h2><ol>{''.join('<li>'+x+'</li>' for x in ['了解需求','判断可行性','明确交付和报价','实施','验收'])}</ol><div class="actions">{cta("enterprise","发起企业咨询")}{link('personal-services.html','个人帮忙请找多管局')}</div></section></div>""",schema=bizschema)
    grid=''
    for group,items in groups.items():
        for s in items:
            sid=s['id']
            st=s['status']
            t=e(s['title'])
            file=f'help/{sid}.html'
            area=s.get('area') or {'线上':'全国线上远程交付','线下':'清远市区、广州线下','线上及线下':'清远、广州线下，全国线上'}[s['mode']]
            grid+=f"""<article data-service="{sid}" data-cat="{e(group)}" data-mode="{e(s['mode'])}" data-terms="{e(s.get('keywords','')+' '+s['detail']+' '+area)}"><div><p class="meta">{e(group)}　·　{e(s['mode'])}</p><h3><a href="{file}">{t}</a></h3><small>{e(s['billing'])}　/　{e(st)}</small></div>{save_button(sid)}</article>"""
            act_label='提交意向' if st in ('意向征集','筹备中') else ('提交咨询' if st=='仅咨询' else '提交需求')
            act=link('../inquiry.html?service='+sid,act_label,'btn') if st!='暂停' else '<strong>暂不接收新需求</strong>'
            xianyu_url=s.get('xianyu_url','')
            xianyu_link=f'<a class="line" href="{url(xianyu_url)}" rel="noopener" target="_blank">闲鱼商品页</a>' if xianyu_url else ''
            tiers=s.get('pricing_tiers') or [s['billing']]
            tiers_html=''.join(f'<li>{e(tier)}</li>' for tier in tiers)
            process_steps=s.get('process') or ['沟通需求','确认报价','执行服务','验收完成']
            process_html=''.join(f'<li>{e(step)}</li>' for step in process_steps)
            faqs=s.get('faqs') or []
            faqs_html=''.join(f'<details class="faq-item"><summary>{e(f["q"])}</summary><p>{e(f["a"])}</p></details>' for f in faqs)
            rel_ids=[r for r in (s.get('related_ids') or []) if r in by_id]
            rel_html=''.join(f'<a href="{r}.html">{e(by_id[r]["title"])}</a>' for r in rel_ids)
            path='enterprise-ai-nonstandard-automation' if sid.startswith(('i','b')) else 'cognitive-boundary-ai'
            more=reference(path,'../') if sid[0] in 'iba' else link('../about.html#contact','其他联系方式')
            desc=f'{s["title"]}（{area}）。{s["detail"]} 收费参考：{s["billing"]}。由多管局干事小王提供。'
            faq_schema={'@type':'FAQPage','mainEntity':[{'@type':'Question','name':f['q'],'acceptedAnswer':{'@type':'Answer','text':f['a']}} for f in faqs]} if faqs else None
            svc_schema=[service_data(s)]+([faq_schema] if faq_schema else [])
            detail_body=f"""<div class="reader service-detail">
<div class="eyebrow">{link('../personal-services.html#directory','多管局 · 服务目录')}　/　<span>{e(group)}</span></div>
<article id="{sid}" class="detail detail-single">
<div class="meta">{e(area)}　 /　 {e(s['delivery'])}　 /　 {e(st)}</div>
<h1>{t}</h1>
<p class="lead">{e(s['detail'])}</p>
<div class="actions">{act}{save_button(sid)}{xianyu_link}</div>
<section class="detail-section"><h2>服务内容与适用人群</h2><p>{e(s['note'])}</p><p><strong>适用人群：</strong>{e(s.get('audience','有相关需求并希望由本人直接对接确认的个人或小微团队。'))}</p></section>
<section class="detail-section"><h2>服务区域与方式</h2><p><strong>服务方式：</strong>{e(s['mode'])}</p><p><strong>覆盖区域：</strong>{e(area)}</p></section>
<section class="detail-section"><h2>收费标准与报价说明</h2><ul class="tier-list">{tiers_html}</ul><p class="billing">参考标准：{e(s['billing'])}，动工前双方确认最终费用与交付范围。</p></section>
<section class="detail-section flow"><h2>服务流程</h2><ol>{process_html}</ol></section>
<section class="detail-section"><h2>交付与售后说明</h2><p>{e(s.get('after_sales','按双方确认标准交付，支持约定范围内的微调与答疑。'))}</p></section>
<section class="detail-section"><h2>常见问题 FAQ</h2><div class="faq-list">{faqs_html}</div></section>
<section class="detail-section"><h2>相关服务推荐</h2><div class="related-services">{rel_html}<a href="../personal-services.html#directory">查看全部多管局服务</a></div></section>
</article>
<div class="actions">{link('../personal-services.html#notice','预约须知')}{link('../services.html','企业服务')}</div>{more}</div>"""
            page(file,'personal-services',f'{s["title"]} · {group} · 多管局干事小王',desc,detail_body,cover=s.get('cover_image','assets/photos/bike.webp'),schema=svc_schema,klass='personal')
    page('personal-services.html','personal-services','多管局 · 干事小王 · 找我帮忙','多管局干事小王亲自接单。涵盖数码技术、AI 技术、智能硬件、创意制作、驾驶咨询与生活照护。清远、广州线下，全国线上。',f"""
<div class="wrap narrow"><section class="bureau"><div><div class="byline"><i></i> 多管局干事小王</div><h1>多管局</h1><h2>生活里那些不知道该找谁帮忙的事，可以来问问小王。</h2><p>我出售自己的时间，也提供自己掌握的技能。清远、广州线下，全国线上，能力范围内的事情都可以聊聊。</p><div class="actions">{link('#directory','浏览服务','btn')}{link('#notice','预约须知')}</div></div>{photo('bike','墙下停着一辆单车，阳光落在地面上',False)}</section>
<section id="directory">{section('服务目录','Directory','<button class="line" id="saved" aria-pressed="false">待选清单 (0)</button>')}
<form id="finder" class="filter"><label class="search">{svg('search')}<input id="need" type="search" aria-label="搜索服务" placeholder="试试「喂猫」「修电脑」「MicroDuck」"></label><select id="group" aria-label="服务分类">{opts(groups.keys(),'全部分类')}</select><select id="mode" aria-label="服务方式"><option value="">线上与线下</option><option value="线上">仅限线上</option><option value="线下">包含线下</option></select><button type="reset">重置</button></form>
<div class="hint" id="count" role="status">共 {sum(map(len,groups.values()))} 项服务</div><div class="directory">{grid}</div></section>
<section id="notice" class="block flow"><h2>预约须知</h2><p>我在空闲时间亲自接单。请提前说明事项、时间和大致区域，按小时、按天、按项目或实际工作量报价。双方确认后再安排，提交需求不代表预约成功。</p>
<p>广州、清远可约线下，线上可面向全国。驾驶培训、陪练及收费代驾仅接受需求咨询，资质、保险与责任核实前不安排。智能硬件（如 MicroDuck 机器鸭）目前处于意向征集阶段，实机验证及授权完成前暂不收款。陪诊与宠物照护不涉及诊疗和医疗决定。</p>
<figure class="qr-card"><img src="assets/images/wechat-qr.png" alt="微信联系二维码" loading="lazy"><figcaption>微信扫码联系 · 备注来意</figcaption></figure>
<div class="actions">{cta("personal","说说其他需求")}{link('services.html','企业项目咨询')}</div></section></div>""",cover='assets/photos/bike.webp',klass='personal')
    choices=''
    for typ,gid,default in [('个人','personal','其他个人需求'),('企业','enterprise','综合企业咨询')]:
        choices+=f'<optgroup label="{typ}"><option value="{gid}" data-mode="线上及线下">{default}</option>'
        for s in catalog:
            if s['type']==typ and s['status']!='暂停':
                choices+=f'<option value="{s["id"]}" data-mode="{e(s["mode"])}" data-state="{e(s["status"])}">{e(s["title"])}</option>'
        choices+='</optgroup>'
    endpoint=CFG['endpoint']
    form=f"""<form id="inquiry" data-endpoint="{url(endpoint) if endpoint else ''}" method="post" action="inquiry.html" hidden>
<label>服务类别<select required name="service">{choices}</select></label><div id="scope" role="status"></div>
<label>具体需求<textarea name="detail" rows="4" placeholder="想做什么？目前遇到了什么问题？" required minlength="8" maxlength="800"></textarea></label>
<div class="pair"><label>服务方式<select name="mode">{opts(['线上','线下'])}</select></label><label>城市或大致区域<input name="area" required maxlength="40" placeholder="如广州天河，勿填门牌号"></label></div>
<div class="pair"><label>期望时间<input name="when" required maxlength="60" placeholder="如周六下午或时间可商量"></label><label>预算范围（选填）<input name="budget" maxlength="40" placeholder="可协商"></label></div>
<label>联系方式<input name="contact" autocomplete="off" required minlength="4" maxlength="90" placeholder="大陆手机号、英文开头的微信号或邮箱"></label>
<label hidden>留空<input name="company_url" tabindex="-1" autocomplete="off"></label>
<label class="choice"><input name="consent" type="checkbox" required>我同意将以上信息交给本人联系、评估和处理本次需求。资料通过境外托管服务加密保存，可通过抖音私信申请更正或删除。</label>
<button type="submit" class="btn">确认提交</button></form><div id="receipt" role="status" tabindex="-1"></div>"""
    page('inquiry.html','personal-services','提交需求 · 多管局与企业咨询','无需注册。说明事项、服务方式、大致区域和期望时间，确认后再安排。',f"""<div class="reader"><div class="eyebrow">Contact</div><h1>说说你的需求</h1><p>仅用于沟通与报价。请勿填写身份证、详细住址、银行卡、病历、密码或客户机密。提交后需另行确认时间和费用。</p>{form if endpoint else '<p>暂未开放在线提交，请通过下方联系方式沟通。</p>'}<p class="fallback">也可以微信扫码联系，或通过{link(CFG["contact"],"抖音私信「悲情大菠萝」")}联系。请说明是找小王帮忙，还是咨询企业项目。</p><figure class="qr-card"><img src="assets/images/wechat-qr.png" alt="微信联系二维码" loading="lazy"><figcaption>微信扫码联系 · 多管局干事小王</figcaption></figure></div>""")


def about():
    credits={}
    for x in load('credits').values():
        credits[x['url']]=link(x['url'],x['author'])
    channel=CFG.get('channels',{}).get('shipinhao') or {}
    ship=f'，也可以在视频号「{e(channel.get("handle",""))}」留言' if channel.get('enabled') else ''
    page('about.html','about','关于我 · 悲情大菠萝',CFG['intro'],f"""<article class="reader">
<div class="eyebrow">About</div><h1>我是悲情大菠萝。</h1><p>{e(CFG['intro'])}</p>{photo("cliff","薄雾中的海崖和潮水",False)}
<div class="prose"><h2>从现场开始</h2><p>我有十余年实体工程与商业项目经验。做声光电时，图纸上画得再漂亮，也要到现场听一听，走到最后一排，看那里的人能看见什么。</p><p>现在我带着这个习惯做独立开发，试着让 AI 解决一些具体的麻烦。我也想知道，当工具真的为我省下时间，我会把这些时间留给什么？</p>
<h2>关于 NexoLife.</h2><p>这里存放我的文章、作品和实验记录。写作时用「悲情大菠萝」这个名字。空闲时，我也以「多管局干事小王」的身份提供个人时间和技能服务。</p>
<h2 id="contact">联系我</h2><p>微信扫码添加联系，也可通过{link(CFG["contact"],"抖音私信 · 悲情大菠萝")}{ship}。</p><figure class="qr-card"><img src="assets/images/wechat-qr.png" alt="微信联系二维码" loading="lazy"><figcaption>微信扫码联系 · 备注来意</figcaption></figure><div class="actions">{link('services.html','企业服务','btn')}{link('personal-services.html','找我帮忙','btn ghost')}</div>
<h2 id="credits">图像来源</h2><p>首页摄影来自 {link(load("credits")["shore.webp"]["url"],"Graddes")}。本刊采用 {link("https://unsplash.com/license","Unsplash License")} 授权的作品，按版面做尺寸适配。摄影作者包括</p><p>{'、'.join(credits.values())}。</p>
<p>历史文章和抖音图文封面沿用原发布素材，插图不作为实拍记录。项目和视频配图用于表达主题。</p></div></article>""")
    legacy={
        'cooperation':('合作与联系','从一次具体的交流开始。','企业流程梳理、非标数字化、技术顾问或独立项目合作，欢迎附上希望解决的问题、时间和预期交付物。','services.html','了解企业服务'),
        'lighting-av':('独立声光电技术顾问','开业前，先把场地看清楚。','从项目定位、点位规划、设备清单与预算到现场联调和验收，分别核对灯光、音响、LED 显示与控制的配合。可提供技术咨询、采购协助和验收建议。','articles/bar-av-lighting-delivery.html','阅读工程复盘'),
        'portfolio':('工程与技术作品集','从图纸到可以使用的工具。','参与过商业娱乐空间声光电项目的需求对接、方案深化、预算核算、施工协调和联调验收。现在也把流程拆解的经验用于报价模型、内容工作台和公开线索整理。','projects.html','查看完整项目'),
        'ai-solutions':('AI 与流程优化','哪里值得引入 AI？','先检查现有表格、操作顺序和例外情况。规则明确的部分可以用公式和脚本，文字提取、归纳等环节再选用模型。每个结果都要有人核对。','articles/enterprise-ai-nonstandard-automation.html','阅读数字化实践'),
        'future-lab':('未来产业研究室','把想法放回现实里验证。','早期的工程经验、AI 认知边界和 GEO 观察都收录在博客。正在尝试的工作方式和小工具记录在实验室。','lab.html','进入实验室')}
    for slug,(title,subtitle,desc,href,label) in legacy.items():
        if href.startswith('articles/') and Path(href).stem not in index:
            href,label='blog.html','浏览文章'
        page(slug+'.html',LEGACY_PAGES[slug],title,desc,f'<div class="reader"><div class="eyebrow">NexoLife.</div><h1>{title}</h1><h2>{subtitle}</h2><p>{desc}</p><div class="actions">{link(href,label,"btn")}{link("about.html#contact","联系我")}{link("blog.html","全部文章")}</div></div>')

def notfound():
    body=f"""<div class="reader"><div class="eyebrow">404</div><h1>这一页不存在。</h1><p>链接可能已经移动，或者从未存在。可以从下面几个入口继续。</p>
<div class="actions">{link(base+'/','回到首页','btn')}{link(base+'/blog.html','浏览文章')}{link(base+'/services.html','企业服务')}</div></div>"""
    page('404.html','index','页面不存在 · NexoLife.','你访问的页面不存在。',body,absolute=True,noindex=True)
def privacy():
    body=f"""<div class="reader"><div class="eyebrow">Privacy</div><h1>隐私与数据说明</h1>
<div class="prose"><h2>这个站点收集什么</h2><p>浏览页面不写入 Cookie，也不加载第三方统计或广告脚本。访问日志由托管平台按其政策保留。</p>
<h2>提交需求时</h2><p>你在「提交需求」表单填写的内容会发送到本人的表单接收服务并加密保存，只用于联系、评估和安排这一次需求。请勿填写身份证、详细住址、银行卡、病历、密码或客户机密。</p>
<p>表单数据通过境外托管服务保存，提交即表示你知晓这一点。可以通过抖音私信申请查看、更正或删除。</p>
<h2>外部链接</h2><p>文章和作品里的抖音、Unsplash 等外部链接，由对应平台按其隐私政策处理。</p>
<h2>图像</h2><p>摄影作品来自 Unsplash，作者与许可列在页脚的「图片来源」。文章插图与抖音封面沿用原发布素材。</p>
<h2>联系</h2><p>{link('about.html#contact','微信扫码联系')}，或{link(CFG['contact'],'抖音私信 · 悲情大菠萝')}。</p></div></div>"""
    page('privacy.html','about','隐私与数据说明 · NexoLife.','这个站点收集什么、表单数据如何保存，以及如何申请更正或删除。',body)

def feed_page():
    rows=''.join(f'<article class="entry"><div class="entry-side"><time datetime="{e(p["date"])}">{e(p["date"].replace("-","."))}</time></div><div><h2><a href="{p["path"]}">{e(p["title"])}</a></h2><p>{e(p["summary"])}</p><div class="meta">{e(p["category"])} <span>·</span> {p["minutes"]} 分钟阅读</div></div></article>' for p in posts)
    body=f"""<div class="reader"><div class="eyebrow">RSS Feed</div><h1>RSS 订阅</h1><p>如果你平时使用 Follow、NetNewsWire、Feedly 或 Reeder 等阅读器，可以复制下面的订阅地址，第一时间获取新文章更新。</p>
<div class="feed-box"><p><strong>订阅地址（RSS 2.0）：</strong></p><p><code>{e(base)}/rss.xml</code></p><div class="actions"><a class="btn" href="rss.xml">打开原始 XML 源</a><a class="line" href="blog.html">浏览全部文章</a></div></div>
<h2>最近更新的文章</h2><div class="entries">{rows}</div></div>"""
    page('feed.html','blog','RSS 订阅 · NexoLife.','NexoLife. 个人杂志的 RSS 2.0 订阅地址与最近文章更新列表。',body)

def listing(name):
    records=load(name)
    ids=[x['id'] for x in records]
    if len(ids)!=len(set(ids)) or any(not re.fullmatch('[a-z0-9-]+',x) for x in ids):raise ValueError('invalid or duplicate id')
    return [x for x in records if x.get('status')!='隐藏']
def build(site,export=None):
    global base,posts,pages,projects,catalog,labs,media,bodies,index,year,page_lastmod
    base=site.rstrip('/')
    url(base)
    if set(NAV) != set('index blog projects lab videos services personal-services about'.split()):raise ValueError('invalid navigation')
    url(CFG['contact'])
    pages,posts,bodies,index,sources,page_lastmod={},[],{},{},[],{}
    for source in sorted((ROOT/'content/posts').glob('*.md')):
        meta,body=read_post(source)
        if meta['author']!=AUTHOR or meta.get('status')!='published':raise ValueError('Private or unapproved source in public directory')
        slug=meta['slug']
        if slug in index:raise ValueError('duplicate slug')
        path='articles/'+slug+'.html'
        rendered=markdown(body,meta['title'])
        bodies[slug]=rendered
        text=plain(rendered)
        count=len(re.findall(r'[\u3400-\u9fff]|[a-zA-Z0-9]+',text))
        cover=meta.get('cover','assets/photos/share.jpg')
        if not re.fullmatch('assets/[a-zA-Z0-9_./-]+',cover) or '..' in cover or not (ROOT/cover).is_file():raise ValueError('cover')
        p=dict(meta,minutes=max(1,(count+349)//350),path=path,url=base+'/'+path,text=text,cover=cover,cover_url=base+'/'+cover)
        posts.append(p)
        index[slug]=p
        sources.append((source,{'file':'posts/'+source.name,'article_path':path,'metadata':meta}))
    posts.sort(key=lambda p:p['date'],reverse=True)
    year=max([p['date'][:4]for p in posts]+['2026'])
    projects,labs,media=map(listing,('projects','experiments','media'))
    catalog=sorted(listing('services'),key=lambda s:int(s['order']))
    homepage()
    blog()
    work()
    services()
    about()
    notfound()
    privacy()
    feed_page()
    for path,html in pages.items():write(ROOT/path,html)
    for subdir in ('articles','help','projects'):
        for path in (ROOT/subdir).glob('*.html'):
            if path.relative_to(ROOT).as_posix() not in pages and 'assets/mark.svg' in path.read_text():
                path.unlink()
    sitemap=ET.Element('urlset',xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in pages:
        if path=='404.html':continue
        n=ET.SubElement(sitemap,'url')
        ET.SubElement(n,'loc').text=base+'/'+('' if path=='index.html' else path)
        if path in page_lastmod:ET.SubElement(n,'lastmod').text=page_lastmod[path]
    rss=ET.Element('rss',version='2.0')
    ch=ET.SubElement(rss,'channel')
    for k,v in dict(title=CFG['brand']+' · '+AUTHOR,link=base+'/',description=CFG['description'],language='zh-CN').items():ET.SubElement(ch,k).text=v
    for p in posts:
        item=ET.SubElement(ch,'item')
        for k,v in dict(title=p['title'],link=p['url'],guid=p['url'],description=p['summary'],category=p['category'],pubDate=format_datetime(datetime.fromisoformat(p['date']).replace(tzinfo=timezone.utc),usegmt=True)).items():ET.SubElement(item,k).text=v
    for filename,tree in [('rss.xml',rss),('sitemap.xml',sitemap)]:
        ET.indent(tree)
        write(ROOT/filename,ET.tostring(tree,encoding='unicode')+'\n')
    write(ROOT/'robots.txt',f'User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n')
    host=urlsplit(base).netloc
    if host and not host.endswith('.github.io'):
        write(ROOT/'CNAME',host+'\n')
    write(ROOT/'search-index.json',dump(posts))
    write(ROOT/'availability.json',dump({s['id']:s['mode'] for s in catalog if s['status']!='暂停'}))
    print(len(pages),'pages,',len(posts),'articles,',len(catalog),'services')
    if export:
        for source,record in sources:write(export/record['file'],source.read_text())
        write(export/'manifest.json',dump(dict(version=1,site_url=base,posts=[r for _,r in sources])))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--site-url',default=os.environ.get('SITE_URL') or DEFAULT_URL)
    parser.add_argument('--export',type=Path)
    args=parser.parse_args()
    build(args.site_url,args.export)
