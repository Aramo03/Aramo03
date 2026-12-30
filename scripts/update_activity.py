"""Refresh the profile illustration using only public GitHub data."""
from datetime import date, datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen, Request
import json, re, sys

USER = "Aramo03"
ROOT = Path(__file__).resolve().parents[1]
class Calendar(HTMLParser):
    def __init__(self):
        super().__init__(); self.days={}; self.tips={}; self.current=None
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=="td" and a.get("data-date") and a.get("id"):
            self.days[a["id"]]=date.fromisoformat(a["data-date"])
        if tag=="tool-tip" and a.get("for"):
            self.current=a["for"]; self.tips[self.current]=""
    def handle_data(self, text):
        if self.current: self.tips[self.current]+=text
    def handle_endtag(self, tag):
        if tag=="tool-tip": self.current=None

def get(url):
    req=Request(url,headers={"User-Agent":"Aramo03-profile-activity/1.0","Accept-Language":"en-US"})
    with urlopen(req,timeout=25) as response:
        return response.read(2_000_000).decode("utf-8")

def parse(html):
    p=Calendar();p.feed(html); out={}
    for key,day in p.days.items():
        if key not in p.tips: continue
        m=re.match(r"\s*(No|[\d,]+) contributions?\b",p.tips[key])
        if not m: raise ValueError("Unrecognized contribution label")
        out[day]=0 if m[1]=="No" else int(m[1].replace(",",""))
    if not 350<=len(out)<=370:raise ValueError("Incomplete contribution calendar")
    if (max(out)-min(out)).days+1!=len(out):raise ValueError("Calendar gap")
    return out

def render(days,public,date_label):
    total=sum(days.values());active=sum(n>0 for n in days.values());start=min(days);end=max(days)
    first=start-timedelta(days=(start.weekday()+1)%7)
    colors=["#251e35","#4a2b72","#7845ab","#ad70df","#dcabff"]
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="244" viewBox="0 0 960 244" role="img" aria-label="Public GitHub activity: '+str(total)+' contributions, '+str(active)+' active days">','<defs><linearGradient id="card" x2="1" y2="1"><stop stop-color="#201333"/><stop offset="1" stop-color="#14101d"/></linearGradient></defs>','<g font-family="Arial, Helvetica, sans-serif">']
    for i,(n,label) in enumerate([(total,"Contributions / last year"),(public,"Public repositories"),(active,"Active contribution days")]):
        x=i*324
        s+= [f'<rect x="{x+.5}" y=".5" width="311" height="75" rx="10" fill="url(#card)" stroke="#4c3466"/>',f'<text x="{x+17}" y="35" font-size="29" fill="#d5a4ff" font-weight="700">{n}</text>',f'<text x="{x+17}" y="57" font-size="13" fill="#b9a8cb">{label}</text>']
    s+=['<rect x=".5" y="88.5" width="959" height="155" rx="10" fill="#15111f" stroke="#3d2d52"/>','<text x="20" y="112" font-size="14" font-weight="700" fill="#eee8fa">Contribution history</text>',f'<text x="940" y="112" text-anchor="end" font-size="12" fill="#ad9bbb">{start.isoformat()} — {end.isoformat()}</text>']
    for day,n in sorted(days.items()):
        off=(day-first).days;row=off%7;week=off//7;x=22+week*16.9;y=125+row*12
        c=colors[0 if n==0 else 1 if n<=2 else 2 if n<=6 else 3 if n<=12 else 4]
        s.append(f'<rect x="{x:.1f}" y="{y}" width="13" height="10" rx="2" fill="{c}"><title>{day.isoformat()}: {n} contributions</title></rect>')
    s+=['<text x="20" y="230" font-size="11" fill="#ad9bbb">Less</text>']
    for i,c in enumerate(colors):s.append(f'<rect x="{55+i*14}" y="220" width="11" height="11" rx="2" fill="{c}"/>')
    s.append('<text x="130" y="230" fill="#ad9bbb" font-size="11">More</text>')
    s.append(f'<text x="940" y="230" text-anchor="end" fill="#ad9bbb" font-size="11">GitHub public data · snapshot {date_label}</text></g></svg>')
    return "\n".join(s)

def main():
    if len(sys.argv)==3 and sys.argv[1]=="--snapshot":
        data=json.load(open(sys.argv[2]));days={date.fromisoformat(k):int(v) for k,v in data["days"].items()};public=int(data["public_repos"]);label=str(data["date"])
    else:
        days=parse(get("https://github.com/users/"+USER+"/contributions"))
        public=int(json.loads(get("https://api.github.com/users/"+USER))["public_repos"])
        label=datetime.now(timezone.utc).date().isoformat()
    out=ROOT/"assets/activity.svg";tmp=out.with_suffix(".tmp");tmp.write_text(render(days,public,label),encoding="utf-8");tmp.replace(out)
    print(sum(days.values()),sum(v>0 for v in days.values()),public)
if __name__=="__main__":main()
