# Лаба 7 — Безопасность облачной инфраструктуры NeoShop

Отчёт по этой лабе — раздел **[«Лабораторная работа 7»](../lab1/report.md#лабораторная-работа-7--безопасность-облачной-инфраструктуры-neoshop)** в общем отчёте. Файл `lab1/report.md` один на весь курс, поэтому открывай его по ссылкам ниже: они ведут сразу к нужному пункту.

Лаба проектная, ресурсы в облаке не создавались.

## Где какое задание

| Задание | Что требовалось | Где ответ |
| --- | --- | --- |
| 1.1, 1.2 | Диаграмма Shared Responsibility, граница «гипервизор», IaaS / PaaS / SaaS | [§1](../lab1/report.md#1-модель-shared-responsibility), [таблица по моделям](../lab1/report.md#iaas-paas-saas) |
| 1.3 | Кейс: утечка через Security Group | [кейс 1.3](../lab1/report.md#кейс-13-утечка-через-security-group) |
| 2.1 | JSON-политика сервисного аккаунта | [§2.1](../lab1/report.md#21-политика-сервисного-аккаунта-бэкапов), файл [`backup-sa-policy.json`](iam/backup-sa-policy.json) |
| 2.2 | Сущности IAM | [§2.2](../lab1/report.md#22-сущности-iam) |
| 2.3 | Least privilege, CI и S3 | [§2.3](../lab1/report.md#23-least-privilege) |
| 2.4 | Пять ошибок IAM | [§2.4](../lab1/report.md#24-пять-типичных-ошибок-iam) |
| 3.1 | Vault и AWS Secrets Manager | [§3.1](../lab1/report.md#31-vault-vs-aws-secrets-manager) |
| 3.2 | Чек-лист обращения с секретами | [§3.2](../lab1/report.md#32-чек-лист-обращения-с-секретами) |
| 3.3 | Кейс: пароль в публичном репозитории | [§3.3](../lab1/report.md#33-кейс-пароль-от-прод-базы-утёк-в-публичный-репозиторий) |
| 4.1 | In-transit и at-rest | [§4.1](../lab1/report.md#41-in-transit-и-at-rest) |
| 4.2 | Envelope encryption | [§4.2](../lab1/report.md#42-envelope-encryption) |
| 4.3 | Что и как шифруем | [§4.3](../lab1/report.md#43-что-и-как-шифруем) |
| 4.4 | Четыре ошибки шифрования | [§4.4](../lab1/report.md#44-четыре-ошибки-шифрования) |
| 5.1 | Security Group и Network ACL | [§5.1](../lab1/report.md#51-security-group-vs-network-acl), [подсети и фильтры](../lab1/report.md#52-подсети-и-фильтры-neoshop) |
| 5.2 | Схема WAF → NACL → SG → приложение | [§5.5](../lab1/report.md#55-схема-прохождения-трафика), файл [`traffic.mmd`](scheme/traffic.mmd) |
| 5.3 | Кейс: порты 443 и 22 | [§5.3](../lab1/report.md#53-кейс-443-для-веба-и-22-для-админов) |
| 5.4 | Угрозы уровня приложения и WAF | [§5.4](../lab1/report.md#54-угрозы-уровня-приложения-и-waf) |
| Требование заказчика | Аудит IAM, секретов и ключей | [§6](../lab1/report.md#6-аудит) |
| Отчёт 5.6 | Выводы | [§7](../lab1/report.md#7-выводы-4) |
| Разделы 6 и 7 задания | Чек-лист и контрольные вопросы | [§8](../lab1/report.md#8-чек-лист-самопроверки-4), [§9](../lab1/report.md#9-контрольные-вопросы-1) |

## Файлы

- [`scheme/shared-responsibility.mmd`](scheme/shared-responsibility.mmd) — две ветки ответственности: провайдер и клиент;
- [`scheme/traffic.mmd`](scheme/traffic.mmd) — путь запроса через три уровня защиты;
- [`iam/backup-sa-policy.json`](iam/backup-sa-policy.json) — политика сервисного аккаунта бэкапов.
