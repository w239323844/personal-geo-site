#!/usr/bin/env python3
"""Check the static site for private AIOS references and broken local links."""
import ipaddress
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

sys.dont_write_bytecode = True
from build_site import LEGACY_PAGES, NAV, ROOT, read_post

SIGNATURES = ('mem'+'_','ob'+'y_', 'service'+'_role', 'supabase'+'.co','Bearer'+' ', '-----BEGIN'+' PRIVATE', '/Us'+'ers/', 'creden'+'tial=', 'sk'+'-proj-', 'github'+'_pat_')
stop=os.getenv('NX_STOPWORDS')
if stop:
    SIGNATURES+=tuple(v.strip() for v in Path(stop).read_text().splitlines() if v.strip())
PRIVATE_PATH = re.compile(
    r'(?:^|[\s"\'=:>/(])/?(?:api/(?:internal|private|aios|mcp)(?:[/\s"\'<)]|$)'
    r'|(?:internal|private|aios)/(?:api|mcp)(?:[/\s"\'<)]|$)'
    r'|(?:rest|auth|storage|functions)/v1(?:[/\s"\'<)]|$))', re.I,
)
HTTP_URL = re.compile(r'(?:https?:)?//([^\s/<>"\'()]+)', re.I)
URL_KEYS = {'url', 'path', 'href', 'src', 'link', 'canonical', 'mainentityofpage', '@id'}


class LinkParser(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links = []
        self.anchors = set()
        self.structured = []
        self.in_json = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in ('href', 'src', 'poster', 'action', 'formaction', 'cite', 'data'):
            if attrs.get(key) and (key != 'data' or tag == 'object'):
                self.links.append(attrs[key])
        if attrs.get('id'):
            self.anchors.add(attrs['id'])
        if tag == 'a' and attrs.get('name'):
            self.anchors.add(attrs['name'])
        if tag == 'meta' and attrs.get('property') in ('og:url', 'og:image', 'og:video', 'og:audio'):
            self.links.append(attrs.get('content', ''))
        if attrs.get('srcset'):
            self.links.extend(
                match[1] for match in re.finditer(r'(?:^|,\s*)((?:data:[^\s]+|[^,\s]+))', attrs['srcset'])
            )
        self.in_json = tag == 'script' and attrs.get('type') == 'application/ld+json'

    def handle_endtag(self, tag):
        if tag == 'script':
            self.in_json = False

    def handle_data(self, data):
        if self.in_json:
            self.structured.append(data)


def json_links(value):
    if isinstance(value, list):
        for member in value:
            yield from json_links(member)
    elif isinstance(value, dict):
        for key, member in value.items():
            if key.lower() in URL_KEYS and isinstance(member, str):
                yield member
            else:
                yield from json_links(member)


def private_host(host):
    if not host:
        return False
    host = host.lower().rstrip('.')
    if host == 'localhost' or host.endswith(('.localhost', '.local', '.internal', '.lan', '.corp', '.test')):
        return True
    if '.' not in host and ':' not in host:
        return True
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return False


def local_target(ref, origin, base):
    url = urlsplit(ref.strip())
    if url.scheme and url.scheme not in ('http', 'https'):
        return None
    if url.netloc or url.scheme:
        if url.netloc.lower() != base.netloc.lower():
            return None
        path = unquote(url.path)
        prefix = unquote(base.path.rstrip('/'))
        if prefix and path != prefix and not path.startswith(prefix + '/'):
            return None
        relative = path[len(prefix):].lstrip('/')
        target = ROOT / relative
    elif not url.path:
        target = origin
    else:
        path = unquote(url.path)
        target = ROOT / path.lstrip('/') if path.startswith('/') else origin.parent / path
    if target.is_dir():
        target = target / 'index.html'
    return target.resolve(), unquote(url.fragment)


def verify():
    errors = []
    expected = {f'{name}.html' for name in (*NAV, *LEGACY_PAGES)}
    expected.add('inquiry.html')
    expected.update({'availability.json',
                     'sitemap.xml', 'rss.xml', 'robots.txt', 'search-index.json'})
    for source in sorted((ROOT / 'content/posts').glob('*.md')):
        try:
            meta, _ = read_post(source)
            expected.add(f'articles/{meta["slug"]}.html')
        except ValueError as exc:
            errors.append(str(exc))
    for name in sorted(expected):
        path = ROOT / name
        if not path.is_file() or not path.stat().st_size:
            errors.append(f'{name}: missing or empty')

    files = []
    for directory, subdirs, names in os.walk(ROOT):
        subdirs[:] = sorted(d for d in subdirs if d != '.git')
        files.extend(Path(directory) / name for name in sorted(names)
                     if Path(name).suffix.lower() in ('.html', '.json', '.xml', '.md', '.svg', '.py', '.js', '.css', '.txt'))
    robots = ROOT / 'robots.txt'

    base = urlsplit('')
    if robots.is_file():
        sitemap = re.search(r'^Sitemap:\s*(\S+)$', robots.read_text(encoding='utf-8'), re.M | re.I)
        if sitemap:
            base = urlsplit(urljoin(sitemap[1], './'))
        else:
            errors.append('robots.txt: missing sitemap directive')

    links, anchors = [], {}
    for path in files:
        name = path.relative_to(ROOT)
        if not path.is_file():
            continue
        try:
            raw = path.read_text(encoding='utf-8')
            if not raw.strip():
                errors.append(f'{name}: empty document')
            decoded = unescape(unquote(raw.replace('\\/', '/')))
            decoded = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), decoded)
            for signature in SIGNATURES:
                if signature.lower() in decoded.lower():
                    errors.append(f'{name}: prohibited data')
            if path.suffix not in ('.py','.css','.js') and (PRIVATE_PATH.search(decoded) or any(
                private_host(urlsplit('//' + match[1]).hostname)
                for match in HTTP_URL.finditer(decoded) if not match[1].startswith(',')
            )):
                errors.append(f'{name}: private endpoint')
            suffix = path.suffix.lower()
            if suffix == '.html':
                parsed = LinkParser(raw)
                anchors[path.resolve()] = parsed.anchors
                refs = parsed.links
                for data in parsed.structured:
                    refs.extend(json_links(json.loads(data)))
            elif suffix == '.json':
                refs = list(json_links(json.loads(raw)))
            elif suffix == '.xml':
                refs = []
                for node in ET.fromstring(raw).iter():
                    if node.tag.rsplit('}', 1)[-1] in ('loc', 'link', 'guid') and node.text:
                        refs.append(node.text)
                    refs.extend(value for key, value in node.attrib.items()
                                if key.lower() in URL_KEYS)
            else:
                refs = [sitemap[1]] if path==robots and sitemap else []
            links.extend((path, ref) for ref in refs if ref.strip())
        except (OSError, ValueError, ET.ParseError) as exc:
            errors.append(f'{name}: could not validate document ({exc})')

    for path in (ROOT/'assets').rglob('*'):
        if not path.is_file():continue
        if path.suffix not in {'.css','.js','.jpg','.png','.webp','.svg'}:
            errors.append('Unreviewed asset type')
        if path.suffix in {'.jpg','.webp','.png'}:
            raw=path.read_bytes()
            if any(marker in raw for marker in (b'Exif\x00',b'EXIF',b'eXIf',b'xmpmeta',b'Photoshop 3.0')) or any(t.encode() in raw for t in SIGNATURES if len(t)>5):
                errors.append(f'{path.name}: metadata requires review')
        if any(x.lower() in path.name.lower() for x in SIGNATURES):errors.append('prohibited filename')
    checked = 0
    for path, ref in links:
        try:
            target = local_target(ref, path, base)
        except ValueError:
            errors.append(f'{path.relative_to(ROOT)}: invalid link {ref!r}')
            continue
        if target is None:
            continue
        checked += 1
        file, fragment = target
        if (ROOT not in file.parents or not file.is_file()
                or (fragment and file in anchors and fragment not in anchors[file])):
            errors.append(f'{path.relative_to(ROOT)}: broken local link {ref!r}')

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f'Isolation check passed: {len(files)} files scanned, {checked} local links verified, 0 flagged matches, 0 broken links.')
    return 0


if __name__ == '__main__':
    raise SystemExit(verify())
