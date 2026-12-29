"""Choose one approved next step for each product. Facts never come from the model."""
import json
from urllib.request import Request, urlopen
from brief import BASE_DIR

MODEL = "openai/gpt-oss-120b"


def options(first, stock):
    if first.priority == 1:
        return ["Уточнить ближайшую поставку и пополнить запас.",
                "Проверить поставки в пути и остатки на других складах."]
    if first.priority == 2:
        if not stock.revenue:
            return ["Сверить расходы с отчётом продаж и проверить кампанию.",
                    "Проверить доступность карточки и учёт заказов."]
        return ["Сопоставить ставки и конверсию с маржой.",
                "Разобрать расходы по запросам и проверить конверсию."]
    return ["Проверить наличие, цену и изменения трафика.",
            "Сравнить позиции в поиске и условия акции с прошлыми днями."]


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Повтор ключа")
        result[key] = value
    return result


def verify(raw, tasks):
    result = json.loads(raw, object_pairs_hook=unique)
    if type(result) is not dict or set(result) != {"choices"}:
        raise ValueError("Лишние поля")
    choices = result["choices"]
    if type(choices) is not dict or set(choices) != {t["id"] for t in tasks}:
        raise ValueError("Состав товаров изменён")
    selected = []
    for task in tasks:
        index = choices[task["id"]]
        if type(index) is not int or not 0 <= index < len(task["actions"]):
            raise ValueError("Неизвестное действие")
        selected.append(task["actions"][index])
    return selected


def recommend(tasks, key):
    body = {"model": MODEL, "temperature": 0, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": (BASE_DIR / "PROMPT.md").read_text(encoding="utf-8-sig")},
                         {"role": "user", "content": json.dumps(tasks, ensure_ascii=False)}]}
    request = Request("https://api.groq.com/openai/v1/chat/completions",
                      data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key,
                      "Content-Type": "application/json", "User-Agent": "PulseBrief/1.0"})
    with urlopen(request, timeout=18) as response:
        raw = json.load(response)["choices"][0]["message"]["content"]
    return verify(raw, tasks)
