---
name: yandex-station
description: Manage the rooted Yandex Station over SSH and ADB.
version: 1.0.0
author: ARustamA
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [Smart Home, Yandex, Station, Quasar, Root, SSH, ADB]
    category: smart-home
---

# Yandex Station (yandexmicro): root-доступ и мост диалогов

Управление Яндекс Станцией Lite 1 (`yandexmicro`, arm64 Buildroot) с сервера: два канала —
SSH (dropbear, root по ключу) и ADB-over-TCP (root). Через них снимаются состояние моста
диалогов (Quasar Bridge), его логи и конфигурация.

## When to Use

Load this skill when the task touches the Station: «Алиса не отвечает», «проверь мост»,
«поменяй LLM у колонки», «покажи, что она слышала», «откати мост», «проверь блок OTA».

## Prerequisites

- `scripts/station.sh` — обёртка этого скилла, лежит рядом с этим файлом: `<каталог скилла>/scripts/station.sh` (при установке из git-репозитория на сервере — `/home/rus/hermes-skills/skills/smart-home/yandex-station/scripts/station.sh`).
- Конфиг подключения: `~/.config/hermes-skills/yandex-station.env` (создаётся один раз):
  ```
  STATION_HOST=<ip станции>
  STATION_SSH_PORT=2222
  STATION_ADB=<ip станции>:5555
  STATION_SSH_KEY=/home/rus/.ssh/yana_station
  STATION_BRIDGE_DIR=/data/opt/quasar-bridge
  ```
  Переменные окружения имеют приоритет над файлом.
- SSH-ключ `STATION_SSH_KEY` — приватный ключ, которому станция доверяет в
  `/root/.ssh/authorized_keys`. Вход только по ключу: пароля и `scp` на колонке нет.
- Для ADB-канала на сервере нужен `adb` (`apt-get install -y adb`) и включённый сетевой ADB
  на станции.

## How to Run

```bash
scripts/station.sh <command>
```

Все команды ходят на станцию по SSH; `adb` и `ssh` — для произвольных команд.

## Quick Reference

| Задача | Команда |
| --- | --- |
| Мост жив? | `station.sh status` |
| LLM/бэкенды | `station.sh backends` |
| Логи моста | `station.sh logs` |
| Здоровье и фичи | `station.sh healthz` |
| Конфиг моста | `station.sh config` |
| Что говорили | `station.sh conversations 50` |
| Блок OTA | `station.sh ota` |
| uniproxy-эндпоинт | `station.sh endpoint` |
| Диагностика (2704) | `station.sh diagnostics` |
| Перезапустить мост | `station.sh restart` |
| Применить конфиг | `station.sh apply` |
| Откат конфига | `station.sh rollback` |
| Произвольная команда | `station.sh ssh <cmd>` / `station.sh adb <cmd>` |
| Передать файл | `station.sh put <local> <remote>` |

## Procedure

1. Состояние: `status`, затем `healthz` (там `status`, `routing_default_route`,
   `assistant_tools_enabled`, `home_assistant_enabled`, `mcp_servers_configured`) и
   `backends` (проверка LLM и апстрима).
2. Если LLM недоступен — `backends` покажет `LLM transport failed`. Причина обычно в
   недоступном LLM-эндпоинте (в конфиге `llm.base_url`), а не в мосте.
3. Правка конфига моста: забрать `config`, изменить на сервере, передать на станцию
   `put`, применить `apply` и перезапустить `restart`. Перед записью в `/` нужен
   `mount -o remount,rw /`, после правки — вернуть `mount -o remount,ro /`.
4. Проверка: `healthz` (`status: ok`), `backends` (без ошибок), `conversations` (новые
   записи с `event:"route"`).

## Pitfalls

- Мост слушает **только loopback** (`127.0.0.1:8443`, `allowed_ips` = 127.0.0.1/::1) и
  наружу не выставлен: с сервера до него нет прямого HTTP — только через SSH/ADB колонки.
- `scp` и `sftp` на колонке отсутствуют (busybox): файл передаётся только потоком в
  `ssh ... 'cat > file'` — это уже делает `station.sh put`.
- `/data` — единственный персистентный rw-том; `/` (ubifs) и `/system/vendor/quasar`
  смонтированы `ro`. Правки вне `/data` не переживут перезагрузку.
- **Не трогать** маркеры `/data/quasar/activate_adb_quasmodrom` и
  `/data/quasar/activate_network_adb` (они под `chattr +i`) и не снимать блок OTA:
  без них теряется root-захват и защита от обновления прошивки.
- `control.sh logs` и `conversations` печатают текст реплик пользователя — не писать эти
  выдержки в публичные места.
- Диагностика `:2704` отдаёт состояние устройства; её вывод тоже чувствителен.

## Verification

После любого изменения: `status` показывает `Bridge healthy`, `healthz` — `"status":"ok"`,
`backends` — без `LLM check failed`, а `conversations` содержит свежие записи с
`"delivered":true`.