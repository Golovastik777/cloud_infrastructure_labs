"""Проходит вход через Keycloak без браузера и печатает каждый редирект.

Запуск: scripts/check-sso.sh. Пароль пользователя берётся из .env и не печатается.
"""

import html
import http.cookiejar
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request

CTX = ssl.create_default_context(cafile="/ca.crt")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


class Browser:
    """Куки общие на все сайты, как в одном окне браузера."""

    def __init__(self):
        self.o = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=CTX), NoRedirect)

    def go(self, url, data=None, quiet=False):
        """Идёт по редиректам до обычной страницы."""
        for _ in range(12):
            body = urllib.parse.urlencode(data).encode() if data is not None else None
            try:
                r = self.o.open(urllib.request.Request(url, body), timeout=60)
            except urllib.error.HTTPError as e:
                r = e
            p = urllib.parse.urlsplit(url)
            if not quiet:
                print(f"  {r.status} {'POST' if body is not None else 'GET ':4} {p.netloc}{p.path}"
                      + (f"  [{', '.join(sorted(urllib.parse.parse_qs(p.query)))}]" if p.query else ""))
            if r.status not in (301, 302, 303, 307):
                return url, r.status, r.read().decode(errors="replace")
            url, data = urllib.parse.urljoin(url, r.headers["Location"]), None
        sys.exit("слишком много редиректов")


def keycloak_login(b, url, page):
    form = re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', page)
    if not form:
        return url, page, False
    print("  — форма входа Keycloak, отправляю логин и пароль —")
    url, _, page = b.go(html.unescape(form[1]), {"username": "anna", "password": os.environ["SSO_USER_PASSWORD"]})
    return url, page, True


b = Browser()

print("GitLab:")
_, _, page = b.go("https://gitlab.neoshop.test/users/sign_in", quiet=True)
token = re.search(r'name="csrf-token" content="([^"]+)"', page)[1]
url, _, page = b.go("https://gitlab.neoshop.test/users/auth/openid_connect", {"authenticity_token": html.unescape(token)})
url, page, asked = keycloak_login(b, url, page)
_, code, me = b.go("https://gitlab.neoshop.test/api/v4/user", quiet=True)
who = re.search(r'"username":"([^"]+)"', me)
print("  => вошёл как", who[1] if who else f"НЕ ВОШЁЛ ({url}, {code})", "| пароль спрошен:", "да" if asked else "нет")

print("Grafana (то же окно браузера):")
url, _, page = b.go("https://grafana.neoshop.test/login/generic_oauth")
url, page, asked = keycloak_login(b, url, page)
_, code, me = b.go("https://grafana.neoshop.test/api/user", quiet=True)
_, _, orgs = b.go("https://grafana.neoshop.test/api/user/orgs", quiet=True)
who, role = re.search(r'"login":"([^"]+)"', me), re.search(r'"role":"([^"]+)"', orgs)
print("  => вошёл как", who[1] if who else f"НЕ ВОШЁЛ ({url}, {code})", "| роль:", role[1] if role else "-",
      "| пароль спрошен:", "да" if asked else "нет")
