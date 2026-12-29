"""Read a daily marketplace export, build a brief and optionally send it."""

import argparse
import csv
import io
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


MIN_STOCK_DAYS = Decimal("7")
MAX_AD_SHARE = Decimal("0.15")
ORDER_DROP = Decimal("0.30")
REQUIRED_FIELDS = {"date", "sku", "orders", "revenue", "ad_spend", "stock"}
BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class ProductDay:
    day: date
    sku: str
    orders: int
    revenue: Decimal
    ad_spend: Decimal
    stock: int


@dataclass(frozen=True)
class Signal:
    priority: int
    sku: str
    reason: str
    action: str


def load_export(path: Path) -> list[ProductDay]:
    records = []
    seen = set()
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1251")
    with io.StringIO(text, newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";" if ";" in text.split("\n")[0] else ",")
        if not REQUIRED_FIELDS.issubset(reader.fieldnames or ()):
            raise ValueError(f"В CSV нужны столбцы: {', '.join(sorted(REQUIRED_FIELDS))}.")
        for row in reader:
            line = reader.line_num
            try:
                day = date.fromisoformat(row["date"].strip())
                sku = row["sku"].strip()
                orders = int(row["orders"])
                revenue = Decimal(row["revenue"].replace(",", "."))
                ad_spend = Decimal(row["ad_spend"].replace(",", "."))
                stock = int(row["stock"])
            except (ArithmeticError, AttributeError, TypeError, ValueError):
                raise ValueError(f"Строка {line}: проверьте дату и числовые поля.") from None
            if (
                not sku or len(sku) > 60 or not sku.isprintable()
                or stock < 0
                or orders < 0
                or not all(amount.is_finite() and amount >= 0 for amount in (revenue, ad_spend))
            ):
                raise ValueError(f"Строка {line}: нужен печатный SKU до 60 символов и конечные неотрицательные числа.")
            if (day, sku) in seen:
                raise ValueError(f"Строка {line}: повтор SKU {sku} за {day}.")
            seen.add((day, sku))
            records.append(ProductDay(day, sku, orders, revenue, ad_spend, stock))
    if not records:
        raise ValueError("CSV не содержит данных.")
    return records


def analyze(records: list[ProductDay]) -> tuple[date, int, list[Signal]]:
    by_sku: dict[str, list[ProductDay]] = defaultdict(list)
    for row in records:
        by_sku[row.sku].append(row)
    days = sorted({row.day for row in records})[-3:]
    if len(days) < 2 or (days[-1] - days[0]).days != len(days) - 1:
        raise ValueError("Нужны два или три последних последовательных дня.")

    signals = []
    for sku, rows in by_sku.items():
        window = sorted((row for row in rows if row.day in days), key=lambda row: row.day)
        if [row.day for row in window] != days:
            raise ValueError(f"{sku}: не хватает строк за дни расчётного окна.")
        latest = window[-1]
        mean_orders = Decimal(sum(row.orders for row in window)) / len(window)
        if mean_orders > 0:
            stock_days = latest.stock / mean_orders
            if stock_days < MIN_STOCK_DAYS:
                signals.append(Signal(1, sku, f"запаса на {stock_days:.1f} дн. ({latest.stock} шт.)", "уточнить срок поставки и при необходимости пополнить запас"))

        if latest.ad_spend > 0:
            if latest.revenue == 0:
                signals.append(Signal(2, sku, f"реклама {latest.ad_spend:f} ₽ при нулевой выручке", "проверить кампанию и корректность выгрузки"))
            else:
                ad_share = latest.ad_spend / latest.revenue
                if ad_share > MAX_AD_SHARE:
                    signals.append(Signal(2, sku, f"реклама — {ad_share:.1%} от выручки", "проверить ставки и конверсию, сопоставить расходы с маржой"))

        baseline = Decimal(sum(row.orders for row in window[:-1])) / (len(window) - 1)
        if baseline > 0:
            drop = (baseline - latest.orders) / baseline
            if drop >= ORDER_DROP:
                signals.append(Signal(3, sku, f"заказы снизились на {drop:.0%} ({latest.orders} против {baseline:.1f} в среднем)", "проверить наличие, цену и изменения трафика"))

    return days[-1], len(by_sku), sorted(signals, key=lambda signal: (signal.priority, signal.sku))


def render(day: date, sku_count: int, signals: list[Signal]) -> str:
    affected = len({signal.sku for signal in signals})
    lines = [f"Утренняя сводка · данные за {day:%d.%m.%Y}", f"Требуют внимания: {affected} из {sku_count} SKU.", ""]
    lines.extend(f"• {s.sku}: {s.reason}. Действие: {s.action}." for s in signals[:10])
    if not signals:
        lines.append("Сигналов по заданным правилам нет.")
    if len(signals) > 10:
        lines.append(f"В сообщении первые 10 из {len(signals)} сигналов. Полный текст сохранён локально.")
    return "\n".join(lines)


def save_report(path: Path, summary: str, signals: list[Signal]) -> None:
    full_report = summary
    if len(signals) > 10:
        full_report += "\n\nОстальные сигналы:\n" + "\n".join(
            f"• {s.sku}: {s.reason}. Действие: {s.action}." for s in signals[10:]
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(full_report + "\n", encoding="utf-8")


def send_telegram(text: str, token: str, chat_id: str) -> int:
    if not token or not chat_id:
        raise ValueError("Для отправки задайте TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID.")
    if len(text.encode("utf-16-le")) // 2 > 4096:
        raise ValueError("Сводка слишком длинная для одного сообщения Telegram. Локальный отчёт сохранён.")
    request = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"Telegram отклонил запрос (HTTP {error.code}). Проверьте доступ бота к чату.") from None
    except (OSError, URLError, ValueError):
        raise RuntimeError("Не удалось подтвердить отправку. Перед повтором проверьте, появилось ли сообщение в чате.") from None

    message = result.get("result") if isinstance(result, dict) and result.get("ok") is True else None
    if not isinstance(message, dict) or type(message.get("message_id")) is not int:
        raise RuntimeError("Telegram не вернул подтверждение отправки.")
    return message["message_id"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=BASE_DIR / "data" / "sample.csv")
    parser.add_argument("--output", type=Path, default=BASE_DIR / "out" / "brief.txt")
    parser.add_argument("--send", action="store_true", help="отправить сводку в Telegram")
    args = parser.parse_args()
    try:
        if args.csv.resolve() == args.output.resolve():
            raise ValueError("Укажите другой путь для отчёта, чтобы сохранить исходный CSV.")
        day, sku_count, signals = analyze(load_export(args.csv))
        summary = render(day, sku_count, signals)
        save_report(args.output, summary, signals)
        print(summary)
        if args.send:
            import connections
            settings = connections.effective(connections.read())
            message_id = send_telegram(
                summary, settings["TELEGRAM_BOT_TOKEN"], settings["TELEGRAM_CHAT_ID"]
            )
            print(f"Telegram подтвердил отправку (message_id={message_id}).")
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
