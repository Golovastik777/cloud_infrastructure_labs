"""Демо-ВМ с тегами и бюджет в локальном эмуляторе AWS (moto).

    docker compose exec moto python /lab/scripts/demo.py vm-create
    docker compose exec moto python /lab/scripts/demo.py vm-show
    docker compose exec moto python /lab/scripts/demo.py untagged
    docker compose exec moto python /lab/scripts/demo.py budget
    docker compose exec moto python /lab/scripts/demo.py vm-delete

Все запросы идут только на AWS_ENDPOINT_URL. Без него скрипт не запустится,
чтобы случайно не создать ресурсы в настоящем облаке.
"""

import os
import sys
from urllib.parse import urlparse

import boto3

REQUIRED = ("env", "project", "team", "cost_center")
DEMO_TAGS = {
    "Name": "neoshop-demo-web",
    "env": "test",
    "project": "neoshop",
    "team": "web",
    "cost_center": "ecommerce",
}
BUDGET = "neoshop-demo-budget"
ACCOUNT = "123456789012"  # номер учётной записи, который moto использует по умолчанию
LIMIT_USD = "1"
THRESHOLDS = (50, 90)
SUBSCRIBER = "finops@neoshop.example"

endpoint = os.environ.get("AWS_ENDPOINT_URL", "")
if urlparse(endpoint).hostname not in ("localhost", "127.0.0.1", "moto"):
    sys.exit("AWS_ENDPOINT_URL должен указывать на локальный moto")

ec2 = boto3.client("ec2", endpoint_url=endpoint)
budgets = boto3.client("budgets", endpoint_url=endpoint, region_name="us-east-1")


def instances():
    for reservation in ec2.describe_instances()["Reservations"]:
        yield from reservation["Instances"]


def tags_of(instance):
    return {t["Key"]: t["Value"] for t in instance.get("Tags", [])}


def run(tags):
    image = ec2.describe_images(Owners=["amazon"])["Images"][0]["ImageId"]
    params = dict(ImageId=image, InstanceType="t2.micro", MinCount=1, MaxCount=1)
    if tags:
        pairs = [{"Key": k, "Value": v} for k, v in tags.items()]
        # Теги сразу на ВМ и на диск: иначе расход диска останется без владельца.
        params["TagSpecifications"] = [
            {"ResourceType": "instance", "Tags": pairs},
            {"ResourceType": "volume", "Tags": pairs},
        ]
    return ec2.run_instances(**params)["Instances"][0]["InstanceId"]


def vm_create():
    for instance in instances():
        if tags_of(instance).get("Name") == DEMO_TAGS["Name"] and instance["State"]["Name"] == "running":
            print("демо-ВМ уже есть:", instance["InstanceId"])
            return vm_show()
    print("создана демо-ВМ:", run(DEMO_TAGS))
    vm_show()


def vm_show():
    head = ("instance", "type", "state", *REQUIRED)
    rows = [
        (i["InstanceId"], i["InstanceType"], i["State"]["Name"], *(tags_of(i).get(k, "—") for k in REQUIRED))
        for i in instances()
    ]
    widths = [max(len(str(r[n])) for r in [head, *rows]) for n in range(len(head))]
    for row in [head, *rows]:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths)))
    missing = [
        i["InstanceId"]
        for i in instances()
        if i["State"]["Name"] != "terminated" and not all(tags_of(i).get(k) for k in REQUIRED)
    ]
    print("\nбез обязательных тегов:", ", ".join(missing) if missing else "нет")


def untagged():
    """Вторая ВМ без тегов: показать «чёрную дыру» в проверке."""
    print("создана ВМ без тегов:", run(None))
    vm_show()


def budget():
    existing = budgets.describe_budgets(AccountId=ACCOUNT).get("Budgets", [])
    if not any(b["BudgetName"] == BUDGET for b in existing):
        budgets.create_budget(
            AccountId=ACCOUNT,
            Budget={
                "BudgetName": BUDGET,
                "BudgetLimit": {"Amount": LIMIT_USD, "Unit": "USD"},
                "TimeUnit": "MONTHLY",
                "BudgetType": "COST",
            },
            NotificationsWithSubscribers=[
                {
                    "Notification": {
                        "NotificationType": "ACTUAL",
                        "ComparisonOperator": "GREATER_THAN",
                        "Threshold": threshold,
                        "ThresholdType": "PERCENTAGE",
                    },
                    "Subscribers": [{"SubscriptionType": "EMAIL", "Address": SUBSCRIBER}],
                }
                for threshold in THRESHOLDS
            ],
        )
    b = budgets.describe_budget(AccountId=ACCOUNT, BudgetName=BUDGET)["Budget"]
    limit = float(b["BudgetLimit"]["Amount"])
    print(f"бюджет: {b['BudgetName']}, лимит {limit:g} {b['BudgetLimit']['Unit']}, период {b['TimeUnit']}")
    notes = budgets.describe_notifications_for_budget(AccountId=ACCOUNT, BudgetName=BUDGET)["Notifications"]
    for n in sorted(notes, key=lambda n: n["Threshold"]):
        at = limit * n["Threshold"] / 100
        print(f"  алерт {n['Threshold']:g}% ({n['NotificationType']}): расход больше {at:g} {b['BudgetLimit']['Unit']}")


def vm_delete():
    ids = [i["InstanceId"] for i in instances() if i["State"]["Name"] != "terminated"]
    if ids:
        ec2.terminate_instances(InstanceIds=ids)
    print("удалено ВМ:", len(ids))
    vm_show()
    print("дисков осталось:", len(ec2.describe_volumes()["Volumes"]))


COMMANDS = {"vm-create": vm_create, "vm-show": vm_show, "untagged": untagged, "budget": budget, "vm-delete": vm_delete}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit("использование: demo.py " + "|".join(COMMANDS))
    COMMANDS[sys.argv[1]]()
