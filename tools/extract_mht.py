"""Extract MIME parts and identifiable GitHub source text from saved MHT pages.

Never execute extracted scripts. Outputs are for inspection only.
"""
import email, json, re, hashlib, mimetypes
from email import policy
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlparse, unquote

OUT=Path("mht-extracted")
OUT.mkdir(exist_ok=True)
class GithubHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.script=False
        self.buf=[]
        self.payloads=[]
    def handle_starttag(self, tag, attrs):
        if tag=="script" and dict(attrs).get("type")=="application/json":
            self.script=True
            self.buf=[]
    def handle_data(self, data):
        if self.script:self.buf.append(data)
    def handle_endtag(self, tag):
        if tag=="script" and self.script:
            self.script=False
            try:self.payloads.append(json.loads("".join(self.buf)))
            except ValueError:pass
def find_lines(x):
    if isinstance(x,dict):
        lines=x.get("rawLines")
        if isinstance(lines,list) and lines and all(isinstance(y,str) for y in lines):
            yield lines
        for v in x.values():yield from find_lines(v)
    elif isinstance(x,list):
        for v in x:yield from find_lines(v)
report=[]
for archive in sorted(Path("data").glob("*.mht")):
    name=archive.name.split(" at main")[0].removeprefix("pvzh-deck-api_")
    dest=OUT/re.sub(r"[^a-zA-Z0-9_.-]","_",name)
    dest.mkdir(exist_ok=True)
    msg=email.message_from_bytes(archive.read_bytes(),policy=policy.default)
    entry={"archive":archive.name,"mime_parts":0,"images":[],"source_candidates":[],"errors":[]}
    for i,part in enumerate(msg.walk()):
        if part.is_multipart():continue
        entry["mime_parts"]+=1
        try:
            payload=part.get_payload(decode=True)
            if not payload:continue
            kind=part.get_content_type()
            loc=str(part.get("Content-Location",""))
            if kind.startswith("image/"):
                suffix=mimetypes.guess_extension(kind) or ".bin"
                base=Path(unquote(urlparse(loc).path)).name
                base=re.sub(r"[^a-zA-Z0-9_.-]","_",base)[:120]
                if not base or "." not in base:base=f"image-{i}{suffix}"
                filename=f"{i:04d}-{base}"
                (dest/filename).write_bytes(payload)
                entry["images"].append({"file":filename,"source":loc,"bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest()})
            elif kind=="text/html":
                html=payload.decode(part.get_content_charset() or "utf-8",errors="replace")
                (dest/f"page-{i}.html").write_text(html,encoding="utf-8")
                parser=GithubHTML()
                parser.feed(html)
                for j,lines in enumerate(line for obj in parser.payloads for line in find_lines(obj)):
                    filename=f"candidate-{i}-{j}-{name}"
                    (dest/filename).write_text("\n".join(lines)+"\n",encoding="utf-8")
                    entry["source_candidates"].append({"file":filename,"lines":len(lines)})
        except Exception as e:entry["errors"].append(str(e))
    report.append(entry)
(OUT/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
for e in report:print(e["archive"],"parts:",e["mime_parts"],"images:",len(e["images"]),"source candidates:",len(e["source_candidates"]),"errors:",len(e["errors"]))
