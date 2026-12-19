"""Parse official schedules without guessing release timestamps or missing holidays."""
from html.parser import HTMLParser
import re
import pandas as pd

class Tables(HTMLParser):
    def __init__(self):
        super().__init__();self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=="tr":self.row=[]
        if tag in ("td","th") and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ("td","th") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()));self.cell=None
        if tag=="tr" and self.row is not None:self.rows.append(self.row);self.row=None

def rows(html):
    parser=Tables();parser.feed(html);return parser.rows

MONTH=r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
def parse_bea(html,now,year):
    out=[]
    for row in rows(html):
        if len(row)<2:continue
        match=re.search(r"("+MONTH+r"\s+\d{1,2})\s+(\d{1,2}:\d{2}\s*[AP]M)",row[0],re.I)
        if not match:continue
        release=pd.Timestamp(f"{match[1]} {year} {match[2]}").tz_localize("America/New_York").tz_convert("UTC")
        name=row[-1]
        if now-pd.Timedelta(days=1)<=release<=now+pd.Timedelta(days=45) and re.search(r"GDP|gross domestic product|personal income and outlays",name,re.I):
            out.append({"event":"BEA_RELEASE","title":name[:180],"release_at":release.isoformat(),"source":"https://www.bea.gov/news/schedule","basis":"OFFICIAL_BEA_SCHEDULE_YEAR_SCOPED","assets":["ALL"]})
    return out

def parse_eia(html,now):
    if "standard release time" not in html.lower():raise ValueError("EIA schedule identity")
    exceptions={}
    years=set()
    for row in rows(html):
        if len(row)<4:continue
        try:
            period=pd.Timestamp(row[0]).date();release=pd.Timestamp(row[1]+" "+row[3]).tz_localize("America/New_York").tz_convert("UTC")
        except (ValueError,TypeError):continue
        years.add(period.year);exceptions[period]=release
    if not exceptions:raise ValueError("EIA holiday rows missing")
    out=[];today=now.tz_convert("America/New_York").normalize().tz_localize(None)
    for friday in pd.date_range(today-pd.Timedelta(days=7),today+pd.Timedelta(days=45),freq="W-FRI"):
        if friday.year not in years:continue
        release=exceptions.get(friday.date(),(friday+pd.Timedelta(days=5,hours=10,minutes=30)).tz_localize("America/New_York").tz_convert("UTC"))
        if now-pd.Timedelta(days=1)<=release<=now+pd.Timedelta(days=45):
            out.append({"event":"EIA_WPSR","period":str(friday.date()),"release_at":release.isoformat(),"source":"https://www.eia.gov/petroleum/supply/weekly/schedule.php","basis":"OFFICIAL_EIA_STANDARD_WITH_PUBLISHED_EXCEPTIONS","assets":["BRENT"]})
    return out
