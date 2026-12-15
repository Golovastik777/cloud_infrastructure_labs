"""Расчёт затрат NeoShop по прайс-листу Yandex Cloud. Печатает таблицы в Markdown.

    python3 scripts/calc.py

Формула та же, что в документации Yandex Cloud:
часы × (vCPU × цена vCPU + ГБ RAM × цена ГБ RAM). Месяц = 720 часов (30 дней).
Размеры ВМ и загрузка — условные, так требует задание. Цены — из data/prices-*.json.
"""

import json
from pathlib import Path

P = json.loads((Path(__file__).parent.parent / "data/prices-yandex-2026-12-15.json").read_text())
CPU, DISK, S3 = P["compute_per_hour"], P["disk_gb_hour"], P["object_storage_gb_hour"]

MONTH = 720           # часов в месяце, круглосуточно
PEAK = 5 * 30         # вечерний пик 18:00–23:00 каждый день
WORK = 10 * 22        # рабочие часы тестовой среды
GB_STATIC, GB_BACKUP_MONTH, BACKUP_MONTHS = 500, 1024, 24.3  # 730 дней хранения, Лаба 5


def vm(size, model, hours, count=1):
    vcpu, ram = size
    return count * hours * (vcpu * CPU[model]["vcpu"] + ram * CPU[model]["ram_gb"])


def rub(x):
    return f"{x:,.0f}".replace(",", " ")


def pct(before, after):
    return f"{(before - after) / before * 100:.0f}%"


def table(title, head, rows):
    print(f"\n### {title}\n\n| " + " | ".join(head) + " |\n|" + " --- |" * len(head))
    for r in rows:
        print("| " + " | ".join(str(c) for c in r) + " |")


WEB0, WEB1 = (4, 8), (2, 4)
API0, API1 = (4, 16), (4, 8)
DB = (8, 32)
TEST0, TEST1 = (4, 8), (2, 4)

# 1. Одна ВМ исходного размера: On-Demand 24/7 и выбранная модель
one = [
    ("ВМ-1 (web), база", vm(WEB0, "on_demand", MONTH), vm(WEB0, "cvos_1y", MONTH)),
    ("ВМ-1 (web), пик", vm(WEB0, "on_demand", MONTH), vm(WEB0, "on_demand", PEAK)),
    ("ВМ (api), база", vm(API0, "on_demand", MONTH), vm(API0, "cvos_1y", MONTH)),
    ("ВМ (api), пик", vm(API0, "on_demand", MONTH), vm(API0, "on_demand", PEAK)),
    ("ВМ-2 (db)", vm(DB, "on_demand", MONTH), vm(DB, "cvos_1y", MONTH)),
    ("ВМ-3 (test)", vm(TEST0, "on_demand", MONTH), vm(TEST0, "on_demand", WORK)),
]
rows = [(n, rub(a), rub(b), rub(a - b), pct(a, b)) for n, a, b in one]
sa, sb = sum(r[1] for r in one), sum(r[2] for r in one)
rows.append(("**Итого**", rub(sa), rub(sb), rub(sa - sb), pct(sa, sb)))
table("Одна ВМ: On-Demand 24/7 и выбранная модель", ("ВМ", "On-Demand", "Выбранная", "Экономия ₽", "Экономия %"), rows)

# 2. Тестовая ВМ: варианты
table("Тестовая ВМ 4/8: варианты", ("Вариант", "₽/мес"), [
    ("On-Demand 24/7", rub(vm(TEST0, "on_demand", MONTH))),
    ("On-Demand по расписанию", rub(vm(TEST0, "on_demand", WORK))),
    ("CVoS 1 год (платится 24/7)", rub(vm(TEST0, "cvos_1y", MONTH))),
    ("Прерываемая по расписанию", rub(vm(TEST0, "preemptible", WORK))),
])
print(f"\nCVoS 1 год выгоден при работе больше {CPU['cvos_1y']['vcpu'] / CPU['on_demand']['vcpu'] * 100:.0f}% часов месяца")

# 3. Rightsizing, одна ВМ, On-Demand 24/7
rs = [("web", WEB0, WEB1), ("api", API0, API1), ("db, вариант 6/30", DB, (6, 30)), ("db, вариант 4/32", DB, (4, 32)), ("test", TEST0, TEST1)]
table("Rightsizing одной ВМ (On-Demand 24/7)", ("ВМ", "Было", "Стало", "Было ₽", "Стало ₽", "Экономия"), [
    (n, "/".join(map(str, a)), "/".join(map(str, b)), rub(vm(a, "on_demand", MONTH)), rub(vm(b, "on_demand", MONTH)),
     pct(vm(a, "on_demand", MONTH), vm(b, "on_demand", MONTH))) for n, a, b in rs])

# 4. Хранилище: 1 ТБ в трёх классах и бэкапы по жизненному циклу
tb = {k: 1024 * MONTH * v for k, v in S3.items()}
table("1 ТБ в месяц по классам", ("Класс", "₽/ГБ", "₽/ТБ", "Дешевле Standard"), [
    (k, f"{MONTH * S3[k]:.2f}".replace(".", ","), rub(v), pct(tb["standard"], v)) for k, v in tb.items()])
b_std = GB_BACKUP_MONTH * MONTH * BACKUP_MONTHS * S3["standard"]
b_lc = GB_BACKUP_MONTH * MONTH * (1 * S3["standard"] + 2 * S3["cold"] + (BACKUP_MONTHS - 3) * S3["ice"])
static = GB_STATIC * MONTH * S3["standard"]
print(f"\nбэкапы, всё в Standard: {rub(b_std)}; Standard 30 дн → Cold до 90 → Ice: {rub(b_lc)}; экономия {pct(b_std, b_lc)}; статика {rub(static)}")

# 5. Диски: CVoS на них не действует, платятся и у выключенной ВМ
d_app = MONTH * 30 * DISK["network-ssd"]
d_db = MONTH * 558 * (2 * DISK["network-ssd-io-m3"] + DISK["network-ssd"])
d_test = MONTH * 50 * DISK["network-hdd"]
disks_before = 12 * d_app + d_db + d_test
peak_share = PEAK / MONTH
disks_after = 6 * d_app + 6 * d_app * peak_share + d_db + d_test
print(f"диски: было {rub(disks_before)}, стало {rub(disks_after)} (БД {rub(d_db)}, test {rub(d_test)})")


# 6. Вся среда по шагам
def fleet(web, api, test, models, scaled):
    base, peak_h = models, PEAK if scaled else MONTH
    return (vm(web, base, MONTH, 3) + vm(web, "on_demand", peak_h, 3) + vm(api, base, MONTH, 3)
            + vm(api, "on_demand", peak_h, 3) + vm(DB, base, MONTH, 3) + vm(test, "on_demand", WORK if scaled else MONTH))


steps = [
    ("0. Всё On-Demand 24/7, исходные размеры, бэкапы в Standard", fleet(WEB0, API0, TEST0, "on_demand", False), disks_before, b_std + static),
    ("1. Rightsizing web, api, test", fleet(WEB1, API1, TEST1, "on_demand", False), disks_before, b_std + static),
    ("2. Автомасштабирование и расписание test", fleet(WEB1, API1, TEST1, "on_demand", True), disks_after, b_std + static),
    ("3. CVoS на год на базу", fleet(WEB1, API1, TEST1, "cvos_1y", True), disks_after, b_std + static),
    ("4. Классы хранения для бэкапов", fleet(WEB1, API1, TEST1, "cvos_1y", True), disks_after, b_lc + static),
]
t0 = sum(steps[0][1:])
table("Среда NeoShop по шагам, ₽/мес", ("Шаг", "ВМ", "Диски", "Хранилище", "Всего", "К исходному"), [
    (n, rub(a), rub(b), rub(c), rub(a + b + c), f"−{pct(t0, a + b + c)}" if i else "—") for i, (n, a, b, c) in enumerate(steps)])
print(f"\nтолько ВМ: {pct(steps[0][1], steps[-1][1])}; ВМ и диски: {pct(sum(steps[0][1:3]), sum(steps[-1][1:3]))}")
s = fleet(WEB0, API0, TEST0, "on_demand", True) + disks_after + b_lc + static
e = sum(steps[-1][1:])
print(f"если автомасштабирование, расписание и классы хранения уже были: {rub(s)} → {rub(e)}, экономия {pct(s, e)}")
m = fleet(WEB1, API1, TEST1, "cvos_1y", True)
n = fleet(WEB1, API1, TEST1, "on_demand", True)
print(f"эффект одной смены модели (CVoS на базу) на ВМ: {pct(n, m)}")

# 7. Кто сколько тратит после оптимизации: разбивка по тегам team и cost_center
half = 3 * d_app * (1 + peak_share)
teams = [
    ("web", "ecommerce", vm(WEB1, "cvos_1y", MONTH, 3) + vm(WEB1, "on_demand", PEAK, 3) + half + static),
    ("backend", "ecommerce", vm(API1, "cvos_1y", MONTH, 3) + vm(API1, "on_demand", PEAK, 3) + half),
    ("data", "ecommerce", vm(DB, "cvos_1y", MONTH, 3) + d_db + b_lc),
    ("qa", "rnd", vm(TEST1, "on_demand", WORK) + d_test),
]
assert abs(sum(x[2] for x in teams) - e) < 1
table("Расход по командам после оптимизации", ("team", "cost_center", "₽/мес", "Доля"), [(a, b, rub(c), f"{c / e * 100:.0f}%") for a, b, c in teams])
