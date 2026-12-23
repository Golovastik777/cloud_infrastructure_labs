# NeoShop — облачная инфраструктура (курс по облачным сетям)

Учебный проект: проектирование облачной инфраструктуры для интернет-магазина «NeoShop» — витрина, REST API, поиск, PostgreSQL и Redis, развёрнутые в VPC `10.20.0.0/16` на три зоны доступности с балансировкой через ALB, зональными NAT Gateway и гибридной связностью с on-premise ДЦ (Direct Connect + Site-to-Site VPN).


## Автор

- Яковлев Игорь — GitHub `@rafstonovich`


## Лабораторные работы

| № | Тема | Материалы |
| --- | --- | --- |
| 1 | Сетевая архитектура облака: VPC, балансировщики, связность | [`lab1/report.md`](lab1/report.md), [`lab1/scheme/vpc.png`](lab1/scheme/vpc.png) |
| 2 | Полный мониторинг API-бэкенда: метрики, логи, трейсы, алерты | [`lab-2/README.md`](lab-2/README.md), раздел «Лабораторная работа 2» в [`lab1/report.md`](lab1/report.md) |
| 3 | Сетевая архитектура: развитие сети — телеметрия в VPC, `alb-mgmt`, Flow Logs → Loki | раздел «Лабораторная работа 3» в [`lab1/report.md`](lab1/report.md), [`lab-3/scheme/telemetry.mmd`](lab-3/scheme/telemetry.mmd) |
| 4 | Kafka между оформлением заказа и складом: Strimzi (KRaft) на k3s через Helm, Kafka UI, мониторинг и алерты | [`lab-4/README.md`](lab-4/README.md), раздел «Лабораторная работа 4» в [`lab1/report.md`](lab1/report.md) |
| 5 | Хранилища данных: Block, File, Object — EBS / EFS / S3, жизненный цикл и Object Lock, схема по зонам | раздел «Лабораторная работа 5» в [`lab1/report.md`](lab1/report.md), [`lab-5/scheme/storage.mmd`](lab-5/scheme/storage.mmd) |
| 6 | Репликация PostgreSQL: primary + реплика в Docker Compose, replication lag, CAP, ручной failover, мониторинг и алерты | [`lab-6/README.md`](lab-6/README.md), раздел «Лабораторная работа 6» в [`lab1/report.md`](lab1/report.md) |
| 7 | Безопасность: Shared Responsibility, IAM-политика сервисного аккаунта, Vault, KMS и envelope encryption, SG / NACL / WAF, аудит | [`lab-7/README.md`](lab-7/README.md), раздел [«Лабораторная работа 7»](lab1/report.md#лабораторная-работа-7--безопасность-облачной-инфраструктуры-neoshop) в `lab1/report.md` |
| 8 | ELK для логов: Elasticsearch + Kibana, маппинг, поиск и агрегации, ILM + rollover через алиас, мониторинг через elasticsearch_exporter, Prometheus и Grafana с тремя алертами | [`lab-8/README.md`](lab-8/README.md), раздел «Лабораторная работа 8» в [`lab1/report.md`](lab1/report.md) |
| 9 | FinOps: модели цен On-Demand / CVoS / прерываемые, расчёт по прайсу Yandex Cloud, теги и бюджет в локальном эмуляторе, rightsizing, автомасштабирование, классы хранения | [`lab-9/README.md`](lab-9/README.md), раздел «Лабораторная работа 9» в [`lab1/report.md`](lab1/report.md) |
| 10 | Внутренний GitLab: единый вход в GitLab и Grafana через Keycloak (OIDC), nginx-рубеж с TLS и правилами доступа, статический и динамический (Kubernetes) раннеры под нагрузкой, мониторинг GitLab и три алерта | [`lab-10/README.md`](lab-10/README.md), раздел «Лабораторная работа 10» в [`lab1/report.md`](lab1/report.md) |
| 11 | Disaster Recovery: RPO/RTO/SLO, два региона с автоматическим переключением DNS, PostgreSQL с синхронной и асинхронной репликами, бэкапы с проверкой восстановления, runbook, хаос-эксперименты | [`lab-11/README.md`](lab-11/README.md), раздел [«Лабораторная работа 11»](lab1/report.md#лабораторная-работа-11--disaster-recovery-neoshop-два-региона-и-хаос-эксперименты) в `lab1/report.md` |
| 12 | Автоматизация с n8n и AI: разбор жалоб поддержки — локальная модель, два агента с MCP-серверами (логи и git), skills, проверка ответов кодом, тикеты и чат, мониторинг и три алерта | [`lab-12/README.md`](lab-12/README.md), раздел [«Лабораторная работа 12»](lab1/report.md#лабораторная-работа-12--автоматизация-devops-процесса-разбор-жалоб-поддержки-с-n8n-и-ai) в `lab1/report.md` |

## Структура

```
cloud_infrastructure_labs/
├── README.md              # этот файл: проект, автор, список лаб
├── lab1/
│   ├── AGENTS.md
│   ├── report.md          # сквозной отчёт: раздел на каждую лабу
│   └── scheme/
│       ├── vpc.png
│       └── vpc.svg
├── lab-2/
│   ├── README.md          # запуск стенда мониторинга, метрики, алерты
│   ├── docker-compose.yml
│   ├── app/               # заглушка NeoShop API
│   ├── alert-receiver/
│   ├── configs/
│   └── screenshots/
├── lab-3/
│   └── scheme/
│       └── telemetry.mmd  # схема телеметрии в VPC (Mermaid)
├── lab-4/
│   ├── README.md          # запуск через Helm, ситуации, дашборд, алерты
│   ├── order-service/     # издатель OrderCreated
│   ├── picker-service/    # сборщик, группа потребителей
│   ├── k8s/               # оператор Strimzi, стек мониторинга
│   ├── charts/neoshop/    # Kafka, топик, сервисы, Kafka UI, алерты — всё через values.yaml
│   └── screenshots/
├── lab-5/
│   └── scheme/
│       └── storage.mmd    # схема хранения данных по зонам (Mermaid)
├── lab-6/
│   ├── README.md          # запуск, лаг, CAP, failover, дашборд и алерты
│   ├── docker-compose.yml # primary, реплика, сервис, медленный канал, мониторинг
│   ├── configs/           # PostgreSQL, Prometheus, Grafana
│   ├── catalog-service/   # подопытный сервис: запись в primary, чтение с реплики
│   ├── slow-link/         # tc netem: медленный канал до реплики
│   └── screenshots/
├── lab-7/
│   ├── README.md          # где в отчёте ответ на каждое задание
│   ├── scheme/
│   │   ├── shared-responsibility.mmd  # две ветки ответственности (Mermaid)
│   │   └── traffic.mmd                # WAF → NACL → SG → приложение (Mermaid)
│   └── iam/
│       └── backup-sa-policy.json      # политика сервисного аккаунта бэкапов
├── lab-8/
│   ├── README.md          # запуск, статус кластера, поиск, ILM + rollover, мониторинг и алерты
│   ├── docker-compose.yml # Elasticsearch, Kibana, экспортер, Prometheus, Grafana
│   ├── configs/           # маппинг, ILM, шаблон индекса, kibana.yml, Prometheus, Grafana
│   ├── data/              # тестовые логи NeoShop
│   ├── queries/           # тела поисковых запросов и агрегации
│   ├── scripts/           # генерация и загрузка логов, ILM, налив в алиас
│   └── screenshots/
├── lab-9/
│   ├── README.md          # запуск расчёта и эмулятора
│   ├── docker-compose.yml # moto — локальный эмулятор AWS
│   ├── demo.sh            # демо-ВМ с тегами, бюджет, удаление
│   ├── data/              # цены из прайс-листа Yandex Cloud
│   ├── scripts/           # расчёт затрат и работа с эмулятором
│   └── screenshots/
├── lab-10/
│   ├── README.md          # запуск, единый вход, nginx, раннеры, мониторинг
│   ├── docker-compose.yml # GitLab, Keycloak, nginx, Prometheus, Grafana, статический раннер
│   ├── configs/           # nginx, gitlab.rb, realm Keycloak, раннеры, Prometheus, Grafana
│   ├── service/           # API NeoShop из Лабы 2, тесты, Dockerfile, .gitlab-ci.yml
│   ├── scripts/           # запуск, настройка GitLab, проверки, нагрузка
│   ├── results/           # вывод проверок и опытов с раннерами
│   └── screenshots/
├── lab-11/
│   ├── README.md          # стенд двух регионов, запуск, результаты экспериментов
│   ├── docker-compose.yml # два региона: балансировщики, фронтенд, API, PostgreSQL, etcd, DNS
│   ├── configs/           # DNS с проверками здоровья, HAProxy, pgBackRest
│   ├── postgres/          # образ PostgreSQL: Patroni, реплика региона B, бэкапы
│   ├── service/           # фронтенд, API и «покупатель», который измеряет простой
│   ├── scripts/           # запуск, хаос-эксперименты, переключение региона, проверка бэкапа
│   ├── results/           # вывод экспериментов
│   └── scheme/
│       └── dr-architecture.mmd  # два региона, зоны, реплики, точки переключения (Mermaid)
└── lab-12/
    ├── README.md          # где что лежит
    └── support-triage/    # кейс: разбор жалоб от поддержки
        ├── README.md          # кейс, запуск, проверка, мониторинг и алерты
        ├── workflow.json      # экспорт workflow из n8n
        ├── docker-compose.yml # n8n, два MCP-сервера, чат, экспортер, Prometheus, Grafana
        ├── skills/            # инструкции агента: найти ошибку, найти правку
        ├── mcp/               # образ с готовыми MCP-серверами
        ├── services/          # чат команды и экспортер метрик
        ├── configs/           # Prometheus с алертами, Grafana
        ├── data/              # логи по часам, список тикетов, размеченные жалобы
        ├── scripts/           # запуск, отправка жалобы, оценка
        ├── results/           # итог оценки, примеры тикетов, вывод алертов
        └── screenshots/       # workflow, три графика, дашборд
```

