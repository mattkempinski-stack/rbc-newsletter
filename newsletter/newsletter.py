#!/usr/bin/env python3
"""
RBC Capital Markets Daily Intelligence Brief
Sends a daily newsletter to matthewraymondkempinski@gmail.com at midnight ET.
"""

import os
import json
import base64
import datetime
import urllib.parse
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import yfinance as yf
import feedparser
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# ─── CONFIG ──────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_FILE = os.path.join(BASE_DIR, 'credentials.json')
TOKEN_FILE = os.path.join(BASE_DIR, 'token.json')
ROSTER_FILE = os.path.join(BASE_DIR, 'seniors_roster.json')
SCOPES = ['https://www.googleapis.com/auth/gmail.send']
RECIPIENT = 'matthewraymondkempinski@gmail.com'
PAYWALLED_DOMAINS = ['bloomberg.com', 'wsj.com', 'ft.com', 'barrons.com']

# ─── GMAIL AUTH ───────────────────────────────────────────────────────────────
def get_gmail_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, 'w') as token:
            token.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)

# ─── MARKET DATA ──────────────────────────────────────────────────────────────
def get_market_data():
    tickers = {
        'S&P 500':         '^GSPC',
        'Nasdaq':          '^IXIC',
        'Dow Jones':       '^DJI',
        'TSX Composite':   '^GSPTSE',
        '10Y Treasury':    '^TNX',
        'VIX':             '^VIX',
        'Gold':            'GC=F',
        'Crude Oil (WTI)': 'CL=F',
        'USD Index':       'DX-Y.NYB',
    }
    results = {}
    for name, symbol in tickers.items():
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period='2d')
            if len(hist) >= 2:
                prev = hist['Close'].iloc[-2]
                last = hist['Close'].iloc[-1]
                chg = last - prev
                pct = (chg / prev) * 100
                results[name] = {'price': round(last, 2), 'change': round(chg, 2), 'pct': round(pct, 2)}
            else:
                results[name] = {'price': 'N/A', 'change': 0, 'pct': 0}
        except Exception:
            results[name] = {'price': 'N/A', 'change': 0, 'pct': 0}
    return results

# ─── NEWS HELPERS ─────────────────────────────────────────────────────────────
def is_paywalled(link):
    for domain in PAYWALLED_DOMAINS:
        if domain in link:
            return True
    return False

def search_news(query, num=6, prefer_recent=True):
    """Fetch articles from Google News RSS. Marks paywalled sources."""
    if prefer_recent:
        query = query + ' 2026'
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    try:
        feed = feedparser.parse(url)
        articles = []
        for entry in feed.entries[:num]:
            link = entry.get('link', '#')
            pub = entry.get('published', '')[:16] if entry.get('published') else ''
            articles.append({
                'title':     entry.get('title', '').strip(),
                'link':      link,
                'published': pub,
                'summary':   entry.get('summary', '')[:300].strip(),
                'paywalled': is_paywalled(link),
            })
        return articles
    except Exception:
        return []

def get_economic_news():
    """Pull recent 2026 economic and policy news, prioritising March articles."""
    queries = [
        'Federal Reserve interest rates decision March 2026',
        'CPI inflation consumer price index report 2026',
        'US unemployment jobs report nonfarm payrolls 2026',
        'private equity M&A capital markets activity 2026',
        'US economy GDP recession outlook 2026',
        'tariffs trade policy economic impact 2026',
        'FOMC meeting minutes statement 2026',
    ]
    all_news = []
    seen = set()
    for q in queries:
        for a in search_news(q, num=2, prefer_recent=False):
            if a['title'] and a['title'] not in seen:
                # Prioritise 2026 articles
                if '2026' in a.get('published', '') or '2025' in a.get('published', ''):
                    seen.add(a['title'])
                    all_news.append(a)
        if len(all_news) >= 8:
            break
    return all_news[:8]

def get_senior_insights(senior):
    """
    Fetch news focused on what the senior has said, their industry views,
    promotions, and sector commentary — not deal announcements.
    """
    name = senior['name']
    group = senior['group']
    queries = [
        f'"{name}" RBC Capital Markets 2026',
        f'"{name}" outlook market commentary 2025 2026',
        f'RBC Capital Markets {group} outlook commentary 2026',
        f'RBC Capital Markets {group} senior promotion named 2025 2026',
    ]
    all_news = []
    seen = set()
    for q in queries:
        for a in search_news(q, num=3, prefer_recent=False):
            if a['title'] and a['title'] not in seen:
                seen.add(a['title'])
                all_news.append(a)
    return all_news[:5]

def get_deal_spotlight(seniors):
    """
    Find 2 specific RBC Capital Markets deal announcements from 2025-2026.
    Prefers press releases, BusinessWire, PRNewswire, Yahoo Finance deal posts.
    Returns list of deals with press_release and analysis article where possible.
    """
    deals = []
    seen = set()
    for senior in seniors:
        group = senior['group']
        q_deal = senior.get('deal_search', f'RBC Capital Markets {group} deal advised announced 2025 2026')
        queries = [
            q_deal,
            f'"RBC Capital Markets" advised acquisition announced {group} 2025',
            f'"RBC Capital Markets" financial advisor transaction closed 2026',
        ]
        for q in queries:
            for a in search_news(q, num=4, prefer_recent=False):
                combined = (a.get('title', '') + ' ' + a.get('summary', '')).lower()
                if a['title'] and a['title'] not in seen and 'rbc' in combined:
                    seen.add(a['title'])
                    deals.append({**a, 'group': group})
            if len(deals) >= 2:
                break
        if len(deals) >= 2:
            break
    # Fallback
    if len(deals) < 2:
        for a in search_news('"RBC Capital Markets" financial advisor advised acquisition 2026', num=6, prefer_recent=False):
            if a['title'] and a['title'] not in seen:
                seen.add(a['title'])
                deals.append({**a, 'group': 'RBC Capital Markets'})
            if len(deals) >= 2:
                break
    return deals[:2]

def get_industry_trends():
    sectors = {
        'Communications, Media & Entertainment': (
            'communications media entertainment streaming digital infrastructure deal trend 2026'
        ),
        'Power, Utilities & Infrastructure': (
            'power utilities infrastructure renewable energy data centers investment 2026'
        ),
        'Diversified Industrials': (
            'industrials manufacturing aerospace defense M&A deal 2026'
        ),
    }
    results = {}
    for sector, query in sectors.items():
        results[sector] = search_news(query, num=4, prefer_recent=False)
    return results

# ─── SENIOR SELECTION ─────────────────────────────────────────────────────────
def select_daily_seniors():
    with open(ROSTER_FILE, 'r') as f:
        roster = json.load(f)
    day = datetime.date.today().timetuple().tm_yday
    n = len(roster)
    idx1 = day % n
    idx2 = (day + n // 2) % n
    if idx1 == idx2:
        idx2 = (idx1 + 1) % n
    return [roster[idx1], roster[idx2]]

# ─── HTML HELPERS ─────────────────────────────────────────────────────────────
def pct_badge(pct):
    if pct > 0:
        return f'<span style="color:#27ae60;font-weight:600;">▲ {pct}%</span>'
    elif pct < 0:
        return f'<span style="color:#c0392b;font-weight:600;">▼ {abs(pct)}%</span>'
    return f'<span style="color:#888;">— {pct}%</span>'

def news_list(articles, max_items=4):
    if not articles:
        return '<p style="color:#888;font-style:italic;font-size:13px;">No recent articles found.</p>'
    html = '<ul style="margin:0;padding-left:18px;">'
    for a in articles[:max_items]:
        title = a.get('title', '')
        link = a.get('link', '#')
        pub = a.get('published', '')
        summary = a.get('summary', '')
        paywall_note = ' <span style="color:#c0392b;font-size:11px;">[subscription]</span>' if a.get('paywalled') else ''
        html += f'''
        <li style="margin-bottom:12px;line-height:1.5;">
          <a href="{link}" style="color:#1a3a6b;font-weight:600;text-decoration:none;font-size:14px;">{title}</a>{paywall_note}
          {f'<span style="color:#999;font-size:12px;"> — {pub}</span>' if pub else ''}
          {f'<br><span style="color:#666;font-size:13px;">{summary[:220]}...</span>' if summary else ''}
        </li>'''
    html += '</ul>'
    return html

def deal_block(deal):
    title = deal.get('title', '')
    link = deal.get('link', '#')
    pub = deal.get('published', '')
    group = deal.get('group', '')
    summary = deal.get('summary', '')
    analysis_link = deal.get('analysis_link', '')
    analysis_label = deal.get('analysis_label', 'In-Depth Analysis')
    paywall_note = ' <span style="color:#c0392b;font-size:11px;">[subscription]</span>' if deal.get('paywalled') else ''
    return f'''
    <div style="border:1px solid #dce3ec;border-radius:4px;padding:18px;margin-bottom:16px;">
      <p style="margin:0 0 6px 0;color:#888;font-size:11px;text-transform:uppercase;
                letter-spacing:0.5px;font-family:Arial,sans-serif;">Deal Announcement · {group}</p>
      <a href="{link}" style="color:#1a3a6b;font-weight:700;font-size:15px;text-decoration:none;">{title}</a>{paywall_note}
      {f'<p style="margin:6px 0 0 0;color:#999;font-size:12px;">{pub}</p>' if pub else ''}
      {f'<p style="margin:10px 0 0 0;color:#555;font-size:13px;line-height:1.6;">{summary[:300]}...</p>' if summary else ''}
      {f'<p style="margin:12px 0 0 0;"><a href="{analysis_link}" style="color:#1a3a6b;font-size:13px;font-weight:600;">→ {analysis_label}</a></p>' if analysis_link else ''}
    </div>'''

# ─── BUILD EMAIL HTML ─────────────────────────────────────────────────────────
def build_html(seniors, senior_insights, market_data, econ_news, deals, industry_trends, today):
    date_str = today.strftime('%A, %B %d, %Y')

    # Market rows
    mkt_rows = ''
    for name, d in market_data.items():
        price = f'{d["price"]:,}' if d['price'] != 'N/A' else 'N/A'
        badge = pct_badge(d['pct']) if d['price'] != 'N/A' else '—'
        mkt_rows += f'''
        <tr>
          <td style="padding:7px 14px;border-bottom:1px solid #eee;font-size:14px;">{name}</td>
          <td style="padding:7px 14px;border-bottom:1px solid #eee;font-size:14px;font-weight:600;">{price}</td>
          <td style="padding:7px 14px;border-bottom:1px solid #eee;font-size:14px;">{badge}</td>
        </tr>'''

    # Senior blocks (background + insights section + news section are now separate)
    senior_html = ''
    for s in seniors:
        insights = senior_insights.get(s['name'], [])
        senior_html += f'''
        <div style="border-left:4px solid #1a3a6b;background:#f7f9fc;padding:20px 22px;
                    margin-bottom:24px;border-radius:3px;">
          <h3 style="margin:0 0 3px 0;color:#1a3a6b;font-size:17px;">{s["name"]}</h3>
          <p style="margin:0 0 2px 0;color:#444;font-size:13px;">{s["title"]}</p>
          <p style="margin:0 0 16px 0;color:#888;font-size:12px;font-family:Arial,sans-serif;">
            {s["group"]} &nbsp;·&nbsp; {s.get("location","New York")}</p>

          <p style="margin:0 0 6px 0;font-weight:700;color:#1a3a6b;font-size:12px;
                    text-transform:uppercase;letter-spacing:0.5px;font-family:Arial,sans-serif;">
            Background</p>
          <p style="margin:0 0 18px 0;color:#333;font-size:14px;line-height:1.7;">{s.get("background","")}</p>

          <p style="margin:0 0 8px 0;font-weight:700;color:#1a3a6b;font-size:12px;
                    text-transform:uppercase;letter-spacing:0.5px;font-family:Arial,sans-serif;">
            Recent News, Commentary & Industry Insights</p>
          {news_list(insights, max_items=5)}
        </div>'''

    # Deal blocks
    deal_html = ''
    for d in deals:
        deal_html += deal_block(d)
    if not deal_html:
        deal_html = '<p style="color:#888;font-style:italic;">No RBC deal announcements found for today.</p>'

    # Industry trends
    trend_html = ''
    for sector, articles in industry_trends.items():
        trend_html += f'''
        <div style="margin-bottom:24px;">
          <h3 style="margin:0 0 10px 0;color:#1a3a6b;font-size:15px;font-weight:700;
                     border-bottom:1px solid #e0e8f0;padding-bottom:6px;font-family:Arial,sans-serif;">
            {sector}</h3>
          {news_list(articles, max_items=3)}
        </div>'''

    return f'''<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#eef1f5;font-family:Georgia,'Times New Roman',serif;">
<div style="max-width:680px;margin:24px auto;background:#fff;border-radius:6px;overflow:hidden;
            box-shadow:0 2px 12px rgba(0,0,0,0.08);">

  <!-- HEADER -->
  <div style="background:#1a3a6b;padding:30px 36px;">
    <p style="margin:0;color:#93b8df;font-size:11px;letter-spacing:3px;text-transform:uppercase;
              font-family:Arial,sans-serif;">RBC Capital Markets</p>
    <h1 style="margin:8px 0 0 0;color:#fff;font-size:26px;font-weight:700;font-family:Arial,sans-serif;">
      Daily Intelligence Brief</h1>
    <p style="margin:6px 0 0 0;color:#93b8df;font-size:14px;font-family:Arial,sans-serif;">{date_str}</p>
  </div>

  <!-- MARKETS -->
  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 16px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">
      Markets Overview</h2>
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
      <tbody>{mkt_rows}</tbody>
    </table>
  </div>

  <!-- SENIOR SPOTLIGHT -->
  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">
      Senior Spotlight</h2>
    <p style="margin:0 0 22px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      2 featured professionals — RBC Capital Markets New York</p>
    {senior_html}
  </div>

  <!-- DEAL SPOTLIGHT -->
  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">
      Deal Spotlight</h2>
    <p style="margin:0 0 18px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      2 RBC Capital Markets transactions from 2025–2026 · press release + analysis</p>
    {deal_html}
  </div>

  <!-- ECONOMIC & POLICY NEWS -->
  <div style="padding:28px 36px;border-bottom:3px solid #eef1f5;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">
      Economic & Policy News</h2>
    <p style="margin:0 0 16px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      2026 · emphasis on the prior week · Fed · CPI · jobs · PE · capital markets</p>
    {news_list(econ_news, max_items=7)}
  </div>

  <!-- INDUSTRY TRENDS -->
  <div style="padding:28px 36px;">
    <h2 style="margin:0 0 4px 0;color:#1a3a6b;font-size:17px;font-family:Arial,sans-serif;">
      Industry Trends</h2>
    <p style="margin:0 0 20px 0;color:#888;font-size:13px;font-family:Arial,sans-serif;">
      CME &nbsp;·&nbsp; PU&amp;I &nbsp;·&nbsp; Diversified Industrials</p>
    {trend_html}
  </div>

  <!-- FOOTER -->
  <div style="background:#1a3a6b;padding:20px 36px;">
    <p style="margin:0;color:#93b8df;font-size:12px;font-family:Arial,sans-serif;">
      RBC Capital Markets Daily Newsletter &nbsp;·&nbsp; {date_str}</p>
    <p style="margin:6px 0 0 0;color:#5a7aaa;font-size:11px;font-family:Arial,sans-serif;">
      Market data: Yahoo Finance &nbsp;·&nbsp; News: Google News RSS &nbsp;·&nbsp;
      [subscription] = paywalled source &nbsp;·&nbsp; For research purposes only.</p>
  </div>

</div>
</body>
</html>'''

# ─── SEND EMAIL ───────────────────────────────────────────────────────────────
def send_email(service, html, subject):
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
    print(f"Building newsletter for {today.strftime('%B %d, %Y')}...")

    service = get_gmail_service()
    seniors = select_daily_seniors()
    print(f"Featured: {seniors[0]['name']} | {seniors[1]['name']}")

    print("Fetching market data...")
    market_data = get_market_data()

    print("Fetching senior insights...")
    senior_insights = {s['name']: get_senior_insights(s) for s in seniors}

    print("Fetching economic news...")
    econ_news = get_economic_news()

    print("Fetching deal spotlight...")
    deals = get_deal_spotlight(seniors)

    print("Fetching industry trends...")
    industry_trends = get_industry_trends()

    print("Building and sending email...")
    html = build_html(seniors, senior_insights, market_data, econ_news, deals, industry_trends, today)
    subject = f"RBC CM Daily Brief — {today.strftime('%B %d, %Y')}"
    send_email(service, html, subject)
    print("Done.")

if __name__ == '__main__':
    main()
