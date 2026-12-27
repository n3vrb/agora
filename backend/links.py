"""Fetch one public web page for a table, without letting the address reach the local network."""
from __future__ import annotations

from html.parser import HTMLParser
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
import zlib

MAX_URL_LENGTH = 2000
MAX_TEXT_BYTES = 5 * 1024 * 1024
MAX_PDF_BYTES = 50 * 1024 * 1024
MAX_REDIRECTS = 5
TIMEOUT = 15
DEADLINE = 45
USER_AGENT = 'Mozilla/5.0 (compatible; LinkReader/1.0)'
_PORTS = {'http': 80, 'https': 443}
_NAT64 = (ipaddress.ip_network('64:ff9b::/96'), ipaddress.ip_network('64:ff9b:1::/48'))


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split('%', 1)[0])
    except ValueError:
        return False
    if ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or any(ip in net for net in _NAT64)
                            or int(ip) >> 32 == 0):
        return False
    return ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                                 or ip.is_reserved or ip.is_unspecified)


def _port_allowed(scheme: str, port: int) -> bool:
    return port == _PORTS[scheme]


def normalize(url: str) -> str:
    """Validate an address and return it in one canonical ASCII form."""
    if not isinstance(url, str):
        raise ValueError('link_invalid')
    url = url.strip()
    if not url or len(url) > MAX_URL_LENGTH or any(ord(c) <= 32 or ord(c) == 127 or c == '\\' for c in url):
        raise ValueError('link_invalid')
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        if scheme not in _PORTS or '@' in parts.netloc or not parts.hostname:
            raise ValueError('link_invalid')
        host = parts.hostname.rstrip('.')
        if ':' not in host:
            host = host.encode('idna').decode('ascii').lower()
        port = parts.port or _PORTS[scheme]
    except (ValueError, UnicodeError):
        raise ValueError('link_invalid') from None
    if not host or not _port_allowed(scheme, port):
        raise ValueError('link_invalid')
    netloc = f'[{host}]' if ':' in host else host
    if port != _PORTS[scheme]:
        netloc += f':{port}'
    safe = "!#$%&'()*+,/:;=?@[]-._~"
    return urlunsplit((scheme, netloc, quote(parts.path or '/', safe=safe), quote(parts.query, safe=safe), ''))


def _resolve(host: str, port: int) -> str:
    """Return one address of host, only when every address it has is public."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        raise ValueError('link_failed') from error
    addresses = [item[4][0] for item in found]
    if not addresses:
        raise ValueError('link_failed')
    if not all(_is_public(address) for address in addresses):
        raise ValueError('link_private')
    # IPv4 first: many home networks announce IPv6 addresses they cannot route.
    return sorted(addresses, key=lambda a: ':' in a)[0]


class _Pinned(http.client.HTTPConnection):
    """Connect to the address that was checked, so a second DNS answer cannot redirect the request."""

    def __init__(self, host, port, address, secure):
        super().__init__(host, port, timeout=TIMEOUT)
        self.address, self.secure = address, secure
        self.default_port = 443 if secure else 80

    def connect(self):
        sock = socket.create_connection((self.address, self.port), self.timeout)
        if self.secure:
            try:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)
            except BaseException:
                sock.close()
                raise
        self.sock = sock


def _shutdown(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _request(url: str, end: float) -> tuple[int, dict, bytes]:
    parts = urlsplit(url)
    secure = parts.scheme == 'https'
    port = parts.port or _PORTS[parts.scheme]
    address = _resolve(parts.hostname, port)
    conn = _Pinned(parts.hostname, port, address, secure)
    watchdog = None
    try:
        conn.connect()
        watchdog = threading.Timer(max(0.1, end - time.monotonic()), _shutdown, [conn.sock])
        watchdog.daemon = True
        watchdog.start()
        conn.request('GET', parts.path + (f'?{parts.query}' if parts.query else ''), headers={
            'User-Agent': USER_AGENT, 'Accept': 'text/html,application/xhtml+xml,text/plain,application/pdf;q=0.9',
            'Accept-Encoding': 'identity', 'Connection': 'close',
        })
        response = conn.getresponse()
        headers = {k.lower(): v for k, v in response.getheaders()}
        if response.status != 200:
            return response.status, headers, b''
        kind = headers.get('content-type', '').split(';')[0].strip().lower()
        limit = MAX_PDF_BYTES if kind in ('application/pdf', 'application/octet-stream') else MAX_TEXT_BYTES
        encoding = headers.get('content-encoding', 'identity').strip().lower()
        if encoding not in ('', 'identity', 'gzip', 'x-gzip', 'deflate'):
            raise ValueError('link_failed')
        unpack = zlib.decompressobj(47) if encoding not in ('', 'identity') else None
        chunks, size = [], 0
        while True:
            block = response.read1(65536)
            if not block:
                break
            if unpack:
                block = unpack.decompress(block, limit + 1 - size)
                if unpack.unconsumed_tail:
                    raise ValueError('link_failed')
            size += len(block)
            if size > limit or time.monotonic() > end:
                raise ValueError('link_failed')
            chunks.append(block)
        if time.monotonic() > end or response.length:
            raise ValueError('link_failed')
        return 200, headers, b''.join(chunks)
    except (OSError, http.client.HTTPException, zlib.error) as error:
        raise ValueError('link_failed') from error
    finally:
        if watchdog:
            watchdog.cancel()
        conn.close()


# Never text a reader sees.
_INVISIBLE = frozenset({'script', 'style', 'noscript', 'template', 'svg', 'canvas', 'iframe'})
# Controls and page furniture.
_FURNITURE = frozenset({'nav', 'aside', 'footer', 'menu', 'button', 'select', 'label', 'textarea', 'dialog'})
_FURNITURE_ROLES = frozenset({'navigation', 'menu', 'menubar', 'toolbar', 'search', 'banner', 'contentinfo',
                              'complementary', 'dialog'})
_FURNITURE_CLASSES = frozenset({'mw-editsection', 'mw-jump-link', 'navbox', 'sr-only', 'visually-hidden',
                                'catlinks', 'printfooter', 'wb-langlinks-edit', 'siteSub'})
# Blocks that are dropped when they are mostly short links: menus, language lists, contents, related links.
_LINK_BLOCKS = frozenset({'ul', 'ol', 'dl', 'div', 'section', 'table'})
_VOID = frozenset({'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track',
                   'wbr', 'param', 'keygen'})
_HEADINGS = frozenset({'h1', 'h2', 'h3', 'h4', 'h5', 'h6'})
_BLOCKS = _HEADINGS | frozenset({
    'address', 'article', 'aside', 'blockquote', 'br', 'caption', 'dd', 'div', 'dl', 'dt', 'figcaption', 'figure',
    'footer', 'header', 'hr', 'li', 'main', 'nav', 'ol', 'p', 'pre', 'section', 'table', 'tr', 'ul',
})
MAX_DEPTH = 200


class _Node:
    __slots__ = ('tag', 'attrs', 'children', 'closed', 'skip', 'length', 'linked', 'links')

    def __init__(self, tag, attrs=None):
        self.tag, self.attrs, self.children = tag, attrs or {}, []
        self.closed = self.skip = False
        self.length = self.linked = self.links = 0


class _Reader(HTMLParser):
    """Build a small tree that survives void, unclosed and stray tags."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.social_title = [], ''
        self.root = _Node('')
        self.nodes, self.stack = [self.root], [self.root]
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        values = {key: value or '' for key, value in attrs}
        if tag == 'title' and all(node.tag != 'svg' for node in self.stack):
            self.in_title = True
            return
        if tag == 'meta' and values.get('property') == 'og:title':
            self.social_title = values.get('content', '')
        # A new list item, paragraph or cell ends the previous one.
        ends = {'li': ('li',), 'p': ('p',), 'tr': ('tr', 'td', 'th'), 'td': ('td', 'th'), 'th': ('td', 'th'),
                'dt': ('dt', 'dd'), 'dd': ('dt', 'dd'), 'option': ('option',)}.get(tag, ())
        while self.stack[-1].tag in ends:
            self.stack.pop().closed = True
        node = _Node(tag, values)
        self.stack[-1].children.append(node)
        self.nodes.append(node)
        if tag not in _VOID and len(self.stack) < MAX_DEPTH:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
            return
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                self.stack[index].closed = True
                del self.stack[index:]
                return

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        else:
            self.stack[-1].children.append(data.replace('\x01', ''))


def _is_furniture(node: _Node) -> bool:
    attrs = node.attrs
    style = attrs.get('style', '').replace(' ', '').lower()
    return (node.tag in _FURNITURE or attrs.get('role', '').lower() in _FURNITURE_ROLES
            or 'hidden' in attrs or attrs.get('aria-hidden', '').lower() == 'true'
            or 'display:none' in style or 'visibility:hidden' in style
            or not _FURNITURE_CLASSES.isdisjoint((*attrs.get('class', '').split(), attrs.get('id', ''))))


def _measure(reader: _Reader, strict: bool) -> None:
    """Decide what to skip, children before parents."""
    for node in reversed(reader.nodes):
        node.length = node.linked = node.links = 0
        header = []
        for child in node.children:
            if isinstance(child, str):
                node.length += len(child.strip())
            elif not child.skip:
                node.length += child.length
                node.linked += child.linked
                node.links += child.links
        if node.tag == 'a':
            node.linked, node.links = node.length, 1
        # A tag that was never closed would take the rest of the page with it, so it is not skipped.
        node.skip = node.tag in _INVISIBLE
        if not strict or node.skip or not node.closed:
            continue
        if _is_furniture(node) and node.tag not in ('html', 'body', 'main', 'article'):
            node.skip = True
        elif node.tag == 'form':
            node.skip = node.length - node.linked < 500  # some sites wrap the whole page in a form
        elif node.tag == 'header':
            header = [c for c in node.children if not isinstance(c, str)]
            # Keep the headings and prose of an article header; drop its menus and tool links.
            if node.links >= 3 and not any(c.tag in _HEADINGS or c.tag == 'p' for c in header):
                node.skip = not any(n.tag in _HEADINGS for n in _descendants(node))
        elif node.tag in _LINK_BLOCKS and node.links >= 4:
            node.skip = node.linked > 0.65 * node.length and node.linked / node.links < 80


def _descendants(node: _Node):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(c for c in current.children if not isinstance(c, str))


def _render(top: _Node) -> str:
    parts, stack = [], [(top, False)]
    while stack:
        item, pre = stack.pop()
        if isinstance(item, str):
            if item == '\n':
                parts.append('\n')
            elif pre:  # code keeps its line breaks and indentation
                parts.append(''.join(f'\x01{line}\n' for line in item.split('\n') if line.strip()))
            else:
                parts.append(re.sub(r'\s+', ' ', item))
            continue
        if item.skip:
            continue
        if item.tag in _BLOCKS:
            parts.append('\n')
            stack.append(('\n', False))
        elif item.tag in ('td', 'th'):
            parts.append(' | ')
        stack.extend((child, pre or item.tag == 'pre') for child in reversed(item.children))
    text, previous_code = '', False
    for line in ''.join(parts).split('\n'):
        code = '\x01' in line
        line = line.replace('\x01', '').rstrip() if code else re.sub(r' {2,}', ' ', line).strip(' |')
        if not line:
            continue
        if text:
            text += '\n' if code and previous_code else '\n\n'
        text += line
        previous_code = code
    return text


def _main_text(reader: _Reader) -> str:
    _measure(reader, strict=True)
    live, stack = [], [reader.root]
    while stack:
        node = stack.pop()
        if node.skip:
            continue
        live.append(node)
        stack.extend(c for c in node.children if not isinstance(c, str))
    mains = [n for n in live if n.tag == 'main' or n.attrs.get('role') == 'main']
    articles = [n for n in live if n.tag == 'article']
    best = max(mains, key=lambda n: n.length, default=articles[0] if len(articles) == 1 else None)
    text = _render(best) if best is not None else ''
    if len(text) < 250:
        text = _render(reader.root)
    if len(text) < 200:  # filtering left too little of a long page: take everything visible
        _measure(reader, strict=False)
        everything = _render(reader.root)
        if len(everything) > 1000:
            text = everything
    return text


def _decode(data: bytes, content_type: str) -> str:
    match = (re.search(r'charset\s*=\s*"?([\w.-]+)', content_type, re.I)
             or re.search(r'<meta[^>]+charset\s*=\s*["\']?([\w.-]+)', data[:4096].decode('latin-1'), re.I))
    try:
        return data.decode(match.group(1) if match else 'utf-8-sig', errors='replace')
    except (LookupError, ValueError):
        return data.decode('utf-8', errors='replace')


def read_html(data: bytes, content_type: str = '') -> tuple[str, str]:
    reader = _Reader()
    try:
        reader.feed(_decode(data, content_type))
        reader.close()
    except (ValueError, AssertionError, RecursionError):
        pass
    text = _main_text(reader)
    title = ' '.join((reader.social_title or ''.join(reader.title)).split())
    return title[:200], text


def fetch(url: str) -> dict:
    """Return {url, title, kind: 'pdf'|'text', raw} for one public page."""
    first = current = normalize(url)
    end = time.monotonic() + DEADLINE
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, data = _request(current, end)
        if status in (301, 302, 303, 307, 308):
            try:
                current = normalize(urljoin(current, headers.get('location', '').strip()))
            except ValueError as error:
                raise ValueError('link_failed') from error
            continue
        if status != 200:
            raise ValueError('link_failed')
        content_type = headers.get('content-type', '')
        kind = content_type.split(';')[0].strip().lower()
        host = urlsplit(current).hostname
        if data.startswith(b'%PDF-'):
            name = urlsplit(current).path.rsplit('/', 1)[-1]
            return dict(url=first, title=name or host, kind='pdf', raw=data)
        if kind in ('text/html', 'application/xhtml+xml') or (not kind and b'<html' in data[:2000].lower()):
            title, text = read_html(data, content_type)
        elif kind.startswith('text/') or kind in ('application/json', 'application/xml'):
            title, text = '', _decode(data, content_type)
        else:
            raise ValueError('link_empty')
        text = text.replace('\x00', '').replace('\f', '\n').strip()
        if not any(c.isalnum() for c in text):
            raise ValueError('link_empty')
        return dict(url=first, title=title or host, kind='text', raw=text.encode('utf-8', errors='replace'))
    raise ValueError('link_failed')
