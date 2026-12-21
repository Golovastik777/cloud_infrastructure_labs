"""Настраивает GitLab через API: группа, проект, раннеры, код сервиса, доступ.

Запускается из scripts/gitlab-setup.sh. Повторный запуск безопасен:
существующие группа, проект и раннеры не создаются второй раз.
"""

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "http://gitlab/api/v4"
SECRETS = Path("/lab/.secrets")
SERVICE = Path("/lab/service")
TOKEN = (SECRETS / "gitlab-token").read_text().strip()
SSO_USER = "anna"
SKIP = {"__pycache__", ".pytest_cache", ".ruff_cache", ".DS_Store"}


def call(method, path, /, **data):
    req = urllib.request.Request(
        f"{API}{path}",
        method=method,
        data=json.dumps(data).encode() if data else None,
        headers={"PRIVATE-TOKEN": TOKEN, "Content-Type": "application/json", "Host": "gitlab.neoshop.test"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == "GET":
            return None
        sys.exit(f"{method} {path}: HTTP {e.code} {e.read().decode()[:300]}")


def settings():
    # Аккаунты заводит только Keycloak: самостоятельная регистрация выключена.
    call("PUT", "/application/settings", signup_enabled=False, auto_devops_enabled=False)
    print("настройки: регистрация и Auto DevOps выключены")


def project():
    group = call("GET", "/groups/neoshop") or call(
        "POST", "/groups", name="NeoShop", path="neoshop", visibility="private")
    proj = call("GET", "/projects/neoshop%2Fapi") or call(
        "POST", "/projects", name="api", namespace_id=group["id"], visibility="private",
        description="API-бэкенд NeoShop")
    print("проект:", proj["path_with_namespace"])
    return group, proj


def runner(group, tag):
    """Создаёт раннер и кладёт его токен в .secrets (GitLab показывает токен один раз)."""
    path = SECRETS / f"{tag}.token"
    if path.exists():
        return print("раннер уже есть:", tag)
    r = call("POST", "/user/runners", runner_type="group_type", group_id=group["id"],
             description=tag, tag_list=tag, run_untagged=False)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(r["token"])
    print("раннер создан:", tag)


def push_code(proj):
    """Один коммит с текущим содержимым service/. Если ничего не изменилось, коммита нет."""
    pid = proj["id"]
    actions = []
    for f in sorted(SERVICE.rglob("*")):
        if not f.is_file() or SKIP & set(f.parts):
            continue
        name = f.relative_to(SERVICE).as_posix()
        content = f.read_bytes()
        old = call("GET", f"/projects/{pid}/repository/files/{urllib.parse.quote(name, safe='')}?ref=main")
        if old and base64.b64decode(old["content"]) == content:
            continue
        actions.append({"action": "update" if old else "create", "file_path": name,
                        "encoding": "base64", "content": base64.b64encode(content).decode()})
    if not actions:
        return print("код: без изменений")
    call("POST", f"/projects/{pid}/repository/commits", branch="main",
         commit_message=f"NeoShop API: обновление ({len(actions)} файлов)", actions=actions)
    print("код: отправлено файлов —", len(actions))


def member(group):
    """Аккаунт появляется после первого входа через Keycloak, тогда же выдаём доступ."""
    users = call("GET", f"/users?username={SSO_USER}")
    if not users:
        return print(f"пользователь {SSO_USER} ещё не входил: доступ выдам при следующем запуске")
    uid = users[0]["id"]
    if not call("GET", f"/groups/{group['id']}/members/{uid}"):
        call("POST", f"/groups/{group['id']}/members", user_id=uid, access_level=40)
    print(f"пользователь {SSO_USER}: Maintainer в группе neoshop")


if __name__ == "__main__":
    settings()
    g, p = project()
    runner(g, "neoshop-static")
    runner(g, "neoshop-dynamic")
    member(g)
    if "--no-code" not in sys.argv:
        push_code(p)
