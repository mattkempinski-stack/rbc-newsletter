#!/usr/bin/env python3
"""
send_custom.py — Sends two specific one-off newsletters.

Email 1: Ben Mandell + Allyson Kiss (new structure, same seniors as first send)
Email 2: Shivek Ratnasamy + Marcos Torres + Equinix/ATNorth + AirTrunk deals
"""

import os
import base64
import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

import yfinance as yf
import urllib.parse
import feedparser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_FILE = os.path.join(BASE_DIR, 'credentials.json')
TOKEN_FILE = os.path.join(BASE_DIR, 'token.json')
SCOPES = ['https://www.googleapis.com/auth/gmail.send']
RECIPIENT = 'matthewraymondkempinski@gmail.com'
PAYWALLED = ['bloomberg.com', 'wsj.com', 'ft.com', 'barrons.com']

# ─── AUTH ─────────────────────────────────────────────────────────────────────
def get_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, 'w') as f:
            f.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)

# ─── MARKET DATA ──────────────────────────────────────────────────────────────
def get_market_data():
    tickers = {
        'S&P 500': '^GSPC', 'Nasdaq': '^IXIC', 'Dow Jones': '^DJI',
        'TSX Composite': '^GSPTSE', '10Y Treasury': '^TNX', 'VIX': '^VIX',
        'Gold': 'GC=F', 'Crude Oil (WTI)': 'CL=F', 'USD Index': 'DX-Y.NYB',
    }
    results = {}
    for name, sym in tickers.items():
        try:
            hist = yf.Ticker(sym).history(period='2d')
            if len(hist) >= 2:
                prev, last = hist['Close'].iloc[-2], hist['Close'].iloc[-1]
                chg = last - prev
                results[name] = {'price': round(last,2), 'pct': round((chg/prev)*100,2)}
            else:
                results[name] = {'price': 'N/A', 'pct': 0}
        except:
            results[name] = {'price': 'N/A', 'pct': 0}
    return results

# ─── NEWS ────────────────────────────────────────────────────────────────────
def search_news(query, num=5):
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    try:
        feed = feedparser.parse(url)
        out = []
        for e in feed.entries[:num]:
            link = e.get('link','#')
            out.append({
                'title': e.get('title','').strip(),
                'link': link,
                'published': e.get('published','')[:16],
                'summary': e.get('summary','')[:280].strip(),
                'paywalled': any(d in link for d in PAYWALLED),
            })
        return out
    except:
        return []

def get_econ_news():
    queries = [
        'Federal Reserve interest rates March 2026',
        'CPI inflation consumer prices 2026',
        'US jobs unemployment report 2026',
        'private equity M&A deal activity 2026',
        'tariffs trade US economy 2026',
        'FOMC statement minutes 2026',
    ]
    seen, out = set(), []
    for q in queries:
        for a in search_news(q, num=2):
            if a['title'] and a['title'] not in seen:
                seen.add(a['title'])
                out.append(a)
        if len(out) >= 7: break
    return out[:7]

def get_industry_trends():
    return {
        'Communications, Media & Entertainment': search_news(
            'communications media entertainment streaming digital infrastructure deal 2026', num=3),
        'Power, Utilities & Infrastructure': search_news(
            'power utilities infrastructure renewable energy data centers investment 2026', num=3),
        'Diversified Industrials': search_news(
            'industrials manufacturing aerospace defense M&A deal 2026', num=3),
    }

# ─── HTML COMPONENTS ──────────────────────────────────────────────────────────
def pct_badge(pct):
    if pct > 0: return f'<span style="color:#27ae60;font-weight:600;">▲ {pct}%</span>'
    if pct < 0: return f'<span style="color:#c0392b;font-weight:600;">▼ {abs(pct)}%</span>'
    return f'<span style="color:#888;">— {pct}%</span>'

def news_list_html(articles, max_items=4):
    if not articles:
        return '<p style="color:#888;font-style:italic;font-size:13px;">No recent articles found.</p>'
    html = '<ul style="margin:0;padding-left:18px;">'
    for a in articles[:max_items]:
        pw = ' <span style="color:#c0392b;font-size:11px;">[subscription]</span>' if a.get('paywalled') else ''
        html += f'''
        <li style="margin-bottom:12px;line-height:1.5;">
          <a href="{a["link"]}" style="color:#1a3a6b;font-weight:600;text-decoration:none;font-size:14px;">{a["title"]}</a>{pw}
          {f'<span style="color:#999;font-size:12px;"> — {a["published"]}</span>' if a["published"] else ""}
          {f'<br><span style="color:#666;font-size:13px;">{a["summary"][:200]}...</span>' if a["summary"] else ""}
        </li>'''
    html += '</ul>'
    return html

def senior_block(senior, insights_news):
    return f'''
    <div style="border-left:4px solid #1a3a6b;background:#f7f9fc;padding:20px 22px;
                margin-bottom:24px;border-radius:3px;">
      <h3 style="margin:0 0 3px 0;color:#1a3a6b;font-size:17px;">{senior["name"]}</h3>
      <p style="margin:0 0 2px 0;color:#444;font-size:13px;">{senior["title"]}</p>
      <p style="margin:0 0 16px 0;color:#888;font-size:12px;font-family:Arial,sans-serif;">
        {senior["group"]} &nbsp;·&nbsp; {senior.get("location","New York")}</p>
      <p style="margin:0 0 6px 0;font-weight:700;color:#1a3a6b;font-size:12px;
                text-transform:uppercase;letter-spacing:0.5px;font-family:Arial,sans-serif;">Background</p>
      <p style="margin:0 0 18px 0;color:#333;font-size:14px;line-height:1.7;">{senior["background"]}</p>
      <p style="margin:0 0 8px 0;font-weight:700;color:#1a3a6b;font-size:12px;
                text-transform:uppercase;letter-spacing:0.5px;font-family:Arial,sans-serif;">
        Recent News, Commentary & Industry Insights</p>
      {news_list_html(insights_news, max_items=5)}
    </div>'''

def hardcoded_deal_block(group, title, link, date, summary, analysis_link, analysis_label):
    return f'''
    <div style="border:1px solid #dce3ec;border-radius:4px;padding:18px;margin-bottom:16px;">
      <p style="margin:0 0 6px 0;color:#888;font-size:11px;text-transform:uppercase;
                letter-spacing:0.5px;font-family:Arial,sans-serif;">Deal Announcement · {group}</p>
      <a href="{link}" style="color:#1a3a6b;font-weight:700;font-size:15px;text-decoration:none;">{title}</a>
      <p style="margin:6px 0 0 0;color:#999;font-size:12px;">{date}</p>
      <p style="margin:10px 0 0 0;color:#555;font-size:13px;line-height:1.6;">{summary}</p>
      <p style="margin:12px 0 0 0;">
        <a href="{analysis_link}" style="color:#1a3a6b;font-size:13px;font-weight:600;">→ {analysis_label}</a>
      </p>
    </div>'''

def mkt_table(market_data):
    rows = ''
    for name, d in market_data.items():
        price = f'{d["price"]:,}' if d['price'] != 'N/A' else 'N/A'
        badge = pct_badge(d['pct']) if d['price'] != 'N/A' else '—'
        rows += f'''
        <tr>
          <td style="padding:7px 14px;border-bottom:1px solid #eee;font-size:14px;">{name}</td>
          <td style="padding:7px 14px;border-bottom:1px solid #eee;font-size:14px;font-weight:600;">{price}</td>
          <td style="padding:7px 14px;border-bottom:1px solid #eee;font-size:14px;">{badge}</td>
        </tr>'''
    return f'''
    <table style="width:100%;border-collapse:collapse;">
      <thead>
        <tr style="background:#f0f4f9;">
          <th style="padding:9px 14px;text-align:left;color:#555;font-size:12px;text-transform:uppercase;
                     letter-spacing:0.5px;font-family:Arial,sans-serif;">Index / Asset</th>
          <th style="padding:9px 14px;text-align:left;color:#555;font-size:12px;text-transform:uppercase;
                     letter-spacing:0.5px;font-family:Arial,sans-serif;">Last</th>
          <th style="padding:9px 14px;text-align:left;color:#555;font-size:12px;text-transform:uppercase;
                     letter-spacing:0.5px;font-family:Arial,sans-serif;">Chg %</th>
        </tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>'''

def trend_html(industry_trends):
    html = ''
    for sector, articles in industry_trends.items():
        html += f'''
        <div style="margin-bottom:24px;">
          <h3 style="margin:0 0 10px 0;color:#1a3a6b;font-size:15px;font-weight:700;
                     border-bottom:1px solid #e0e8f0;padding-bottom:6px;font-family:Arial,sans-serif;">{sector}</h3>
          {news_list_html(articles, max_items=3)}
        </div>'''
    return html

def wrap_email(date_str, market_table, senior_section, deal_section, econ_section, trend_section):
    return f'''<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#eef1f5;font-family:Georgia,'Times New Roman',serif;">
<div style="max-width:680px;margin:24px auto;background:#fff;border-radius:6px;overflow:hidden;
            box-shadow:0 2px 12px rgba(0,0,0,0.08);">

  <div style="background:#1a3a6b;padding:30px 36px;">
    <p style="margin:0;color:#93b8df;font-size:11px;letter-spacing:3px;text-transform:uppercase;
              font-family:Arial,sans-serif;">RBC Capital Markets</p>
    <h1 style="margin:8px 0 0 0;color:#fff;font-size:26px;font-weight:700;font-family:Arial,sans-serif;">
      Daily Intelligence Brief</h1>
    <p style="margin:6px 0 0 0;color:#93b8df;font-size:14px;font-family:Arial,sans-serif;">{date_str}</p>
  </div>

  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 16px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">Markets Overview</h2>
    {market_table}
  </div>

  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">Senior Spotlight</h2>
    <p style="margin:0 0 22px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      2 featured professionals — RBC Capital Markets New York</p>
    {senior_section}
  </div>

  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">Deal Spotlight</h2>
    <p style="margin:0 0 18px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      2 RBC Capital Markets transactions from 2025–2026 · press release + analysis</p>
    {deal_section}
  </div>

  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">
      Economic & Policy News</h2>
    <p style="margin:0 0 16px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      2026 · prior week emphasis · Fed · CPI · jobs · PE · capital markets</p>
    {econ_section}
  </div>

  <div style="padding:28px 36px;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">Industry Trends</h2>
    <p style="margin:0 0 20px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      CME &nbsp;·&nbsp; PU&amp;I &nbsp;·&nbsp; Diversified Industrials</p>
    {trend_section}
  </div>

  <div style="background:#1a3a6b;padding:20px 36px;">
    <p style="margin:0;color:#93b8df;font-size:12px;font-family:Arial,sans-serif;">
      RBC Capital Markets Daily Newsletter &nbsp;·&nbsp; {date_str}</p>
    <p style="margin:6px 0 0 0;color:#5a7aaa;font-size:11px;font-family:Arial,sans-serif;">
      Market data: Yahoo Finance · News: Google News RSS · [subscription] = paywalled · Research purposes only.</p>
  </div>
</div>
</body></html>'''

def send(service, html, subject):
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = 'matthewraymondkempinski@gmail.com'
    msg['To'] = RECIPIENT
    msg.attach(MIMEText(html, 'html'))
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    service.users().messages().send(userId='me', body={'raw': raw}).execute()
    print(f"Sent: {subject}")

# ─── MAIN ─────────────────────────────────────────────────────────────────────
def main():
    today = datetime.date.today()
    date_str = today.strftime('%A, %B %d, %Y')
    service = get_service()

    print("Fetching shared data (markets, econ news, industry trends)...")
    market_data = get_market_data()
    econ_news = get_econ_news()
    industry_trends = get_industry_trends()

    mkt = mkt_table(market_data)
    econ = news_list_html(econ_news, max_items=7)
    trends = trend_html(industry_trends)

    # ── EMAIL 1: Ben Mandell + Allyson Kiss ───────────────────────────────────
    print("Building Email 1: Ben Mandell + Allyson Kiss...")

    mandell = {
        "name": "Ben Mandell",
        "title": "Managing Director, Head of Global Mergers & Acquisitions",
        "group": "M&A",
        "location": "New York",
        "background": (
            "Ben Mandell is the Global Head of Mergers & Acquisitions at RBC Capital Markets, "
            "a role he has held since 2011. He oversees the firm's M&A advisory practice worldwide, "
            "coordinating cross-border transactions and managing senior banker relationships with the "
            "largest corporate and financial sponsor clients. Mandell is widely quoted on deal market "
            "conditions and is a key voice on RBC's annual M&A outlook. He has noted that despite "
            "macroeconomic uncertainty, 2025-2026 has seen an uptick in sponsor activity and corporate "
            "confidence returning to dealmaking. He has also flagged the outsized role of digital "
            "infrastructure and power demand as emerging M&A themes across sectors."
        ),
    }
    mandell_insights = search_news('"Ben Mandell" RBC Capital Markets M&A outlook 2025 2026', num=4)
    if not mandell_insights:
        mandell_insights = search_news('RBC Capital Markets M&A outlook 2026 deal activity', num=4)

    kiss = {
        "name": "Allyson Kiss",
        "title": "Managing Director, Leveraged Finance — Energy & Power",
        "group": "Leveraged Finance",
        "location": "New York",
        "background": (
            "Allyson Kiss is a Managing Director in RBC Capital Markets' Leveraged Finance group, "
            "specializing in energy and power sector clients. She structures and executes leveraged loan "
            "and high-yield bond transactions for energy companies, infrastructure borrowers, and "
            "financial sponsors. RBC has forecasted US$80–100 billion in leveraged finance issuance "
            "in 2026, sustained by an active sponsor pipeline and resilient credit markets. Kiss sits "
            "at the intersection of the energy transition and leveraged credit, advising on financings "
            "for both traditional E&P companies and renewables platforms."
        ),
    }
    kiss_insights = search_news('RBC Capital Markets leveraged finance energy power outlook 2026', num=4)

    senior_sec1 = (
        senior_block(mandell, mandell_insights) +
        senior_block(kiss, kiss_insights)
    )

    deal_sec1 = (
        hardcoded_deal_block(
            group="M&A — Healthcare / Senior Housing",
            title="Sonida Senior Living Announces Strategic Merger with CNL Healthcare Properties — $1.8 Billion",
            link="https://www.businesswire.com/news/home/20251105253521/en/Sonida-Senior-Living-Announces-Strategic-Merger-with-CNL-Healthcare-Properties-Inc.-in-a-Stock-and-Cash-Transaction-Valued-at-Approximately-$1.8-Billion-Creating-$3-Billion-Pure-Play-Senior-Housing-Owner-Operator",
            date="Announced November 5, 2025 · Closed March 11, 2026",
            summary=(
                "RBC Capital Markets acted as Lead Financial Advisor to Sonida Senior Living and "
                "co-lead arranger on a $900 million 364-day committed bridge financing. The combined "
                "entity creates a $3 billion pure-play senior housing owner-operator. This is one of "
                "the largest senior housing transactions in recent years and a marquee advisory mandate "
                "for RBC's M&A and Leveraged Finance groups."
            ),
            analysis_link="https://finance.yahoo.com/news/sonida-senior-living-announces-strategic-130000483.html",
            analysis_label="Yahoo Finance — Transaction Overview"
        ) +
        hardcoded_deal_block(
            group="Leveraged Finance — Energy",
            title="Cardinal Energy Closes $104.7 Million Bought Deal Equity Offering — RBC Co-Lead Underwriter",
            link="https://finance.yahoo.com/news/cardinal-energy-ltd-announces-closing-131400708.html",
            date="Announced January 28, 2026 · Closed February 4, 2026",
            summary=(
                "RBC Capital Markets served as Co-Lead Underwriter alongside CIBC Capital Markets on "
                "Cardinal Energy's upsized bought deal offering of 12.1 million common shares at $8.65 "
                "per share, raising $104.7 million (upsized from the original $86.5 million). This "
                "transaction reflects RBC's continued strength in energy capital markets and its close "
                "relationships with Canadian upstream producers."
            ),
            analysis_link="https://finance.yahoo.com/news/cardinal-energy-ltd-announces-closing-131400708.html",
            analysis_label="Yahoo Finance — Closing Announcement"
        )
    )

    email1 = wrap_email(date_str, mkt, senior_sec1, deal_sec1, econ, trends)
    send(service, email1, f"RBC CM Daily Brief — Ben Mandell & Allyson Kiss — {today.strftime('%B %d, %Y')}")

    # ── EMAIL 2: Shivek Ratnasamy + Marcos Torres ─────────────────────────────
    print("Building Email 2: Shivek Ratnasamy + Marcos Torres...")

    shivek = {
        "name": "Shivek Ratnasamy",
        "title": "Global Director, Investment Banking — Digital Infrastructure & Data Centers",
        "group": "CME — Digital Infrastructure",
        "location": "New York",
        "background": (
            "Shivek Ratnasamy leads RBC Capital Markets' Digital Infrastructure subvertical within "
            "the Communications, Media & Entertainment group. He is one of the most active advisors "
            "on data center and digital infrastructure M&A on Wall Street. His recent mandate portfolio "
            "includes the landmark CPP Investments and Equinix acquisition of atNorth for US$4 billion — "
            "a Nordic data center platform — as well as the A$24 billion Blackstone and CPP Investments "
            "acquisition of AirTrunk, the largest data center transaction globally and Blackstone's "
            "largest-ever APAC deployment. Ratnasamy's team sits at the forefront of AI-driven "
            "infrastructure demand, advising hyperscalers, pension funds, and private equity sponsors "
            "on digital infrastructure platform builds and take-privates. RBC has committed approximately "
            "$15 billion in capital to the CME sector alone, with digital infrastructure as its fastest-"
            "growing sub-vertical."
        ),
    }
    shivek_insights = search_news('RBC Capital Markets digital infrastructure data center AI deal 2025 2026', num=4)
    if not shivek_insights:
        shivek_insights = search_news('data center digital infrastructure investment M&A 2026', num=4)

    torres = {
        "name": "Marcos Torres",
        "title": "Managing Director & Global Head, Communications, Media & Entertainment",
        "group": "CME",
        "location": "New York",
        "background": (
            "Marcos Torres is the Global Head of RBC Capital Markets' Communications, Media & "
            "Entertainment investment banking group, overseeing coverage of telecom, media, cable, "
            "broadcasting, digital infrastructure, and entertainment companies across North America "
            "and Europe. Under his leadership, the CME group has grown into one of RBC's highest-"
            "volume franchises, with approximately $125 billion in committed capital across digital "
            "infrastructure and traditional media. Torres is also Chairman of the Hispanic Federation "
            "Board and a Board Member of Ballet Hispánico — reflecting an active civic and leadership "
            "profile beyond dealmaking. The CME group has executed some of the largest digital "
            "infrastructure transactions globally in 2024-2025, including the AirTrunk and atNorth deals."
        ),
    }
    torres_insights = search_news('RBC Capital Markets CME communications media entertainment 2026', num=3)
    if len(torres_insights) < 2:
        torres_insights += search_news('Marcos Torres RBC Capital Markets 2025 2026', num=3)

    senior_sec2 = (
        senior_block(shivek, shivek_insights) +
        senior_block(torres, torres_insights)
    )

    deal_sec2 = (
        hardcoded_deal_block(
            group="CME — Digital Infrastructure",
            title="CPP Investments and Equinix to Acquire atNorth for US$4 Billion",
            link="https://www.cppinvestments.com/newsroom/cpp-investments-and-equinix-to-acquire-atnorth-for-us4-billion/",
            date="2024–2025",
            summary=(
                "CPP Investments and Equinix announced the joint acquisition of atNorth, a leading "
                "Nordic data center platform, for US$4 billion. atNorth operates hyperscale-ready "
                "data centers across Iceland, Sweden, Norway, and Denmark — geographies valued for "
                "renewable energy access and natural cooling. RBC Capital Markets' digital infrastructure "
                "team, led by Shivek Ratnasamy, advised on the transaction. The deal reflects the "
                "accelerating institutional appetite for data center platforms that can service AI "
                "compute demand with carbon-efficient infrastructure."
            ),
            analysis_link="https://technologymagazine.com/news/equinix-cpp-agree-to-acquire-atnorth",
            analysis_label="Technology Magazine — In-Depth Deal Analysis"
        ) +
        hardcoded_deal_block(
            group="CME — Digital Infrastructure",
            title="Blackstone and CPP Investments Acquire AirTrunk — A$24 Billion (Largest Data Center Deal Globally)",
            link="https://www.blackstone.com/news/press/blackstone-announces-agreement-to-acquire-airtrunk-in-a-a24b-transaction/",
            date="Announced September 2024 · Completed 2025",
            summary=(
                "Blackstone and CPP Investments acquired AirTrunk from Macquarie Asset Management and "
                "PSP Investments in a A$24 billion transaction — the largest data center deal in history, "
                "the largest Australian M&A transaction of 2024, and Blackstone's largest APAC capital "
                "deployment to date. RBC Capital Markets served as Joint Financial Advisor to Blackstone "
                "and CPP Investments and acted as Lead Structuring Bank for the multi-tranche debt "
                "solution. RBC mobilized 10+ internal teams across Communications M&A, Infrastructure, "
                "Capital Structuring, Leveraged Finance, Corporate Banking, and Risk Solutions. AirTrunk "
                "is a hyperscale data center operator serving AI and cloud demand across Asia Pacific."
            ),
            analysis_link="https://www.rbccm.com/en/expertise/study.page?dcr=templatedata/rbccm/casestudy/data/2025/07/blackstone_and_cpp_investments_acquire_airtrunk_in_a24b_landmark_deal",
            analysis_label="RBC Capital Markets — Official Case Study"
        )
    )

    email2 = wrap_email(date_str, mkt, senior_sec2, deal_sec2, econ, trends)
    send(service, email2, f"RBC CM Daily Brief — Shivek Ratnasamy & Marcos Torres (CME) — {today.strftime('%B %d, %Y')}")

    print("Both emails sent.")

if __name__ == '__main__':
    main()
