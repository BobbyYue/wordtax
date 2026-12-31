"""Readability checks for source snapshots; HTTP success alone is insufficient."""
import codecs
import hashlib
from html.parser import HTMLParser
import re


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "head"}:
            self.hidden.append(tag)
        if not self.hidden and tag in {"p", "div", "li", "br", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def inspect(text):
    head = text.strip()[:1500].casefold()
    denied = re.match(r"(?:<[^>]+>\s*)*(?:access denied|request rejected|403 forbidden|forbidden|sign in to continue|请登录后查看|无权访问)", head)
    replacement = text.count("\ufffd") / max(1, len(text))
    controls = sum(ord(c) < 32 and c not in "\t\n\r" for c in text) / max(1, len(text))
    usable = bool(text.strip()) and not denied and replacement < .01 and controls < .01
    reason = "正文为空" if not text.strip() else "返回登录或拒绝访问内容" if denied else "替换字符过多，编码待核" if replacement >= .01 else "二进制控制字符过多，须使用原生读取工具" if controls >= .01 else "正文可读取"
    return {"usable": bool(usable), "reason": reason, "replacement_ratio": replacement,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def decode(raw, header_charset=None):
    meta = re.search(br"charset\s*=\s*[\"']?([\w-]+)", raw[:8192], re.I)
    candidates = (["utf-8-sig"] if raw.startswith(codecs.BOM_UTF8) else []) + ([meta[1].decode("ascii")] if meta else [])
    candidates += [header_charset, "utf-8", "gb18030"]
    seen = set()
    for encoding in candidates:
        if not encoding or encoding.casefold() in seen:
            continue
        seen.add(encoding.casefold())
        try:
            return raw.decode(encoding, errors="strict"), encoding
        except (UnicodeError, LookupError):
            continue
    raise ValueError("No supported strict decoding; retain raw bytes and mark source unavailable")


def extract(raw, header_charset=None):
    signatures = ((b"%PDF-", "PDF"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "OLE/Word"),
                  (b"PK\x03\x04", "ZIP/Office"), (b"\xff\xd8\xff", "JPEG"), (b"\x89PNG", "PNG"))
    for signature, label in signatures:
        if raw.lstrip().startswith(signature):
            raise ValueError(label + " binary source requires native extraction; download success is not readable evidence")
    decoded, encoding = decode(raw, header_charset)
    if re.search(r"<(?:html|body|p|article|div)\b", decoded, re.I):
        parser = Text()
        parser.feed(decoded)
        text = "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())
    else:
        text = decoded
    return text, {**inspect(text), "encoding": encoding, "raw_sha256": hashlib.sha256(raw).hexdigest()}
