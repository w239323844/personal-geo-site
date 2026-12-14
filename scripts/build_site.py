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
DEFAULT_URL = 'https://nexolife.top'
AUTHOR = '王国栋（悲情大菠萝）'
SITE_TITLE = f'{AUTHOR}的 AI 公开资产中心'
NAV = dict(zip(
    ('index', 'blog', 'projects', 'lab', 'videos', 'services', 'personal-services', 'about'),
    ('首页', '博客', '项目', '实验室', '视频作品', '企业服务', '找我帮忙', '关于我'),
))
LEGACY_PAGES = {
    'lighting-av': 'services', 'portfolio': 'projects', 'ai-solutions': 'projects',
    'cooperation': 'about', 'future-lab': 'lab',
}
LEGACY_POSTS = {
    'personal-aios-reality': ('个人AIOS', ['Personal AIOS', '工作流']),
    'cognitive-boundary-ai': ('AI实践', ['AI认知边界', '人工复核']),
    'geo-and-ai-custom-industry': ('企业AI落地', ['GEO', '数字化实践']),
    'bar-av-lighting-delivery': ('声光电工程', ['商业空间', '项目交付']),
}


def write(path, content):
    if not path.exists() or path.read_text(encoding='utf-8') != content:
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
            if urlsplit(url).scheme.lower() in ('', 'http', 'https', 'mailto', 'tel') and '\\' not in url:
                parts.append(f'<a href="{escape(url)}">{escape(label)}</a>')
            else:
                parts.append(escape(part))
    return ''.join(parts)


BLOCK = re.compile(r'^(#{1,6})\s+(.+)$|^(-{3,})$|^(\d+\.|[-+*])\s+(.+)$|^>\s?(.*)$|^```|^!\[([^\]]*)\]\(([^\s)]+)\)\s*$')


def markdown(body, title):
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
            alt_text = escape(match[7])
            img_url = match[8]
            if urlsplit(img_url).scheme.lower() in ('', 'http', 'https') and '\\' not in img_url:
                cap = f'<figcaption>{alt_text}</figcaption>' if alt_text else ''
                result.append(f'<figure class="article-figure"><img src="{escape(img_url)}" alt="{alt_text}" loading="lazy">{cap}</figure>')
            else:
                result.append(f'<p>{escape(line)}</p>')
    if kind == 'pre':
        raise ValueError('Unclosed Markdown code fence')
    return '\n'.join(result)


class ArticleParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.summary = ''
        self.data = []
        self.body = []
        self.in_main = self.in_json = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'main':
            self.in_main = True
        elif tag == 'meta' and attrs.get('name') == 'description':
            self.summary = attrs.get('content', '')
        elif tag == 'script' and attrs.get('type') == 'application/ld+json':
            self.in_json = True

    def handle_endtag(self, tag):
        if tag == 'main':
            self.in_main = False
        elif tag == 'script':
            self.in_json = False

    def handle_data(self, data):
        if self.in_json:
            self.data.append(data)
        elif self.in_main and data.strip():
            self.body.append(data.strip())


def header(active, prefix=''):
    links = []
    for name, label in NAV.items():
        current = ' class="active" aria-current="page"' if name == active else ''
        links.append(f'<a href="{prefix}{name}.html"{current}>{label}</a>')
    return (
        '<header><div class="nav-wrap">\n'
        f'  <a class="brand" href="{prefix}index.html">悲情大菠萝<span> / AI 实践</span></a>\n'
        '  <nav aria-label="主导航">\n    ' + '\n    '.join(links) + '\n  </nav>\n</div></header>'
    )


def update_shell(html, active, canonical, prefix=''):
    html = re.sub(r'<header>.*?</header>', lambda _: header(active, prefix), html, count=1, flags=re.S)
    html = re.sub(r'^[ \t]*<link rel="canonical"[^>]*>\n?', '', html, flags=re.M)
    return html.replace('</head>', f'  <link rel="canonical" href="{escape(canonical)}">\n</head>', 1)


def post_page(post, body):
    title, summary, url, author = (escape(post[key]) for key in ('title', 'summary', 'url', 'author'))
    data = {
        '@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': post['title'],
        'description': post['summary'], 'inLanguage': 'zh-CN', 'url': post['url'],
        'mainEntityOfPage': post['url'], 'datePublished': post['date'],
        'dateModified': post['updated'], 'author': {'@type': 'Person', 'name': post['author']},
        'articleSection': post['category'], 'keywords': post['tags'],
    }
    cover_meta = ''
    if post.get('cover_url'):
        data['image'] = post['cover_url']
        cover_meta = f'\n  <meta property="og:image" content="{escape(post["cover_url"])}">'
    structured = dump(data).replace('<', '\\u003c')
    published, updated = post['date'], post['updated']
    tags = '、'.join(map(escape, post['tags']))
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}｜悲情大菠萝</title>
  <meta name="description" content="{summary}">
  <link rel="stylesheet" href="../assets/style.css">
  <meta property="og:type" content="article">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{summary}">
  <meta property="og:url" content="{url}">{cover_meta}
  <meta property="article:published_time" content="{published}">
  <meta property="article:modified_time" content="{updated}">
  <script type="application/ld+json">{structured}</script>
</head>
<body>
<header></header>
<main class="reading">
  <p><a href="../blog.html">返回博客</a></p>
  <article>
    <div class="hero">
      <h1>{title}</h1>
      <p class="lead">{summary}</p>
      <p class="byline">{author} · 发布于 <time datetime="{published}">{published}</time> · 更新于 <time datetime="{updated}">{updated}</time></p>
      <p class="byline">来源：{escape(post['source'])} · 分类：{escape(post['category'])} · 标签：{tags}</p>
    </div>
    <div class="article-body">
{body}
    </div>
  </article>
</main>
<footer>{escape(AUTHOR)}</footer>
</body>
</html>
'''


def cards(posts):
    return '\n'.join(
        f'<article class="card" data-post="{escape(p["slug"])}">'
        f'<p class="meta-line"><time datetime="{p["date"]}">{p["date"]}</time> · {escape(p["category"])}</p>'
        f'<h3><a href="{escape(p["path"])}">{escape(p["title"])}</a></h3>'
        f'<p>{escape(p["summary"])}</p><p class="tags">{escape(" · ".join(p["tags"]))}</p></article>'
        for p in posts
    )


def replace_block(html, key, content):
    start, end = f'<!-- {key}:start -->', f'<!-- {key}:end -->'
    if html.count(start) != 1 or html.count(end) != 1:
        raise ValueError(f'Missing or duplicate template markers: {key}')
    before, rest = html.split(start, 1)
    _, after = rest.split(end, 1)
    return f'{before}{start}\n{content}\n{end}{after}'


def build(base, export):
    posts, pages, sources = [], {}, []
    for slug, (category, tags) in LEGACY_POSTS.items():
        path = f'articles/{slug}.html'
        html = (ROOT / path).read_text(encoding='utf-8')
        article = ArticleParser(html)
        meta = json.loads(''.join(article.data))
        posts.append(dict(slug=slug, path=path, url=f'{base}/{path}', title=meta['headline'],
                          date=meta['datePublished'], author=meta['author']['name'], summary=article.summary,
                          category=category, tags=tags, text=' '.join(article.body)))
        pages[path] = update_shell(html, 'blog', f'{base}/{path}', '../')
    slugs = set(LEGACY_POSTS)
    for source in sorted((ROOT / 'content/posts').glob('*.md')):
        meta, body = read_post(source)
        slug = meta['slug']
        if slug in slugs:
            raise ValueError(f'Duplicate or reserved slug: {slug}')
        slugs.add(slug)
        path = f'articles/{slug}.html'
        public_fields = ('slug', 'title', 'date', 'updated', 'author', 'category', 'tags', 'summary', 'source')
        post = {key: meta[key] for key in public_fields}
        if meta.get('cover'):
            cover_rel = meta['cover'].lstrip('/')
            post['cover_url'] = f'{base}/{cover_rel}' if not cover_rel.startswith(('http://', 'https://')) else cover_rel
        post['source'] = re.sub(r'（关联 Personal AIOS 选题 mem_[a-z0-9]+）', '', post['source'])
        html_body = markdown(body, post['title'])
        post.update(path=path, url=f'{base}/{path}', text=' '.join(unescape(re.sub(r'<[^>]+>', ' ', html_body)).split()))
        pages[path] = update_shell(post_page(post, html_body), 'blog', post['url'], '../')
        posts.append(post)
        sources.append((source, {'file': f'posts/{source.name}', 'article_path': path, 'metadata': meta}))
    posts.sort(key=lambda p: p['slug'])
    posts.sort(key=lambda p: p['date'], reverse=True)

    for name, active in {**{name: name for name in NAV}, **LEGACY_PAGES}.items():
        path = f'{name}.html'
        canonical = f'{base}/' if name == 'index' else f'{base}/{path}'
        html = update_shell((ROOT / path).read_text(encoding='utf-8'), active, canonical)
        if name == 'index':
            html = replace_block(html, 'latest-posts', cards(posts[:3]))
        elif name == 'blog':
            html = replace_block(html, 'all-posts', cards(posts))
        pages[path] = html

    sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    dates = {p['path']: p.get('updated', p['date']) for p in posts}
    for path in sorted(pages):
        record = ET.SubElement(sitemap, 'url')
        ET.SubElement(record, 'loc').text = f'{base}/' if path == 'index.html' else f'{base}/{path}'
        if path in dates:
            ET.SubElement(record, 'lastmod').text = dates[path]

    rss = ET.Element('rss', version='2.0')
    channel = ET.SubElement(rss, 'channel')
    for key, value in dict(title=SITE_TITLE, link=f'{base}/',
                           description='AI 实践、个人 FDE 与企业 AI 落地', language='zh-CN').items():
        ET.SubElement(channel, key).text = value
    for post in posts:
        item = ET.SubElement(channel, 'item')
        for key, value in dict(title=post['title'], link=post['url'], guid=post['url'],
                               description=post['summary'], category=post['category'],
                               pubDate=format_datetime(datetime.fromisoformat(post['date']).replace(tzinfo=timezone.utc), usegmt=True)).items():
            ET.SubElement(item, key).text = value
    for path, html in pages.items():
        write(ROOT / path, html)
    for path, tree in [('sitemap.xml', sitemap), ('rss.xml', rss)]:
        ET.indent(tree, space='  ')
        write(ROOT / path, ET.tostring(tree, encoding='utf-8', xml_declaration=True).decode() + '\n')
    write(ROOT / 'robots.txt', f'User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n')
    write(ROOT / 'search-index.json', dump(posts))
    print(f'Built {len(pages)} HTML pages and {len(posts)} indexed articles ({len(sources)} Markdown, {len(LEGACY_POSTS)} legacy).')
    if export:
        (export / 'posts').mkdir(parents=True, exist_ok=True)
        for source, record in sources:
            target = export / record['file']
            if source.resolve() != target.resolve():
                shutil.copyfile(source, target)
        write(export / 'manifest.json', dump({
            'version': 1, 'site_url': base, 'posts': [record for _, record in sources],
        }))
        print(f'Exported {len(sources)} Markdown sources and manifest.json to {export}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-url', default=os.environ.get('SITE_URL') or DEFAULT_URL)
    parser.add_argument('--export', type=Path, metavar='DIR')
    args = parser.parse_args()
    base = args.site_url.rstrip('/')
    url = urlsplit(base)
    if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.query or url.fragment:
        parser.error('--site-url must be an HTTP(S) base URL without credentials, query or fragment')
    build(base, args.export)


if __name__ == '__main__':
    main()
