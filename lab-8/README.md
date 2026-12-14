# Лаба 8 — ELK для логов NeoShop

Логи интернет-магазина NeoShop: Elasticsearch и Kibana на одном узле, поиск и агрегации, ротация через ILM и rollover, мониторинг кластера в Prometheus и Grafana. Всё запускается локально через Docker Compose.

| Компонент | Версия | Адрес |
| --- | --- | --- |
| Elasticsearch | 9.6.0 | http://localhost:9200 |
| Kibana | 9.6.0 | http://localhost:5601 |
| elasticsearch_exporter | 1.11.0 | http://localhost:9114/metrics |
| Prometheus | 3.17.0 | http://localhost:9090 |
| Grafana | 13.4.0 | http://localhost:3000 (дашборд открыт без входа, только чтение) |

Все порты открыты только на `127.0.0.1`. Авторизация в Elasticsearch выключена осознанно: стенд локальный, наружу не смотрит. В проде так нельзя, там включается встроенная security, пароли выносятся в менеджер секретов, а у Kibana и экспортера свои пользователи с минимальными правами (Лаба 7). Пароль администратора Grafana лежит в `.env`; в репозитории только `.env.example`.

## Запуск

```bash
cp .env.example .env              # и задать свой GRAFANA_ADMIN_PASSWORD
docker compose up -d --wait       # ~1–2 минуты, пока Kibana не станет healthy
./scripts/part2_load.sh           # часть 2: индекс neoshop-logs с маппингом + 48 записей
./scripts/part3_ilm.sh            # часть 3: ILM-политика, шаблон, первый индекс с алиасом
python3 scripts/feed_logs.py --docs 30000   # налить ~4.5 МБ логов в алиас, чтобы сработал rollover
```

Остановить и удалить вместе с данными: `docker compose down -v`.

Нужно около 3 ГБ памяти: Elasticsearch ~1.5 ГБ (heap 1 ГБ), Kibana ~1 ГБ, остальное — около 0.5 ГБ.

## Структура

```text
lab-8/
├── docker-compose.yml          # Elasticsearch, Kibana, экспортер, Prometheus, Grafana
├── .env.example
├── configs/
│   ├── elasticsearch/          # маппинг neoshop-logs, ILM-политика, шаблон индекса, первый индекс с алиасом
│   ├── kibana/kibana.yml       # телеметрия выключена
│   ├── prometheus/             # prometheus.yml, alerts.yml (три алерта)
│   └── grafana/                # источник данных, провайдер и дашборд
├── data/neoshop-logs.ndjson    # 48 тестовых записей логов NeoShop
├── queries/                    # тела запросов поиска и агрегации
├── scripts/                    # генерация логов, загрузка, ILM, налив в алиас, генерация дашборда
└── screenshots/
```

---

## Часть 1. Elasticsearch + Kibana и статус кластера

Elasticsearch запущен одним узлом (`discovery.type: single-node`), heap фиксированный, `-Xms1g -Xmx1g`. Kibana стартует после того, как у Elasticsearch прошла проверка здоровья.

`GET _cluster/health` сразу после запуска, до своих индексов:

```json
{
  "cluster_name" : "neoshop-logs",
  "status" : "yellow",
  "number_of_nodes" : 1,
  "active_primary_shards" : 52,
  "active_shards" : 52,
  "unassigned_shards" : 3
}
```

После создания `neoshop-logs` (1 primary, 1 реплика — значения по умолчанию, записаны в маппинге явно):

```json
{
  "status" : "yellow",
  "number_of_nodes" : 1,
  "active_primary_shards" : 55,
  "active_shards" : 55,
  "unassigned_shards" : 4,
  "unassigned_primary_shards" : 0,
  "active_shards_percent_as_number" : 93.2
}
```

**Статус yellow.**
- Все primary-шарды размещены (`unassigned_primary_shards: 0`), поэтому данные доступны и на чтение, и на запись.
- Не размещены 4 реплики:
  - одна у `neoshop-logs`;
  - три у служебных индексов, которые Kibana 9.6 создаёт сама при старте: `.kibana-threat-reports`, `.kibana-threat-intel-sources`, `.threat-intel-indicators`, у каждого `number_of_replicas: 1`.

Поэтому кластер жёлтый ещё до того, как мы создали хоть один свой индекс.

**Почему так на одном узле.** Реплика нужна на случай потери узла, поэтому Elasticsearch никогда не кладёт её на тот же узел, где лежит primary. Второго узла нет, и реплике некуда встать. Так отвечает сам кластер (`GET _cluster/allocation/explain` для реплики `neoshop-logs`):

```text
same_shard      NO | a copy of this shard is already allocated to this node
disk_threshold  NO | the node is above the low watermark [85%] ... actual free: [4.1gb], actual used: [85.9%]
```

Второе правило — бонус этого стенда. Диск Docker в Colima заполнен на 86% (на нём лежат образы из прошлых лаб), а это выше low watermark. Даже будь у нас второй узел с таким же диском, реплику бы на него не поставили. Подробнее — в части 4, там это видно на дашборде.

**Что нужно, чтобы стал green.**
- По-честному — второй узел (лучше три): реплики встанут на соседей, и кластер переживёт потерю одного узла.
- На одном узле — убрать реплики: `number_of_replicas: 0`. Отказоустойчивости это не добавляет, просто честно говорит, что копий нет. Так сделано в шаблоне индексов части 3: индексы `neoshop-app-logs-*` зелёные.

Проверено на стенде в конце лабы, после проверки алертов (часть 4): `PUT neoshop-logs,.kibana-threat-*,.threat-intel-indicators/_settings {"index":{"number_of_replicas":0}}`.

```json
{ "status" : "green", "active_primary_shards" : 55, "active_shards" : 55, "unassigned_shards" : 0 }
```

## Часть 2. Логи, индекс, поиск

### Логи

[`scripts/gen_logs.py`](scripts/gen_logs.py) генерирует 48 записей ([`data/neoshop-logs.ndjson`](data/neoshop-logs.ndjson)). Сид фиксированный, поэтому выдача запросов ниже воспроизводится.

**Сервисы** — подсистемы NeoShop из прошлых лаб:
- `neoshop-web`, `neoshop-api`;
- `order-service`, `picker-service` (Kafka, Лаба 4);
- `catalog-service`, `postgresql` (Лаба 6);
- `redis`, `search`, `wal-g` (бэкапы, Лаба 5);
- `payment-gateway`, `notification-service`.

**Уровни:** INFO 28, WARN 11, ERROR 9.

Пять записей — это сквозные запросы покупателя: несколько сервисов с общим `trace_id`, шаги разнесены на миллисекунды. Например, оформление заказа падает так: web → api → order-service → postgresql.

### Маппинг

[`configs/elasticsearch/neoshop-logs-index.json`](configs/elasticsearch/neoshop-logs-index.json):

```json
{
  "settings": { "number_of_shards": 1, "number_of_replicas": 1 },
  "mappings": {
    "dynamic": false,
    "properties": {
      "timestamp": { "type": "date" },
      "level":     { "type": "keyword" },
      "service":   { "type": "keyword" },
      "message":   { "type": "text" },
      "trace_id":  { "type": "keyword" }
    }
  }
}
```

Почему так:
- **`keyword` для `level`, `service`, `trace_id`.** Эти значения сравниваются целиком: фильтр, агрегация, точное совпадение. Разбивать `trace_id` на слова бессмысленно.
- **`text` для `message`.** Сообщение анализатор режет на слова, по ним работает полнотекстовый поиск с ранжированием.
- **`dynamic: false`.** Если приложение добавит в лог новое поле, документ не отвергается (как было бы при `strict`) и маппинг не разрастается сам. Поле остаётся в `_source`, но не индексируется. Для логов это компромисс между «не потерять запись» и «не раздуть индекс».

### Загрузка

[`scripts/part2_load.sh`](scripts/part2_load.sh) создаёт индекс и заливает записи одним запросом `_bulk`: на каждую запись строка-действие `{"index":{}}` и строка-документ.

```text
{"acknowledged":true,"shards_acknowledged":true,"index":"neoshop-logs"}
bulk: errors = False , items = 48
{"count":48, ...}
```

### Запросы

Запуск любого из них:

```bash
curl -s localhost:9200/neoshop-logs/_search -H 'Content-Type: application/json' --data-binary @queries/<файл>
```

**1. Полнотекстовый поиск по `message`** — [`01-fulltext-message.json`](queries/01-fulltext-message.json), `match: "payment declined"`:

| score | время (UTC) | уровень | сервис | message |
| --- | --- | --- | --- | --- |
| 6.34 | 20:46:02 | WARN | payment-gateway | Payment for order 100246 declined by provider: insufficient funds |
| 2.85 | 20:46:02 | INFO | order-service | Order 100246 cancelled after payment decline, stock released |
| 2.62 | 19:55:30 | INFO | payment-gateway | Payment for order 100245 authorized, amount=7480.00 RUB, provider=sbp |

Две вещи, которые здесь видно:
- **`match` по умолчанию объединяет слова через ИЛИ.** Поэтому нашлась и успешная оплата: в ней есть слово `payment`. Выше всех та запись, где совпали оба слова. С `"operator": "and"` остаётся одна запись.
- **Стандартный анализатор не приводит слова к основе.** `decline` во второй записи не совпало с `declined` из запроса, она нашлась только по слову `payment`. Чтобы находились словоформы, к `message` подключают анализатор языка (`english` или `russian`) со стеммингом.

**2. Фильтр `level = ERROR` и временной диапазон** — [`02-errors-in-range.json`](queries/02-errors-in-range.json). `bool.filter` из `term` по `level` и `range` по `timestamp` с 19:00 до 20:00 UTC; всего ошибок 9, в диапазон попали 6:

| время (UTC) | сервис | message |
| --- | --- | --- |
| 19:06:15 | wal-g | wal-push failed for 000000010000004A0000003C: S3 PutObject AccessDenied |
| 19:17:16.017 | neoshop-api | Checkout failed: upstream order-service timeout after 5000 ms, user_id=u-33102 |
| 19:17:16.324 | order-service | Stock reservation conflict for sku=SKU-40417, requested=2, available=0 |
| 19:17:16.680 | postgresql | could not serialize access due to concurrent update on table stock_reservations |
| 19:34:31 | payment-gateway | Webhook signature verification failed for event evt_88123, request rejected |
| 19:44:20 | picker-service | Failed to commit Kafka offset for partition orders-1: rebalance in progress |

Условия стоят в `filter`, а не в `must`. Они отвечают «подходит или нет», score не считается, а результат может кэшироваться. Для фильтров по уровню и времени именно это и нужно.

**3. Поиск по `trace_id`** — [`03-by-trace-id.json`](queries/03-by-trace-id.json), `term` по `e86c68cd3e6f54d4581da689384ef90a`. Это весь путь одного упавшего оформления заказа:

| время (UTC) | уровень | сервис | message |
| --- | --- | --- | --- |
| 19:17:16.000 | INFO | neoshop-web | POST /checkout 502 in 5003 ms, cart_id=c-77391 |
| 19:17:16.017 | ERROR | neoshop-api | Checkout failed: upstream order-service timeout after 5000 ms |
| 19:17:16.324 | ERROR | order-service | Stock reservation conflict for sku=SKU-40417, requested=2, available=0 |
| 19:17:16.680 | ERROR | postgresql | could not serialize access due to concurrent update on table stock_reservations |

Ради этого `trace_id` и пишут в каждую запись. По одному сообщению «502 на checkout» причину не найти. По `trace_id` видно, что корень в конфликте резерва склада на уровне БД.

### Агрегация

[`04-agg-by-level-and-service.json`](queries/04-agg-by-level-and-service.json): `terms` по `level`, внутри — топ-3 `service`, `size: 0` (сами документы не нужны).

| level | записей | топ сервисов |
| --- | --- | --- |
| INFO | 28 | neoshop-web 7, neoshop-api 5, order-service 4 |
| WARN | 11 | neoshop-api 2, payment-gateway 2, postgresql 2 |
| ERROR | 9 | neoshop-api 3, postgresql 2, order-service 1 |

Агрегация работает по `keyword`-полям: им не нужен анализ, значения хранятся в колоночном виде (doc values). По `text`-полю `message` такая агрегация по умолчанию не построится.

### Kibana

- **Data views:** `neoshop-logs` и `neoshop-app-logs` (алиас из части 3), поле времени `timestamp`.
- **Визуализация** «NeoShop — логи по уровню (level)» в Lens: столбики по `level`, внутри разбивка по `service`.
- Чтобы увидеть данные, в Kibana нужно выставить интервал **12.12.2026 18:00–22:00 UTC** — тестовые логи лежат там, а не в «последних 15 минутах».

![Визуализация в Kibana](screenshots/kibana-lens-level.png)

## Часть 3. ILM + rollover

ILM-политика [`configs/elasticsearch/ilm-policy.json`](configs/elasticsearch/ilm-policy.json):

```json
{
  "policy": {
    "phases": {
      "hot": {
        "actions": {
          "rollover": { "max_primary_shard_size": "2mb", "max_age": "1d" }
        }
      },
      "delete": {
        "min_age": "10m",
        "actions": { "delete": {} }
      }
    }
  }
}
```

- **hot.** Новый индекс начинается, когда primary-шард текущего дорос до 2 МБ **или** индексу исполнился день. Что наступит раньше.
- **delete.** Индекс удаляется через 10 минут после rollover. `min_age` в фазах после rollover считается от момента rollover, а не от создания индекса.

**Шаблон индекса** [`configs/elasticsearch/index-template.json`](configs/elasticsearch/index-template.json). Для всех `neoshop-app-logs-*` он задаёт:
- 1 шард и 0 реплик (на одном узле реплика всё равно не встанет, а так индексы зелёные);
- политику `neoshop-app-logs-policy` и алиас для rollover `neoshop-app-logs`;
- тот же маппинг, что в части 2.

**Первый индекс** `neoshop-app-logs-000001` создаётся с алиасом `neoshop-app-logs` и `is_write_index: true` ([`bootstrap-index.json`](configs/elasticsearch/bootstrap-index.json)). Дальше приложение пишет только в алиас.

Всё это делает [`scripts/part3_ilm.sh`](scripts/part3_ilm.sh). Для демо он ещё ускоряет проверку условий ILM: `indices.lifecycle.poll_interval` с 10 минут до 10 секунд. В проде этого не делают.

**Зачем алиас.** При rollover имя индекса меняется (`-000001` → `-000002`), а имя алиаса — нет. Elasticsearch сам переключает на новый индекс флаг записи, и приложение ничего не перенастраивает. Читать через алиас можно все индексы сразу.

### Демонстрация

```bash
python3 scripts/feed_logs.py --docs 30000   # 30 000 записей пачками по 2000 через _bulk в алиас
```

`GET _cat/indices/neoshop-app-logs-*?v` через 20 секунд:

```text
index                   health pri rep docs.count pri.store.size creation.date.string
neoshop-app-logs-000001 green    1   0      30000          4.5mb 2026-12-12T22:47:47.557Z
neoshop-app-logs-000002 green    1   0          0           227b 2026-12-12T22:48:07.530Z
```

`GET _cat/aliases/neoshop-app-logs?v` — флаг записи переехал на новый индекс:

```text
alias            index                   is_write_index
neoshop-app-logs neoshop-app-logs-000002 true
neoshop-app-logs neoshop-app-logs-000001 false
```

История ILM (индекс `.ds-ilm-history-*`) для `-000001`:

| время (UTC) | фаза | действие / шаг |
| --- | --- | --- |
| 22:47:47 | hot | индекс создан |
| 22:47:57 | hot | rollover / check-rollover-ready — условие проверяется |
| 22:48:07 | hot | rollover / attempt-rollover — создан `-000002` |
| 22:58:17 | delete | шаги фазы delete начались |
| 22:58:37 | delete | delete / complete — индекс удалён |

Rollover случился через 20 секунд после налива: 4.5 МБ > 2 МБ, плюс до 10 секунд на очередную проверку. Удаление — через 10 минут 30 секунд после rollover: 10 минут `min_age` плюс несколько проверок по 10 секунд на шаги фазы.

![Индексы после rollover](screenshots/indices-after-rollover.png)

## Часть 4. Мониторинг

**Схема:** Elasticsearch не отдаёт метрики в формате Prometheus, поэтому рядом стоит `elasticsearch_exporter`. Он ходит в REST API кластера (`_cluster/health`, `_nodes/stats`, `_cluster/settings`, `_stats`) и отдаёт метрики на `:9114/metrics`. Prometheus опрашивает экспортер раз в 15 секунд и считает алерты, Grafana рисует дашборд.

Флаги экспортера:
- `--collector.clustersettings` — чтобы получить пороги watermark;
- `--es.indices` — размеры индексов.

### Дашборд

«NeoShop — Elasticsearch» ([`configs/grafana/dashboards/elasticsearch.json`](configs/grafana/dashboards/elasticsearch.json), генерируется [`scripts/gen_dashboard.py`](scripts/gen_dashboard.py)). Три группы метрик — то, что выбрано для дашборда:

| Группа | Панели | Зачем |
| --- | --- | --- |
| Статус кластера и шарды | статус (GREEN / YELLOW / RED), число узлов, unassigned shards, активные шарды primary / всего, initializing / relocating; история шардов по состояниям; статус во времени | Главный вопрос «целы ли данные». Unassigned и relocating объясняют, почему статус не green |
| JVM heap и GC | heap в % от max с порогами 75 / 85%; used / committed / max; сборок GC в секунду; доля времени в паузах GC | Elasticsearch живёт в JVM: тяжёлые агрегации съедают heap, а узел, который всё время собирает мусор, не отвечает на запросы |
| Диск и watermark | заполнение диска с пунктирными линиями low / high / flood-stage из настроек кластера; свободно; занято %; размер индексов логов | При flood-stage индексы становятся read-only, и запись логов встаёт. Для логов это самый частый сценарий аварии |

Все 18 запросов дашборда проверены через API Prometheus: каждый возвращает данные.

### Три метрики под алерты

Правила — в [`configs/prometheus/alerts.yml`](configs/prometheus/alerts.yml).

| Алерт | Условие | Severity | Что ловит и чем грозит |
| --- | --- | --- | --- |
| `ElasticsearchClusterRed` | статус red 1 минуту | critical | Не размещена часть **primary**-шардов. Логи этих шардов не ищутся, запись в них падает — мы слепнем на часть системы именно тогда, когда что-то сломалось. Ждать нечего, поэтому 1 минута |
| `ElasticsearchClusterYellow` | статус yellow 10 минут | warning | Данные доступны, но без реплик: следующий отказ узла может стоить данных. Короткий yellow при рестарте узла или создании индекса — норма, поэтому 10 минут |
| `ElasticsearchUnassignedShards` | неразмещённых шардов > 0 в течение 15 минут | warning | Сколько шардов кластер не смог разместить сам. Статус отвечает «насколько плохо», а это число — «сколько и растёт ли». Частые причины: диск выше watermark, нет подходящего узла, правила размещения. Первое действие — `GET _cluster/allocation/explain`. 15 минут — чтобы не сработать на обычное восстановление после рестарта |
| `ElasticsearchHeapHigh` | **минимум** заполнения heap за 5 минут > 85%, держится 5 минут | critical | Heap в норме — пила: наполняется и очищается сборщиком. Поэтому смотрим не текущее значение, а «дно пилы». Если даже после сборок heap занят больше чем на 85%, сборщик не справляется: дальше долгие паузы, отказы запросов (circuit breaker) и OutOfMemory. Мгновенный пик до 90% — не повод будить человека |

Статус кластера разбит на два правила с разной важностью: red и yellow требуют разной реакции.

Статус и unassigned shards связаны: unassigned реплики и дают yellow. Но unassigned ещё показывает масштаб и динамику, и с него начинается разбор причины.

**Проверка.**
- `promtool check rules` → `SUCCESS: 4 rules found`.
- На стенде yellow и unassigned настоящие (реплики на одном узле), алерты прошли путь inactive → pending → firing:

  | Время (UTC) | Событие |
  | --- | --- |
  | 22:58:47 | правила загружены, `ElasticsearchClusterYellow` и `ElasticsearchUnassignedShards` в pending |
  | 23:08:55 | `ElasticsearchClusterYellow` → firing: «Кластер neoshop-logs в статусе YELLOW дольше 10 минут» |
  | 23:13:55 | `ElasticsearchUnassignedShards` → firing: «4 неразмещённых шардов в neoshop-logs дольше 15 минут» |
  | 23:14:10 | реплики убраны (`number_of_replicas: 0` на `neoshop-logs` и трёх индексах Kibana) → кластер green, 0 unassigned |
  | 23:14:33 | оба алерта погасли, все четыре правила inactive |

- `ElasticsearchHeapHigh` не срабатывал: дно пилы на стенде около 12% heap, при текущих 54%. Правило вычисляется без ошибок (`health: ok`).

**Диск.** Под алерт он выбран не был, но на этом стенде показал себя сам. Диск Docker в Colima заполнен на 86%, это выше low watermark 85%. Реплики не размещаются в том числе поэтому (часть 1), а на панели «Заполнение диска» линия заполнения идёт над пунктиром low watermark. До flood-stage 95% остаётся около 2.7 ГБ, дальше индексы стали бы read-only.

![Мониторинг: статус и шарды](screenshots/grafana-status-shards.png)
![Мониторинг: JVM heap и GC](screenshots/grafana-jvm-heap.png)
![Мониторинг: диск и watermark](screenshots/grafana-disk.png)

---

## Скриншоты

| Файл | Что на нём |
| --- | --- |
| [`cluster-health.png`](screenshots/cluster-health.png) | `GET _cluster/health` в Dev Tools Kibana, снят в конце лабы, когда реплики уже убраны: green, 55 из 55 шардов. Вывод со статусом yellow приведён текстом в части 1 |
| [`search-trace.png`](screenshots/search-trace.png) | поиск по `trace_id` в Dev Tools |
| [`kibana-lens-level.png`](screenshots/kibana-lens-level.png) | визуализация в Kibana: логи по `level` и `service` |
| [`indices-after-rollover.png`](screenshots/indices-after-rollover.png) | `GET _cat/indices/neoshop-app-logs-*?v` после rollover |
| [`grafana-status-shards.png`](screenshots/grafana-status-shards.png), [`grafana-jvm-heap.png`](screenshots/grafana-jvm-heap.png), [`grafana-disk.png`](screenshots/grafana-disk.png) | три графика мониторинга |

## Грабли

- **Colima не пробросила порты.** Контейнеры слушали `127.0.0.1:9200` внутри VM, а с Mac — `Connection refused`. В логе Colima (`~/.colima/_lima/colima/ha.stderr.log`) — `ssh ... -O forward ... exit status 255`. Повторная команда через тот же SSH-мастер прошла:

  ```bash
  ssh -F /dev/null -o ControlPath="$HOME/.colima/_lima/colima/ssh.sock" -O forward -L 127.0.0.1:9200:127.0.0.1:9200 -p <порт из ~/.colima/ssh_config> 127.0.0.1
  ```

  После пересоздания контейнера проброс нужно добавлять снова. Радикальный вариант — `colima restart`, но он перезапускает все контейнеры в VM.
- **Заглушка дашборда заняла ID.** При первом старте в папке дашбордов лежал пустой JSON без `uid`. Grafana его импортировала, а настоящий дашборд с тем же файлом и новым `uid` отвергла: `deprecatedInternalID ... is already in use`. Лечится удалением volume с состоянием Grafana. Вывод: не класть заглушки в provisioning.
- **Переменные окружения Kibana 9.6 не применились.** `TELEMETRY_OPTIN=false` в `environment` контейнер получил, но Kibana продолжала собирать статистику использования. Сработал только свой `kibana.yml` с `telemetry.optIn: false` и `telemetry.allowChangingOptInStatus: false`. Проверка: `GET /api/telemetry/v2/config` → `"optIn": false`.
- **Тестовые логи не в «последних 15 минутах».** В Kibana нужно выставить интервал 12.12.2026 18:00–22:00 UTC, иначе пусто. Логи, налитые `feed_logs.py`, наоборот, с текущим временем.
