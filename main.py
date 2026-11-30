import asyncio
import csv
import html
import os
import xml.etree.ElementTree as ET
from urllib.parse import quote

import requests
from dotenv import load_dotenv
from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN")
NEWS_COUNT = 3  # 보여줄 뉴스 개수


# ---------- 종목 목록 ----------
def load_stocks(path="stocks.csv"):
    """stocks.csv (종목명,종목코드) -> {종목명: 종목코드}"""
    stocks = {}
    base = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(base, path), encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].strip():
                stocks[row[0].strip()] = row[1].strip().zfill(6)
    return stocks


STOCKS = load_stocks()


def find_stock(query):
    """정확히 일치 -> 부분 일치 순으로 찾기. 결과: [(이름, 코드), ...]"""
    q = query.strip().replace(" ", "")
    if q in STOCKS:
        return [(q, STOCKS[q])]
    return [(n, c) for n, c in STOCKS.items() if q in n.replace(" ", "")]


# ---------- 뉴스 ----------
def fetch_news(name, count=NEWS_COUNT):
    """구글뉴스 RSS에서 최신 기사 제목+링크 가져오기 (API 키 불필요)"""
    url = (
        "https://news.google.com/rss/search"
        f"?q={quote(name)}&hl=ko&gl=KR&ceid=KR:ko"
    )
    try:
        r = requests.get(url, timeout=10)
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
        "종목명을 입력하면 종목페이지와 뉴스 링크를 보내드려요.\n예: 삼성전자"
    )


async def stock_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # /stock 삼성전자  처럼 바로 입력한 경우
    if context.args:
        await reply_stock(update, " ".join(context.args))
    else:
        await update.message.reply_text("종목명을 입력하세요. 예: 삼성전자")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "사용법\n"
        "- 종목명만 입력: 삼성전자\n"
        "- /stock 종목명 도 가능\n"
        "- 일부만 입력해도 찾아요: 삼성"
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply_stock(update, update.message.text)


async def reply_stock(update: Update, query: str):
    matches = find_stock(query)

    if not matches:
        await update.message.reply_text(
            f"'{query}' 종목을 찾지 못했어요. stocks.csv에 없는 종목일 수 있어요."
        )
        return

    if len(matches) > 1:
        names = "\n".join(f"- {n}" for n, _ in matches[:10])
        await update.message.reply_text(f"여러 종목이 검색됐어요. 정확한 이름을 입력해 주세요.\n{names}")
        return

    name, code = matches[0]
    # requests는 동기 함수라 별도 스레드에서 실행
    text = await asyncio.to_thread(build_message, name, code)
    await update.message.reply_text(text, parse_mode="HTML", disable_web_page_preview=False)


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
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    print("봇 실행 중...")
    app.run_polling()


if __name__ == "__main__":
    main()
