"""Присмотр за сервером Закрытого Клуба.

Каждые 5 минут открывает /api/health. Если три попытки подряд (за ~1 минуту)
не удались — тревога в Telegram. Повтор через 30 минут, дальше раз в 3 часа.
Когда сервер ответил — «снова работает» с длительностью простоя.
Состояние — в status.json (меняется только при смене состояния и раз в месяц).
"""
import json, os, time, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

URL = "https://catalog.stasswoboda.ru/api/health"
MSK = timezone(timedelta(hours=3))
STATE = "status.json"
REPEAT_FIRST = 30 * 60
REPEAT_NEXT = 3 * 60 * 60


def now():
    return datetime.now(timezone.utc)


def hm(ts):
    return datetime.fromisoformat(ts).astimezone(MSK).strftime("%d.%m %H:%M")


def minutes(a, b):
    return int((b - datetime.fromisoformat(a)).total_seconds() // 60)


def check_once():
    try:
        with urllib.request.urlopen(URL, timeout=20) as r:
            body = json.loads(r.read().decode() or "{}")
            return r.status == 200 and body.get("ok") is True, f"HTTP {r.status}"
    except Exception as e:
        return False, type(e).__name__ + ": " + str(e)[:120]


def check():
    last = ""
    for i in range(3):
        ok, last = check_once()
        if ok:
            return True, ""
        if i < 2:
            time.sleep(20)
    return False, last


def send(text):
    token, chats = os.environ.get("BOT_TOKEN", ""), os.environ.get("CHAT_IDS", "")
    if not token or not chats:
        print("Нет BOT_TOKEN или CHAT_IDS — сообщение не отправлено:", text)
        return
    for chat in [c.strip() for c in chats.split(",") if c.strip()]:
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        try:
            urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=20)
            print("отправлено в чат", chat[-4:])
        except Exception as e:
            print("не отправлено:", type(e).__name__)


def main():
    try:
        st = json.load(open(STATE))
    except Exception:
        st = {"state": "up"}
    t = now()
    ok, err = check()
    print("сервер:", "работает" if ok else "НЕ ОТВЕЧАЕТ " + err)

    if os.environ.get("TEST") == "true":
        send("✅ club-watch: связь есть. Сервер Клуба сейчас " + ("работает." if ok else "НЕ отвечает."))

    if ok and st.get("state") == "down":
        send(f"🟢 Сервер Клуба снова работает. Простой около {minutes(st['since'], t)} мин (с {hm(st['since'])} МСК).")
        st = {"state": "up", "since": t.isoformat()}
    elif not ok and st.get("state") != "down":
        send(f"🔴 Сервер Клуба не отвечает с {hm(t.isoformat())} МСК. Каталог, дневник и старт в GetCourse не открываются. Проверяю каждые 5 минут.")
        st = {"state": "down", "since": t.isoformat(), "last_alert": t.isoformat(), "alerts": 1}
    elif not ok:
        gap = (t - datetime.fromisoformat(st["last_alert"])).total_seconds()
        if gap >= (REPEAT_FIRST if st.get("alerts", 1) == 1 else REPEAT_NEXT):
            send(f"🔴 Сервер Клуба всё ещё не отвечает — уже {minutes(st['since'], t)} мин (с {hm(st['since'])} МСК).")
            st["last_alert"] = t.isoformat()
            st["alerts"] = st.get("alerts", 1) + 1

    if os.environ.get("SCHEDULE") == "17 3 1 * *":
        st["keepalive"] = t.strftime("%Y-%m")

    json.dump(st, open(STATE, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
