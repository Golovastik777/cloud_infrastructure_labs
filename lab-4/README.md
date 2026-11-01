# Лаба 4 — Kafka между оформлением заказа и складом NeoShop

Между двумя сервисами NeoShop стоит **Kafka**: `order-service` публикует событие «заказ оформлен», `picker-service` (склад) собирает заказы. Kafka поднята **на Kubernetes через Helm и оператор Strimzi** (режим KRaft, без ZooKeeper). Всё, включая топик, его партиции и retention, задано **в конфигурации**: любое изменение — правка [`charts/neoshop/values.yaml`](charts/neoshop/values.yaml) и `helm upgrade`. Единственное исключение — сброс offset (ситуация 5), он сделан в Kafka UI.

Решения с обоснованиями — в разделе «Лабораторная работа 4» отчёта [`../lab1/report.md`](../lab1/report.md).

## Запуск с нуля

Нужны Colima (Docker + k3s), `kubectl` и `helm`. Стенд локальный, платных облачных ресурсов нет.

```bash
colima start --kubernetes --cpu 4 --memory 8
```

```bash
cd lab-4
docker build -t neoshop/order-service:0.1.0 order-service/
docker build -t neoshop/picker-service:0.1.0 picker-service/
```

k3s в Colima использует тот же Docker, поэтому собранные образы видны кластеру без реестра (`imagePullPolicy: Never`).

```bash
kubectl apply -f k8s/namespace.yaml
helm upgrade --install strimzi oci://quay.io/strimzi-helm/strimzi-kafka-operator \
  --version 1.3.0 -n strimzi --create-namespace -f k8s/strimzi-values.yaml
```

Мониторинг ставится до чарта магазина: в чарте лежат `PodMonitor` и `PrometheusRule`, их типы приносит `kube-prometheus-stack`.

```bash
cp .env.example .env          # задать свой GRAFANA_ADMIN_PASSWORD
source .env
kubectl create namespace monitoring
kubectl -n monitoring create secret generic grafana-admin \
  --from-literal=admin-user=admin --from-literal=admin-password="$GRAFANA_ADMIN_PASSWORD"
helm upgrade --install monitoring oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack \
  --version 92.10.1 -n monitoring -f k8s/monitoring-values.yaml
```

```bash
helm upgrade --install neoshop charts/neoshop -n neoshop
kubectl -n neoshop wait kafka/neoshop --for=condition=Ready --timeout=5m
```

| Что | Адрес |
| --- | --- |
| order-service — кнопки «Оформить заказ», «Оформить 10 заказов» | http://localhost:8001 |
| picker-0, picker-1, … — страница каждого сборщика | http://localhost:8002, :8003, … |
| Kafka UI | http://localhost:8080 |
| Grafana (логин `admin`, пароль из `.env`) → дашборд **NeoShop · Kafka заказов** | http://localhost:3000/d/neoshop-kafka |
| Prometheus (targets, alerts) | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |

Порты открываются через `Service type: LoadBalancer`: ServiceLB в k3s публикует порт на узле, Colima пробрасывает его на localhost.

Удалить стенд:

```bash
helm uninstall neoshop -n neoshop
helm uninstall monitoring -n monitoring
helm uninstall strimzi -n strimzi
colima stop
```

## Состав

| Компонент | Версия | Чем задан |
| --- | --- | --- |
| Kubernetes | k3s v1.35.0 (Colima 0.10.3, 4 CPU / 8 ГБ) | `colima start --kubernetes` |
| Оператор Strimzi | 1.3.0 | Helm-чарт + [`k8s/strimzi-values.yaml`](k8s/strimzi-values.yaml) — следит только за неймспейсом `neoshop` |
| Kafka (KRaft) | 4.3.1, один узел `controller` + `broker` | `Kafka` + `KafkaNodePool` в [`templates/kafka.yaml`](charts/neoshop/templates/kafka.yaml) |
| Топик `orders` | 6 партиций, RF 1, retention 7 дней | `KafkaTopic` в [`templates/topic.yaml`](charts/neoshop/templates/topic.yaml) |
| order-service | `neoshop/order-service:0.1.0` (Python 3.12, FastAPI, confluent-kafka) | Deployment в [`templates/order-service.yaml`](charts/neoshop/templates/order-service.yaml) |
| picker-service | `neoshop/picker-service:0.1.0` | StatefulSet + Service на каждый под в [`templates/picker.yaml`](charts/neoshop/templates/picker.yaml) |
| Kafka UI | `provectuslabs/kafka-ui:v0.7.2` | [`templates/kafka-ui.yaml`](charts/neoshop/templates/kafka-ui.yaml) |
| Метрики Kafka | Strimzi Metrics Reporter (брокер), Kafka Exporter (lag) | `metricsConfig`, `kafkaExporter` в `Kafka` |
| Prometheus, Alertmanager, Grafana, kube-state-metrics | Prometheus v3.15.0, Alertmanager v0.34.1, Grafana 13.2.4, KSM v2.20.0 | `kube-prometheus-stack` 92.10.1 + [`k8s/monitoring-values.yaml`](k8s/monitoring-values.yaml) |
| Алерты и дашборд | — | [`templates/monitoring.yaml`](charts/neoshop/templates/monitoring.yaml), [`dashboards/neoshop-kafka.json`](charts/neoshop/dashboards/neoshop-kafka.json) |

```mermaid
flowchart LR
  user([Покупатель]) --> os["order-service<br/>:8001"]
  os -- "OrderCreated<br/>key = order_id" --> kafka[("Kafka · топик orders<br/>6 партиций")]
  kafka -- "группа picker-service" --> p0["picker-0 :8002"]
  kafka --> p1["picker-1 :8003"]
  ui["Kafka UI :8080"] --> kafka
  strimzi["Оператор Strimzi"] -. "Kafka, KafkaNodePool,<br/>KafkaTopic → кластер" .-> kafka
  prom[Prometheus] -- "scrape :9404" --> kafka
  prom -- "статус KafkaTopic" --> ksm[kube-state-metrics]
  prom --> am["Alertmanager :9093"]
  graf["Grafana :3000"] --> prom
```

## Всё через конфигурацию

Два слоя:

- [`k8s/`](k8s/) — платформа, ставится на кластер один раз: неймспейс, оператор Strimzi, стек мониторинга.
- [`charts/neoshop/`](charts/neoshop/) — чарт магазина: Kafka, топик, оба сервиса, Kafka UI, алерты и дашборд. Все параметры — в одном [`values.yaml`](charts/neoshop/values.yaml).

| Что меняем | Параметр `values.yaml` | Кто применяет |
| --- | --- | --- |
| Число партиций, retention | `topic.partitions`, `topic.retentionMs` | Топик-оператор Strimzi по `KafkaTopic` |
| Узлы, версия, настройки брокера | `kafka.*` | Кластерный оператор Strimzi по `Kafka` / `KafkaNodePool` |
| Число сборщиков, время сборки, группа | `picker.replicas`, `picker.processingMs`, `picker.groupId` | Kubernetes (StatefulSet) |
| Пороги алертов | `alerts.*` | Prometheus Operator по `PrometheusRule` |

`kafka-topics.sh` и `kafka-consumer-groups.sh` запускались только **на чтение** — сверить, что Kafka совпадает с описанием. Ни один топик и ни одна настройка ими не менялись.

## Часть 1 — два сервиса

**order-service** ([`main.py`](order-service/main.py)) по кнопке создаёт заказ (`order_id`, `user_id`, товары) и публикует `OrderCreated` в топик `orders`. Ключ сообщения — `order_id`: от ключа зависит партиция, и события одного заказа всегда попадают в одну партицию по порядку. Продюсер — с `acks=all` и идемпотентностью. После отправки страница показывает партицию и offset, которые вернула Kafka.

**picker-service** ([`main.py`](picker-service/main.py)) читает топик группой `picker-service`. На каждый заказ «собирает» его (пауза `PROCESSING_MS`) и **только после этого коммитит offset** (`enable.auto.commit: false`). Страница показывает имя экземпляра, назначенные ему партиции, события ребаланса и собранные заказы с партицией и offset.

Настройки — переменные окружения: `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC`, `KAFKA_GROUP_ID`, `INSTANCE_NAME`, `AUTO_OFFSET_RESET`, `PROCESSING_MS`. В Kubernetes их выставляет чарт, а `INSTANCE_NAME` — имя пода через downward API.

| order-service | picker-0 |
| --- | --- |
| ![order-service](screenshots/order-service.png) | ![picker-service](screenshots/picker-service.png) |

## Часть 2 — Kafka в KRaft и топик из конфигурации

- **Оператор, а не контейнер Kafka вручную.** В `Kafka` и `KafkaNodePool` описано желаемое состояние (~20 строк), оператор сгенерировал из него конфиг брокера (84 строки): `process.roles=broker,controller`, `controller.quorum.voters`, listeners и `advertised.listeners` с DNS-именем пода.
- **Один узел с обеими ролями** — только для стенда. `replicationFactor: 1`, `min.insync.replicas: 1`: `acks=all` ждёт одну копию; данные на PVC переживают перезапуск пода, но не потерю диска. В проде — отдельные пулы, 3 контроллера и 3+ брокера по зонам a/b/c, RF 3, `min.insync.replicas: 2`.
- **`auto.create.topics.enable: false`.** Без этого топик создал бы первый продюсер с одной партицией. Теперь топик появляется только из `KafkaTopic`.
- **Топик `orders` начинал с 3 партиций** — до трёх сборщиков одновременно: партиция — единица параллелизма группы.
- **Клиенты подключаются к `neoshop-kafka-bootstrap:9092`** — Service только для первого подключения; дальше клиент из метаданных узнаёт адрес лидера своей партиции.

Проверка: 6 заказов разошлись по ключу по всем трём партициям (по два в каждой). Сборщика тогда ещё не было — заказы ждали в топике, и появившийся `picker-0` собрал их с offset 0 (`auto.offset.reset=earliest`).

## Часть 3 — ситуации через конфигурацию

### Ситуация 1. Распродажа: увеличить партиции, потом вернуть

**Проблема.** С тремя партициями параллельно работают максимум три сборщика — около 120 заказов в минуту. К распродаже нужно больше.

**Правка.** `topic.partitions: 3 → 6`, `helm upgrade`.

**Наблюдения.**

| Время | Что произошло |
| --- | --- |
| 00:06:15 | `helm upgrade`; через секунды в Kafka 6 партиций |
| 00:06–00:08 | order-service пишет только в 0–2, сборщик читает 0–2 |
| 00:08:48 | order-service начал писать в 3, 4, 5 |
| 00:09:57 | ребаланс группы: у picker-0 отозваны `[0, 1, 2]`, назначены `[0 … 5]` |

- Клиенты узнают о новых партициях не сразу, а при плановом обновлении метаданных (`topic.metadata.refresh.interval.ms`, в librdkafka — 5 минут).
- Около минуты заказы в партициях 3–5 никто не читал. После ребаланса сборщик прочитал их **с offset 0** — у новой партиции нет закоммиченного offset, и сработал `auto.offset.reset=earliest`. С `latest` эти заказы были бы пропущены навсегда. В конце lag по всем шести партициям — 0.
- Старые заказы остались в партициях 0–2: Kafka не переносит сообщения. Для новых меняется правило `hash(key) % N`, поэтому тот же ключ после увеличения может попасть в другую партицию, и порядок событий одного заказа на границе не гарантирован.

**Возврат к 3 партициям.** `topic.partitions: 6 → 3`, `helm upgrade`: Helm ответил `STATUS: deployed`, но `KafkaTopic orders` перешёл в `Ready=False`, `reason=NotSupported`, `Decreasing partitions not supported`, в Kafka по-прежнему 6 партиций. Конфиг вернули к 6, иначе он расходится с реальностью.

**Почему нельзя уменьшить.** Сообщения из удаляемых партиций пришлось бы перенести в оставшиеся — только в конец лога, с новыми offset. Закоммиченные offset группы для удалённых партиций потеряли бы смысл (дубли или пропуски), старые заказы оказались бы после новых, а ключи снова перераспределились бы по `hash % 3`. Механизма слияния логов в Kafka нет; уменьшить можно только через новый топик и переезд на него. Поэтому партиции закладывают с запасом заранее.

### Ситуация 2. Второй сборщик и сборщиков больше, чем партиций

**Правка.** `picker.replicas: 1 → 2`, затем `→ 7`. Сборщики — StatefulSet: стабильные имена `picker-0`, `picker-1`, …, и чарт создаёт по Service на каждый под (`picker-N` → порт `8002 + N`). С одним Service на всех страница «скакала» бы между подами.

**Два сборщика.** В 21:13:22 (UTC) ребаланс: picker-0 отдал **все шесть** партиций и получил обратно `[0, 1, 2]`, picker-1 получил `[3, 4, 5]`. Стратегия по умолчанию — eager: на время ребаланса не работает вся группа (с `cooperative-sticky` переехали бы только 3–5). Из 12 заказов шесть по хешу ключа попали в партицию 3, и picker-1 собрал 8 против 4: нагрузка делится по партициям, а не поровну между сборщиками.

**Семь сборщиков на 6 партиций.** picker-0…picker-5 получили по одной партиции, **picker-6 — ни одной**: состоит в группе, но после 20 новых заказов собрал 0. Внутри группы партицию читает не больше одного потребителя, поэтому сборщики сверх числа партиций не ускоряют работу — это горячий резерв на случай падения соседа.

![picker-6 без партиций](screenshots/picker-idle.png)

### Ситуация 3. Сборщик упал: заказы не теряются

Проверено тремя способами.

**Деплой во время работы.** Отправлено 60 заказов, через 8 с — `picker.processingMs: 1500 → 1000` и `helm upgrade`: StatefulSet перезапустил оба пода посреди сборки. По логам всех четырёх экземпляров (старых и новых): **отправлено 60, собрано 60, потеряно 0, дублей 0**. Каждая партиция продолжилась ровно со следующего offset после последнего закоммиченного (например, партиция 0: 26 → 27, партиция 3: 18 → 19). Старый picker-1 закоммитил последний раз за 2 с до остановки при непустой очереди — он собирал следующий заказ, не успел закоммитить, и этот заказ собрал новый picker-1.

Почему так: Kafka знает только закоммиченный offset группы. Пока заказ не закоммичен, offset указывает на него, и новый владелец партиции получит его снова — гарантия **at-least-once**. Риск обратный потере — дубль (если под убит между концом сборки и коммитом), поэтому сборку делают идемпотентной по `order_id`. Коммит до обработки (или `enable.auto.commit=true`) дал бы at-most-once и потерю заказов.

**Находка — склад стоял 45 секунд.** Lag 48 держался с 00:18:53 до 00:19:39, хотя новые поды поднялись за пару секунд. Сборщик по SIGTERM завершается без `consumer.close()`, Kafka не получает LeaveGroup и ждёт мёртвых участников `session.timeout.ms` (45 с), прежде чем закончить ребаланс. То же видно при уменьшении сборщиков с 7 до 2: удалённые поды ~45 с числились в группе. Заказы не теряются, но время простоя при деплое зависит от того, как корректно потребитель выходит из группы (лечится закрытием consumer по SIGTERM или статическим членством `group.instance.id`; в сервис не добавлялось).

**Склад выключен.** `picker.replicas: 0` (через 45 с группа `EMPTY`), созданы заказы ORD-603480 и ORD-170104 — в Kafka UI у их партиций `Current Offset` = offset заказа, lag 2 (ситуация 4). После `replicas: 2` оба собраны. При проверке алертов то же на 320 заказах: после возврата сборщиков lag упал до 0 за 3 минуты.

## Часть 4 — Kafka UI

`provectuslabs/kafka-ui:v0.7.2`, `KAFKA_CLUSTERS_0_NAME=neoshop`, `KAFKA_CLUSTERS_0_BOOTSTRAPSERVERS=neoshop-kafka-bootstrap:9092`, http://localhost:8080. С Kafka 4.3 работает: топик, партиции, сообщения с ключом и заголовками, группа и lag. Последний релиз образа — апрель 2024; поддерживаемый форк — `kafbat/kafka-ui`.

![Топик orders: 6 партиций, offset](screenshots/kafka-ui-topic.png)

## Часть 5 — ситуации через Kafka UI

### Ситуация 4. Жалоба на заказ ORD-170104

**Topics → orders → Messages**, номер заказа в **Search**, **Submit**: партиция **2**, offset **37**.

![Сообщение ORD-170104](screenshots/kafka-ui-message.png)

**Consumers → picker-service**, раскрыть `orders`: у партиции 2 `Current Offset 37`, `End offset 38`, lag 1. `Current Offset` — номер **следующего** сообщения, которое прочитает группа: заказ собран, если его offset меньше `Current Offset`; равен — следующий в очереди и не собран. Сборщики в тот момент были выключены (`EMPTY`, members 0), total lag 2.

![Lag группы](screenshots/kafka-ui-consumer-lag.png)

### Ситуация 5. Пересчёт истории: offset в начало

Сброс возможен только у группы **без активных участников** — сборщики были выключены через `picker.replicas: 0`. **Consumers → picker-service → ⋮ → Reset offset**: топик `orders`, `EARLIEST`, все партиции.

| Перед сбросом | После: Current Offset 0, total lag 178 |
| --- | --- |
| ![Форма сброса](screenshots/kafka-ui-reset-offsets.png) | ![После сброса](screenshots/kafka-ui-after-reset.png) |

После `picker.replicas: 2` сборщики прошли топик с начала: picker-0 собрал 114 заказов (партиции 0–2), picker-1 — 64 (3–5), всего 178 — ровно столько, сколько в топике. Первыми собраны заказы с offset 0, включая самый первый заказ вечера. Lag падал на ~2 заказа в секунду, пока работали оба; после 00:40:06 picker-1 закончил свои партиции, и picker-0 добирал один — вдвое медленнее.

**Почему в Kafka так можно, а в очереди — нет.** Kafka — лог: чтение его не меняет, сообщения удаляются только по retention. Позиция группы — одно число на партицию (закоммиченный offset в `__consumer_offsets`), и сброс меняет только его. Поэтому разные группы (склад, аналитика, уведомления) читают один топик независимо, а историю можно перечитать. В классической очереди (RabbitMQ) брокер удаляет сообщение после подтверждения (ack) — перечитывать нечего.

### Ситуация 6. Retention: прочитанные заказы удаляются

**Правка.** `topic.retentionMs: 604800000 → 60000` (1 минута), `helm upgrade` в 00:43:22. Все 178 заказов к этому моменту прочитаны (lag 0), последний записан в 00:30.

| Время | Сообщений | First / Next offset, партиции 0…5 |
| --- | --- | --- |
| 00:43:36 … 00:45:06 | 178 | 0/36 · 0/40 · 0/38 · 0/29 · 0/20 · 0/15 |
| 00:45:21 | 0 | 36/36 · 40/40 · 38/38 · 29/29 · 20/20 · 15/15 |

В логе брокера в 00:45:12: `Deleting segment … Incremented log start offset to 36 due to segment deletion`. После эксперимента retention возвращён на 7 дней; `First Offset` на вкладке Overview с тех пор не 0 — это и есть след удаления.

- **Удаление не зависит от чтения** — только от возраста.
- **Не через минуту, а через ~2:** брокер проверяет retention раз в `log.retention.check.interval.ms` (5 минут).
- **Удаляется сегмент целиком**, и решение принимается по **самому свежему** сообщению в нём. Сегмент закрывается при 1 ГиБ или через 7 дней, поэтому в каждой партиции был один сегмент, и он ушёл целиком. При непрерывном потоке заказов сегмент оставался бы «свежим» — для таких экспериментов вместе с retention уменьшают `segment.ms`.
- **Offset не начинаются заново:** новый файл лога — `00000000000000000036.log`.
- Вывод для прода: retention должен быть заметно больше самого долгого простоя сборщиков, иначе несобранные заказы удалятся.

## Часть 6 — мониторинг

**Откуда метрики.**

- Брокер — `metricsConfig: strimziMetricsReporter`: метрики сразу в формате Prometheus на порту 9404, без JMX-экспортера и его правил.
- **Kafka Exporter** (`kafkaExporter` в `Kafka`) — offset топика и **lag группы**: сама Kafka lag не считает. Фильтр `topicRegex: orders`, `groupRegex: picker-service`.
- **kube-state-metrics** с `customResourceState` (по примеру Strimzi) — статус `KafkaTopic` как метрика `strimzi_kafka_topic_resource_info{ready="True|False"}`.
- Сбор — `PodMonitor` в чарте магазина; Prometheus Operator находит его сам.

### Дашборд «NeoShop · Kafka заказов»

| Панель | Запрос | Зачем |
| --- | --- | --- |
| В очереди | `sum(kafka_consumergroup_lag_sum{consumergroup="picker-service"})` | Сколько заказов ждут сборки; красный от 300 — порог алерта |
| Сборщиков | `kafka_consumergroup_members` | Участники группы; 0 — склад не работает |
| Партиций | `count(kafka_topic_partition_current_offset{topic="orders"})` | Потолок параллелизма |
| Топик orders | `strimzi_kafka_topic_resource_info{ready="True"}` | NOT READY — оператор отверг изменение конфига |
| Брокеров / Offline-партиций | `kafka_brokers`, `kafka_controller_kafkacontroller_offlinepartitionscount` | Можно ли вообще писать заказы; с RF 1 падение брокера — все партиции offline |
| Заказы в очереди по партициям | `sum by (partition) (kafka_consumergroup_lag)` | Горячая партиция отстаёт сильнее остальных |
| Поток заказов, в минуту | `rate()` конца лога против `rate()` offset группы | «Собрано» ниже «оформлено» — очередь растёт |
| Алерты сейчас | `ALERTS{…}` | Три алерта лабы в состоянии pending / firing |

![Дашборд во время проверки алертов](screenshots/grafana-dashboard.png)

### Три алерта

Правила — [`templates/monitoring.yaml`](charts/neoshop/templates/monitoring.yaml), пороги — `alerts` в `values.yaml`. Пороги — от пропускной способности склада: два сборщика при сборке 1 с разбирают ~120 заказов в минуту.

| Алерт | Условие | Severity | Что ловит и чем грозит |
| --- | --- | --- | --- |
| `OrdersBacklogHigh` | lag > 300 дольше 3 мин | warning | Склад не успевает за потоком: 300 заказов ≈ 2,5 минуты работы, держится 3 минуты — это не всплеск. Растёт время до отгрузки, а при долгом отставании заказы рискуют не дождаться сборки до retention. Решение — больше сборщиков (не больше числа партиций) или партиций |
| `PickersStalled` | lag > 0 **всё** окно 2 мин и offset группы за это время не сдвинулись | critical | Склад стоит: сборщики упали, их нет или группа застряла в ребалансе. Число участников группы для этого не годится — упавшие сборщики ещё 45 с числятся в группе. 2 минуты — дольше паузы деплоя (45 с), поэтому выкатка не будит дежурного |
| `KafkaTopicNotReady` | `strimzi_kafka_topic_resource_info{ready!="True"}` дольше 5 мин | warning | Конфиг не применился: оператор отверг изменение, а Helm ответил «deployed» (как при попытке уменьшить партиции). Kafka работает, но описание в git врёт — следующее решение примут по неверным данным. 5 минут отсекают переходные состояния во время применения |

Всем трём правилам задана метка `namespace: neoshop`: Alertmanager группирует по ней, и алерты приходят одной группой. Получатель уведомлений не настраивался (receiver `null`) — алерты видны в Prometheus, Alertmanager и на дашборде.

**Проверка «инцидентом».** Через `values.yaml`: `picker.replicas: 0`, `topic.partitions: 3`, плюс 320 заказов в 01:01:52.

| Время | Событие |
| --- | --- |
| 01:04:04 | `PickersStalled` firing — «Сборка стоит: 320 заказов ждут» |
| 01:05:04 | `OrdersBacklogHigh` firing — 3 минуты выше 300 |
| 01:07:01 | `KafkaTopicNotReady` firing — «KafkaTopic orders не Ready: NotSupported» |
| 01:28:24 | конфиг возвращён (`replicas: 2`, `partitions: 6`) |
| 01:28:35 … 01:29:01 | все три алерта погасли |
| 01:31:34 | lag 0 |

| Alertmanager: одна группа `namespace="neoshop"` | Prometheus: три правила FIRING |
| --- | --- |
| ![Alertmanager](screenshots/alertmanager-alerts.png) | ![Prometheus](screenshots/prometheus-alerts.png) |

**Ошибка в первой версии `PickersStalled`, пойманная на деле.** Сначала условие было «lag > 0 и offset не менялись 2 минуты». После тихого периода, когда сборщики просто простаивают, оно истинно уже на первом заказе. Так и вышло: исправленное правило и инцидент ушли одним `helm upgrade`, Prometheus перечитал правила только в 01:02:10, и старое правило сработало в 01:02:02 — **через 10 секунд после заказов**, ложная тревога. Исправленное условие требует, чтобы lag был больше нуля **всё** окно (`min_over_time(...[2m:30s]) > 0`), и сработало в 01:04:04, как задумано.

## Грабли

- **`provectuslabs/kafka-ui` не обновляется с 2024 года**, но с Kafka 4.3 работает. Поддерживаемый форк — `kafbat/kafka-ui`.
- **Helm «deployed» ≠ изменение применилось.** Оператор может отвергнуть ресурс; смотреть нужно на его статус (`kubectl get kafkatopic`), отсюда третий алерт.
- **Сервис Alertmanager в `kube-prometheus-stack` всегда публикует служебный порт 8080** (config-reloader), а на узле он занят Kafka UI — LoadBalancer висел в `<pending>`. Решение: штатный сервис внутренний, для `localhost:9093` — отдельный Service в `extraManifests`; у Prometheus порт убран через `reloaderWebPort: 0`.
- **Helm выводит большие числа в экспоненте** (`6.048e+08`) — в шаблоне `retention.ms` обёрнут в `int64`.
- **Удаление пода StatefulSet не снимает его с группы мгновенно** — 45 с `session.timeout.ms` (ситуация 3).
- **Prometheus перечитывает изменённые правила с задержкой** (config-reloader) — после `helm upgrade` первые секунды действует старая версия.

## Структура

```
lab-4/
├── README.md
├── .env.example                  # GRAFANA_ADMIN_PASSWORD (сам .env не коммитится)
├── order-service/                # издатель OrderCreated: main.py, requirements.txt, Dockerfile
├── picker-service/               # сборщик, группа picker-service: main.py, requirements.txt, Dockerfile
├── k8s/                          # платформа, ставится один раз
│   ├── namespace.yaml
│   ├── strimzi-values.yaml       # оператор Strimzi 1.3.0
│   └── monitoring-values.yaml    # kube-prometheus-stack 92.10.1 + kube-state-metrics для KafkaTopic
├── charts/neoshop/               # чарт магазина — всё меняется через values.yaml
│   ├── Chart.yaml
│   ├── values.yaml
│   ├── dashboards/neoshop-kafka.json
│   └── templates/
│       ├── kafka.yaml            # KafkaNodePool + Kafka (KRaft, метрики, Kafka Exporter)
│       ├── topic.yaml            # KafkaTopic orders
│       ├── order-service.yaml
│       ├── picker.yaml           # StatefulSet + Service на каждый под
│       ├── kafka-ui.yaml
│       ├── monitoring.yaml       # PodMonitor + PrometheusRule (3 алерта)
│       └── dashboard.yaml        # ConfigMap с дашбордом для Grafana
└── screenshots/
```
