"""Local-only dashboard. Start with python server.py."""
import json
import os
import secrets
import re
from urllib.request import Request, urlopen
from threading import RLock

import tempfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError

import advisor
import connections
from brief import BASE_DIR, analyze, load_export, send_telegram

PORT = 8031
HOST = f"127.0.0.1:{PORT}"
KEYS = connections.KEYS
saved = {}
config = connections.effective(saved)
storage_error = False


def restore():
    global storage_error
    try:
        saved.update(connections.read())
        config.update(connections.effective(saved))
    except RuntimeError as error:
        storage_error = True
        print(error, flush=True)


reports = {}
sent = set()


def build(path):
    records = load_export(path)
    day, count, signals = analyze(records)
    days = sorted({r.day for r in records})[-3:]
    totals = []
    for d in days:
        rows = [r for r in records if r.day == d]
        totals.append(dict(day=d.strftime("%d.%m"), revenue=float(sum(r.revenue for r in rows)),
                           orders=sum(r.orders for r in rows), ad=float(sum(r.ad_spend for r in rows))))
    products, tasks = [], []
    for sku in dict.fromkeys([s.sku for s in signals] + sorted({r.sku for r in records})):
        history = sorted((r for r in records if r.sku == sku and r.day in days), key=lambda r:r.day)
        issues = [s for s in signals if s.sku == sku]
        facts = [s.reason for s in issues]
        orders = [r.orders for r in history]
        last = history[-1]
        actions = advisor.options(issues[0], last) if issues else []
        if issues:
            tasks.append(dict(id=f"p{len(tasks)}", facts=facts, orders=orders,
                              stock=last.stock, actions=actions))
        products.append(dict(sku=sku, facts=facts, priorities=[s.priority for s in issues],
                             action=actions[0] if actions else "", orders=orders,
                             stock=[r.stock for r in history], revenue=[float(r.revenue) for r in history],
                             ad=[float(r.ad_spend) for r in history]))
    return dict(date=day.strftime("%d.%m.%Y"), totals=totals, products=products, count=count,
                affected=len(tasks), signals=len(signals), mode="local"), tasks


def compose(report):
    lines = [f"Утренняя сводка · {report['date']}",
             f"Требуют внимания {report['affected']} из {report['count']} товаров."]
    for p in report["products"]:
        if p["facts"]:
            lines.append("\n" + p["sku"] + " · " + ", ".join(p["facts"]) + ".\n" + p["action"])
    if not report["affected"]:
        lines.append("По заданным правилам отклонений нет.")
    return "\n".join(lines)


def save(report, tasks):
    report["text"] = compose(report)
    report["id"] = secrets.token_hex(16)
    path = BASE_DIR / "out" / "brief.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text(report["text"] + "\n", encoding="utf-8")
    reports[report["id"]] = (report, tasks)
    while len(reports) > 10:
        old = next(iter(reports))
        reports.pop(old)
        sent.discard(old)
    return report


def readiness():
    return dict(ai=bool(config[KEYS[0]]), tg=all(config[k] for k in KEYS[1:]),
                persistent=connections.WINDOWS, saved=bool(saved), storage_error=storage_error)


lock = RLock()

def process(route, data):
    with lock:
        return dispatch(route, data)


def find_chat(token, code):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise ValueError("Введите токен от BotFather.")
    if not re.fullmatch(r"pulse-[a-f0-9]{12}", code):
        raise ValueError("Откройте настройки заново.")
    request = Request(f"https://api.telegram.org/bot{token}/getUpdates", data=b"timeout=0")
    try:
        with urlopen(request, timeout=10) as response:
            updates = json.load(response)["result"]
    except HTTPError as exc:
        if exc.code == 409:
            raise ValueError("У бота активен webhook или другой получатель. Используйте отдельного бота.") from None
        raise ValueError(f"Telegram вернул HTTP {exc.code}. Проверьте токен.") from None
    except (OSError, KeyError, ValueError):
        raise ValueError("Не удалось получить ответ Telegram. Проверьте подключение.") from None
    matches = set()
    for update in updates:
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        if chat.get("type") == "private" and msg.get("text", "").strip() == code:
            matches.add(chat["id"])
    if len(matches) != 1:
        raise ValueError("Отправьте код в личный чат именно с вашим ботом и повторите поиск.")
    return {"chat_id": str(matches.pop())}


def dispatch(route, data):
    if route == "/find-chat":
        return find_chat(data.get("token", "").strip() or config[KEYS[1]], data.get("code", ""))
    if route in ("/config", "/forget"):
        global storage_error
        updated = {}
        if route == "/config":
            if storage_error:
                raise RuntimeError("Хранилище недоступно. Проверьте настройки Windows.")
            updated = saved.copy()
            for key in KEYS:
                value = data.get(key, "").strip()
                if value:
                    updated[key] = value
        connections.write(updated)
        saved.clear()
        saved.update(updated)
        config.update(connections.effective(saved))
        storage_error = False
        return readiness()
    if route == "/sample":
        return save(*build(BASE_DIR / "data/sample.csv"))
    if route == "/upload":
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "upload.csv"
            path.write_bytes(data)
            return save(*build(path))
    ref = data.get("id")
    if ref not in reports:
        raise ValueError("Отчёт устарел. Загрузите файл ещё раз.")
    report, tasks = reports[ref]
    if route == "/ai":
        if not tasks or not readiness()["ai"]:
            raise ValueError("Для AI нужны сигналы и ключ Groq.")
        report = dict(report, products=[dict(p) for p in report["products"]])
        try:
            actions = advisor.recommend(tasks, config[KEYS[0]])
            report["mode"] = "verified"
        except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError) as error:
            actions = [t["actions"][0] for t in tasks]
            report["mode"] = "fallback"
            report["notice"] = (f"Groq вернул HTTP {error.code}." if isinstance(error, HTTPError)
                                else "Нет связи с Groq." if isinstance(error, OSError)
                                else "Ответ AI не прошёл проверку формата, товаров или действий.")
        for p, action in zip(report["products"], actions):
            p["action"] = action
        return save(report, tasks)
    if route == "/send":
        if ref in sent:
            raise ValueError("Эта сводка уже отправлена.")
        message_id = send_telegram(report["text"], config[KEYS[1]], config[KEYS[2]])
        sent.add(ref)
        return {"message_id": message_id}
    raise ValueError("Неизвестная команда.")


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.reply({}, 403)
        if self.path == "/status":
            return self.reply(readiness())
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                 "/style.css": ("style.css", "text/css")}
        if self.path == "/sample.csv":
            return self.reply((BASE_DIR / "data/sample.csv").read_bytes(), mime="text/csv")
        if self.path not in files:
            return self.reply({}, 404)
        name, mime = files[self.path]
        self.reply((BASE_DIR / "web" / name).read_bytes(), mime=mime)

    def do_POST(self):
        if self.headers.get("Host") != HOST or self.headers.get("Origin") != "http://" + HOST:
            return self.reply({}, 403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 1_000_000:
                raise ValueError("Выберите непустой CSV до 1 МБ.")
            raw = self.rfile.read(length)
            data = raw if self.path == "/upload" else json.loads(raw)
            self.reply(process(self.path, data))
        except (ValueError, RuntimeError) as exc:
            self.reply({"error": str(exc)}, 400)
        except Exception:
            self.reply({"error": "Проверьте формат CSV и доступ к папке out."}, 400)


if __name__ == "__main__":
    ThreadingHTTPServer.allow_reuse_address = False
    import sys
    import webbrowser
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as httpd:
        restore()
        print(f"Пульс · http://{HOST}   Остановка: Ctrl+C", flush=True)
        for label, key in (("Groq", "ai"), ("Telegram", "tg")):
            print(label, "· настройки заданы" if readiness()[key] else "· требуется настройка")
        if "--open" in sys.argv:
            webbrowser.open(f"http://{HOST}/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
