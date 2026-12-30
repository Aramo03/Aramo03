"""Refresh the profile illustration using only public GitHub data."""
from datetime import date, datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from collections import defaultdict
import json, re, sys, os
import xml.etree.ElementTree as ET

USER="Aramo03"
ROOT=Path(__file__).resolve().parents[1]
class Calendar(HTMLParser):
    def __init__(self):
        super().__init__(); self.days={}; self.tips={}; self.current=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="td" and a.get("data-date") and a.get("id"):
            self.days[a["id"]]=date.fromisoformat(a["data-date"])
        if tag=="tool-tip" and a.get("for"):
            self.current=a["for"];self.tips[self.current]=""
    def handle_data(self,text):
        if self.current:self.tips[self.current]+=text
    def handle_endtag(self,tag):
        if tag=="tool-tip":self.current=None

def get(url):
    headers={"User-Agent":"Aramo03-profile-activity/1.2","Accept-Language":"en-US","Accept":"application/vnd.github+json" if url.startswith("https://api.github.com/") else "text/html"}
    if url.startswith("https://api.github.com/") and os.environ.get("GH_TOKEN"):
        headers["Authorization"]="Bearer "+os.environ["GH_TOKEN"]
    req=Request(url,headers=headers)
    with urlopen(req,timeout=25) as response:
        return response.read(2_000_000).decode("utf-8")

def parse(html):
    p=Calendar();p.feed(html);out={}
    for key,day in p.days.items():
        if key not in p.tips:continue
        m=re.match(r"\s*(No|[\d,]+) contributions?\b",p.tips[key])
        if not m:raise ValueError("Unrecognized contribution label")
        out[day]=0 if m[1]=="No" else int(m[1].replace(",",""))
    if not 350<=len(out)<=370:raise ValueError("Incomplete contribution calendar")
    if (max(out)-min(out)).days+1!=len(out):raise ValueError("Calendar gap")
    return out

def search_commit_count(start,end):
    query=urlencode({"q":f"author:{USER} is:public author-date:{start.isoformat()}..{end.isoformat()}","per_page":1})
    data=json.loads(get("https://api.github.com/search/commits?"+query))
    if data.get("incomplete_results") is not False:raise ValueError("Incomplete public commit search")
    value=data.get("total_count")
    if type(value) is not int or value<0:raise ValueError("Invalid public commit count")
    return value

def public_commits(start,end):
    try:return search_commit_count(start,end)
    except ValueError:
        # Search indexing sometimes reports incomplete results for a large date range.
        mid=start+(end-start)//2
        if mid>=end:raise
        return search_commit_count(start,mid)+search_commit_count(mid+timedelta(days=1),end)

def previous_commit_snapshot(path):
    try:
        root=ET.parse(path).getroot();n=root.find("{http://www.w3.org/2000/svg}metadata[@id='commit-snapshot']")
        if n is None:return None
        x=json.loads(n.text or "")
        if type(x.get("count")) is not int or x["count"]<0:return None
        for k in ("checked","start","end"):date.fromisoformat(x[k])
        return {k:x[k] for k in ("count","checked","start","end")}
    except (OSError,ValueError,KeyError,TypeError,ET.ParseError):return None

def render(days,public,commit_snapshot,date_label):
    commits=commit_snapshot["count"] if commit_snapshot else "—"
    fresh=bool(commit_snapshot and commit_snapshot["checked"]==date_label and commit_snapshot["start"]==min(days).isoformat() and commit_snapshot["end"]==max(days).isoformat())
    detail="Indexed commits on default branches" if fresh else ("Last verified "+commit_snapshot["checked"] if commit_snapshot else "Commit search temporarily unavailable")
    total=sum(days.values());active=sum(n>0 for n in days.values())
    start=min(days);end=max(days);first=start-timedelta(days=(start.weekday()+1)%7)
    colors=["#241a35","#563184","#8650c2","#b77ce7","#e2b5ff"]
    months=defaultdict(int)
    for day,n in days.items():months[(day.year,day.month)]+=n
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="502" viewBox="0 0 960 502" role="img" aria-label="Public GitHub activity dashboard: '+str(total)+' contributions; '+str(commits)+' indexed public commits; '+str(active)+' active days">','<defs><linearGradient id="card" x2="1" y2="1"><stop stop-color="#25143b"/><stop offset="1" stop-color="#100c19"/></linearGradient><linearGradient id="bar" x1="0" y1="1" x2="0" y2="0"><stop stop-color="#6940bd"/><stop offset="1" stop-color="#d8a8ff"/></linearGradient></defs>','<g font-family="Arial, Helvetica, sans-serif">']
    stats=[(total,"Contributions","Public GitHub contribution calendar"),(commits,"Public commits",detail),(public,"Public repositories","Repository inventory"),(active,"Active days","Days with one or more contributions")]
    for i,(num,title,detail) in enumerate(stats):
        x=(i%2)*488;y=(i//2)*97
        s.extend([f'<rect x="{x+.5}" y="{y+.5}" width="471" height="86" rx="12" fill="url(#card)" stroke="#4b3565"/>',f'<text x="{x+18}" y="{y+35}" font-size="33" fill="#dcaeff" font-weight="700">{num}</text>',f'<text x="{x+138}" y="{y+28}" fill="#f3eafa" font-size="19" font-weight="700">{title}</text>',f'<text x="{x+138}" y="{y+54}" fill="#bda8d2" font-size="13">{detail}</text>'])
    s+=['<rect x=".5" y="194.5" width="959" height="307" rx="13" fill="#120e1b" stroke="#47315f"/>','<text x="22" y="221" font-size="17" font-weight="700" fill="#f1e9fa">Contribution history</text>',f'<text x="937" y="221" text-anchor="end" font-size="12" fill="#baa9ce">{start.isoformat()} — {end.isoformat()}</text>']
    # Keep each week a column and each weekday a row. Months label the first week of each month.
    cell=16;dx=16.4;xx=58;yy=251
    seen=set(); last_label_week=-99
    for day in sorted(days):
        week=(day-first).days//7;mk=(day.year,day.month)
        if mk not in seen:
            seen.add(mk)
            if week<52 and week-last_label_week>=2 and (day==start and day.day<=21 or day!=start):
                s.append(f'<text x="{xx+week*dx:.1f}" y="241" fill="#ae9bbf" font-size="10">{day.strftime("%b")}</text>');last_label_week=week
    for row,label in [(1,"Mon"),(3,"Wed"),(5,"Fri")]:
        s.append(f'<text x="24" y="{yy+row*16+11}" fill="#a99abc" font-size="10">{label}</text>')
    for day,n in sorted(days.items()):
        off=(day-first).days;row=off%7;week=off//7;x=xx+week*dx;y=yy+row*16
        c=colors[0 if n==0 else 1 if n<=2 else 2 if n<=6 else 3 if n<=12 else 4]
        s.append(f'<rect x="{x:.1f}" y="{y}" width="13.6" height="13.6" rx="2.8" fill="{c}"><title>{day.isoformat()}: {n} contributions</title></rect>')
    s.append('<text x="24" y="382" font-size="11" fill="#ad9bbb">Less</text>')
    for i,c in enumerate(colors):s.append(f'<rect x="{57+i*15}" y="372" width="12" height="12" rx="2" fill="{c}"/>')
    s+=['<text x="137" y="382" fill="#ad9bbb" font-size="11">More</text>','<line x1="24" y1="394" x2="936" y2="394" stroke="#3c2c4e"/>','<text x="24" y="414" fill="#eee8fa" font-size="14" font-weight="700">Monthly contribution volume</text>']
    mlist=sorted(months.items());step=922/len(mlist);peak=max(max(months.values()),1)
    for i,((year,month),n) in enumerate(mlist):
        x=23+i*step;h=36*n/peak
        s.append(f'<rect x="{x+5:.1f}" y="{466-h:.1f}" width="{step-13:.1f}" height="{max(1,h):.1f}" rx="3" fill="url(#bar)" opacity="{.25 if n==0 else .96}"/>')
        s.append(f'<text x="{x+step/2:.1f}" y="{460-h:.1f}" text-anchor="middle" font-size="10" fill="#cda8ee">{n}</text>')
        label=date(year,month,1).strftime("%b")+(f" {year%100:02d}" if i in (0,len(mlist)-1) else "")
        s.append(f'<text x="{x+step/2:.1f}" y="481" text-anchor="middle" font-size="10" fill="#ad9bbb">{label}</text>')
    if commit_snapshot:s.append('</g><metadata id="commit-snapshot">'+json.dumps(commit_snapshot,separators=(',',':'))+'</metadata><g>')
    s.append(f'<text x="936" y="493" text-anchor="end" font-size="10" fill="#8f80a2">Public GitHub data · snapshot {date_label}</text></g></svg>')
    return "\n".join(s)

def main():
    out=ROOT/"assets/dashboard.svg"
    if len(sys.argv)==3 and sys.argv[1]=="--snapshot":
        data=json.load(open(sys.argv[2]))
        days={date.fromisoformat(k):int(v) for k,v in data["days"].items()}
        public=int(data["public_repos"]);label=str(data["date"])
        commit_snapshot={"count":int(data["public_commits"]),"checked":label,"start":min(days).isoformat(),"end":max(days).isoformat()}
    else:
        days=parse(get("https://github.com/users/"+USER+"/contributions"))
        public=int(json.loads(get("https://api.github.com/users/"+USER))["public_repos"])
        label=datetime.now(timezone.utc).date().isoformat()
        try:
            count=public_commits(min(days),max(days))
            commit_snapshot={"count":count,"checked":label,"start":min(days).isoformat(),"end":max(days).isoformat()}
        except (ValueError,OSError):
            # Never present an incomplete search response as a real count.
            commit_snapshot=previous_commit_snapshot(out)
            print("Commit search unavailable; retaining the last verified result if present.",file=sys.stderr)
    tmp=out.with_suffix(".tmp")
    tmp.write_text(render(days,public,commit_snapshot,label),encoding="utf-8");tmp.replace(out)
    print(sum(days.values()),commit_snapshot["count"] if commit_snapshot else "unavailable",sum(v>0 for v in days.values()),public)
if __name__=="__main__":main()
