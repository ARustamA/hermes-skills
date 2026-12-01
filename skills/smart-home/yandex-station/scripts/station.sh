#!/usr/bin/env bash
# station.sh - доступ к Yandex Station Lite 1 (yandexmicro) с Hermes-сервера.
# Каналы: SSH (dropbear, root по ключу) и ADB-over-TCP (root).
# Конфиг берётся из ~/.config/hermes-skills/yandex-station.env или переменных окружения.
set -uo pipefail

ENV_FILE="${STATION_ENV_FILE:-$HOME/.config/hermes-skills/yandex-station.env}"
if [ -f "$ENV_FILE" ]; then
  set -a; . "$ENV_FILE"; set +a
fi

STATION_HOST="${STATION_HOST:-}"
STATION_SSH_PORT="${STATION_SSH_PORT:-2222}"
STATION_ADB="${STATION_ADB:-}"
STATION_SSH_KEY="${STATION_SSH_KEY:-$HOME/.ssh/yana_station}"
BRIDGE_DIR="${STATION_BRIDGE_DIR:-/data/opt/quasar-bridge}"
CONTROL="$BRIDGE_DIR/app/control.sh"

die() { echo "station.sh: $*" >&2; exit 2; }
need_host() { [ -n "$STATION_HOST" ] || die "не задан STATION_HOST (см. $ENV_FILE)"; }

ssh_exec() {
  need_host
  ssh -p "$STATION_SSH_PORT" -i "$STATION_SSH_KEY" \
      -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new \
      root@"$STATION_HOST" "$@"
}

adb_exec() {
  [ -n "$STATION_ADB" ] || die "не задан STATION_ADB"
  adb connect "$STATION_ADB" >/dev/null 2>&1 || true
  adb -s "$STATION_ADB" shell "$@"
}

cmd="${1:-help}"; shift || true

case "$cmd" in
  status)       ssh_exec "sh $CONTROL status" ;;
  check)        ssh_exec "sh $CONTROL check" ;;
  backends)     ssh_exec "sh $CONTROL check-backends" ;;
  logs)         ssh_exec "sh $CONTROL logs" ;;
  restart)      ssh_exec "sh $CONTROL restart" ;;
  start)        ssh_exec "sh $CONTROL start" ;;
  stop)         ssh_exec "sh $CONTROL stop" ;;
  apply)        ssh_exec "sh $CONTROL apply" ;;
  rollback)     ssh_exec "sh $CONTROL rollback" ;;
  healthz)      ssh_exec "wget -qO- http://127.0.0.1:8443/healthz" ;;
  config)       ssh_exec "cat $BRIDGE_DIR/config.json" ;;
  conversations) ssh_exec "tail -n ${1:-50} $BRIDGE_DIR/conversations.jsonl" ;;
  ota)          ssh_exec "sh /data/opt/yandex-noupdate.sh status" ;;
  endpoint)     ssh_exec "cat $BRIDGE_DIR/endpoint-backup.json; echo; grep -o 'aliced.uniProxyUrl=[^;]*' /system/vendor/quasar/quasar.cfg 2>/dev/null" ;;
  diagnostics)  ssh_exec "wget -qO- http://127.0.0.1:2704/diagnostics/ | head -c 4000" ;;
  adb)          adb_exec "$@" ;;
  ssh)          ssh_exec "$@" ;;
  put)          # put <local-path> <remote-path>: scp на колонке не работает
                need_host
                src="$1"; dst="$2"
                ssh -p "$STATION_SSH_PORT" -i "$STATION_SSH_KEY" -o BatchMode=yes \
                    root@"$STATION_HOST" "cat > $dst" < "$src"
                echo "put: $dst" ;;
  *) cat <<'EOF'
usage: station.sh <command>

  status | check | backends | logs      состояние и логи Quasar Bridge
  start | stop | restart | apply         управление мостом
  rollback                               откат конфигурации моста
  healthz                                /healthz моста (loopback колонки)
  config                                 печать config.json моста
  conversations [N]                     последние N записей диалогов (jsonl)
  ota                                   статус запрета OTA
  endpoint                               текущий uniproxy-эндпоинт колонки
  diagnostics                            веб-панель диагностики (2704)
  adb <cmd...>                           ADB-root: adb shell <cmd>
  ssh <cmd...>                           произвольная команда под root по SSH
  put <local> <remote>                   передать файл (scp не работает)
EOF
     exit 0 ;;
esac