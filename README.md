# 종목 텔레그램 봇

텔레그램에서 종목명을 입력하면 **네이버 종목페이지**와 **최신 뉴스 링크**를 답장해주는 봇입니다.

```
삼성전자  →  종목페이지 + 구글뉴스 + 최신 뉴스 3건
```

## 파일 구조

```
stock-bot/
├── .github/workflows/run.yml   # 깃허브에서 봇을 계속 실행
├── main.py                     # 봇 본체
├── stocks.csv                  # 종목명,종목코드
└── requirements.txt            # 필요한 라이브러리
```

## 사용법

텔레그램에서 봇을 열고 종목명만 입력합니다.

- `삼성전자` : 바로 검색
- `삼성` : 일부만 입력해도 검색
- `/stock 삼성전자` : 명령어로도 가능
- 하단 **메뉴** 버튼 : `/start`, `/stock`, `/help`

## 설치 (깃허브로 실행)

1. 텔레그램 `@BotFather`에게 `/newbot`을 보내 봇을 만들고 **토큰**을 받습니다.
2. 이 폴더를 **Public** 저장소로 올립니다.
3. 저장소 **Settings → Secrets and variables → Actions**에서 `TELEGRAM_BOT_TOKEN`을 등록합니다(이미 있으면 그대로 사용).
4. **Actions** 탭 → `run-stock-bot` → **Run workflow**를 한 번 눌러 시작합니다.

이후에는 4시간마다 자동으로 이어서 실행되어, PC가 꺼져 있어도 모바일에서 사용할 수 있습니다.

## 종목 추가

`stocks.csv`에 한 줄씩 추가합니다.

```csv
삼성전자,005930
SK하이닉스,000660
```

## 내 PC에서 테스트

```bash
pip install -r requirements.txt
echo "TELEGRAM_BOT_TOKEN=발급받은토큰" > .env
python main.py
```

`.env`는 저장소에 올리지 마세요.

## 참고

- 뉴스는 구글뉴스 RSS를 사용하며 API 키가 필요 없습니다.
- 저장소에 60일 동안 활동이 없으면 자동 실행이 꺼질 수 있습니다. 그때는 Actions 탭에서 다시 켜세요.
- 24시간 안정적인 운영이 필요하면 Railway, Render 같은 호스팅을 권장합니다.
