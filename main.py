import asyncio
import csv
import html
import os
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

import requests
from dotenv import load_dotenv
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN")
NEWS_COUNT = 3  # 보여줄 뉴스 개수
MAX_CHOICES = 8  # 후보가 여러 개일 때 보여줄 버튼 수
HEADERS = {"User-Agent": "Mozilla/5.0"}
MARKETS = {"KOSPI", "KOSDAQ"}
CODE_RE = re.compile(r"^[0-9A-Z]{6}$")

NAME_CACHE = {}  # {종목코드: 종목명} 버튼 선택용


# ---------- 종목 검색 ----------
def search_naver(query):
    """네이버 금융 자동완성으로 코스피/코스닥 전체 종목 검색.
    성공하면 [(이름, 코드), ...], 실패하면 None"""
    url = "https://m.stock.naver.com/front-api/search/autoComplete"
    try:
        r = requests.get(
            url,
            params={"query": query, "target": "stock"},
            headers=HEADERS,
            timeout=8,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[네이버 검색 실패] {e}")
        return None

    found = {}

    def walk(o):
        if isinstance(o, dict):
            code, name = o.get("code"), o.get("name")
            if isinstance(code, str) and isinstance(name, str) and CODE_RE.match(code):
                market = str(o.get("typeCode") or o.get("market") or "").upper()
                nation = str(o.get("nationCode") or "KOR").upper()
                if nation == "KOR" and (not market or market in MARKETS):
                    found.setdefault(code, name)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    return [(n, c) for c, n in found.items()]


def load_local(path="stocks.csv"):
    """검색이 안 될 때 쓰는 백업용 목록 (stocks.csv)"""
    stocks = {}
    base = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base, path), encoding="utf-8-sig") as f:
            for row in csv.reader(f):
                if len(row) >= 2 and row[0].strip():
                    stocks[row[0].strip()] = row[1].strip().zfill(6)
    except FileNotFoundError:
        pass
    return stocks


LOCAL = load_local()


def search_local(query):
    q = query.replace(" ", "").lower()
    return [
        (n, c)
        for n, c in LOCAL.items()
        if q in n.replace(" ", "").lower() or q == c
    ]


def find_stock(query):
    """정확히 일치하면 1개, 아니면 후보 목록 반환"""
    q = query.strip()
    results = search_naver(q)
    if not results:
        results = search_local(q)

    key = q.replace(" ", "").lower()
    exact = [r for r in results if r[0].replace(" ", "").lower() == key or r[1] == q.upper()]
    if exact:
        results = exact[:1]

    for n, c in results:
        NAME_CACHE[c] = n
    return results


# ---------- 뉴스 ----------
def fetch_news(name, count=NEWS_COUNT):
    """구글뉴스 RSS에서 최신 기사 제목+링크 가져오기 (API 키 불필요)"""
    url = f"https://news.google.com/rss/search?q={quote(name)}&hl=ko&gl=KR&ceid=KR:ko"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        r.raise_for_status()
        items = ET.fromstring(r.content).findall(".//item")[:count]
        return [(i.findtext("title", ""), i.findtext("link", "")) for i in items]
    except Exception:
        return []


# ---------- 메시지 만들기 ----------
def build_message(name, code):
    page_url = f"https://finance.naver.com/item/main.naver?code={code}"
    google_news_url = f"https://news.google.com/search?q={quote(name)}&hl=ko&gl=KR&ceid=KR:ko"

    lines = [
        f"<b>{html.escape(name)}</b> ({code})",
        f'🔗 <a href="{page_url}">종목페이지</a>',
        f'🌐 <a href="{google_news_url}">구글뉴스 전체 보기</a>',
        "",
        "📰 <b>뉴스</b>",
    ]

    news = fetch_news(name)
    if news:
        for title, link in news:
            lines.append(f'▫️ <a href="{html.escape(link)}">{html.escape(title)}</a>')
    else:
        lines.append("뉴스를 불러오지 못했어요.")

    return "\n".join(lines)


# ---------- 핸들러 ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "코스피·코스닥 종목명을 입력하면 종목페이지와 뉴스 링크를 보내드려요.\n예: 삼성전자"
    )


async def stock_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args:
        await reply_stock(update, " ".join(context.args))
    else:
        await update.message.reply_text("종목명을 입력하세요. 예: 삼성전자")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "사용법\n"
        "- 종목명만 입력: 삼성전자\n"
        "- 종목코드도 가능: 005930\n"
        "- 일부만 입력하면 후보 버튼이 나와요: 삼성\n"
        "- /stock 종목명 도 가능"
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply_stock(update, update.message.text)


async def send_stock(message, name, code):
    # requests는 동기 함수라 별도 스레드에서 실행
    text = await asyncio.to_thread(build_message, name, code)
    await message.reply_text(text, parse_mode="HTML")


async def reply_stock(update: Update, query: str):
    matches = await asyncio.to_thread(find_stock, query)

    if not matches:
        await update.message.reply_text(f"'{query}' 종목을 찾지 못했어요. 이름을 다시 확인해 주세요.")
        return

    if len(matches) == 1:
        name, code = matches[0]
        await send_stock(update.message, name, code)
        return

    buttons = [
        [InlineKeyboardButton(f"{n} ({c})", callback_data=f"s:{c}")]
        for n, c in matches[:MAX_CHOICES]
    ]
    await update.message.reply_text(
        "여러 종목이 검색됐어요. 선택해 주세요.",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def on_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    code = q.data[2:]
    name = NAME_CACHE.get(code)
    if not name:  # 봇이 재시작되어 캐시가 비었을 때
        found = await asyncio.to_thread(find_stock, code)
        name = found[0][0] if found else code
    await send_stock(q.message, name, code)


# ---------- 실행 ----------
async def post_init(app: Application):
    # 텔레그램 왼쪽 아래 "메뉴" 버튼에 뜨는 명령어 목록
    await app.bot.set_my_commands(
        [
            BotCommand("start", "봇 시작"),
            BotCommand("stock", "종목 검색 안내"),
            BotCommand("help", "사용법"),
        ]
    )


def main():
    if not BOT_TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN이 없습니다. 깃허브 Repository secrets 또는 .env에 TELEGRAM_BOT_TOKEN을 설정하세요.")

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stock", stock_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(on_choice, pattern=r"^s:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    print("봇 실행 중...")
    app.run_polling()


if __name__ == "__main__":
    main()
