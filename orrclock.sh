# Чтобы запустить обе команды в одном скрипте, 
# вам нужно одну из них запустить в фоновом режиме. 
# Это позволит скрипту продолжить выполнение 
# и запустить вторую команду.
#
# Вот как будет выглядеть объединенный скрипт:

#!/bin/bash

# Ждём, пока Wayland-сессия полностью инициализируется
HYPRLAND_SIG=""
for i in $(seq 1 120); do
    # Ищем сигнатуру Hyprland в папке с сокетами
    HYPRLAND_SIG=$(ls /run/user/$(id -u)/hypr/ 2>/dev/null | grep -E '^[0-9a-f]+_[0-9]+_[0-9]+$' | head -1)
    if [ -n "$HYPRLAND_SIG" ]; then
        break
    fi
    sleep 0.5
done

if [ -n "$HYPRLAND_SIG" ]; then
    export HYPRLAND_INSTANCE_SIGNATURE="$HYPRLAND_SIG"
else
    echo "WARNING: Hyprland session not detected after 60 seconds"
fi

# Powermate запускается отдельно через systemd user service (powermate.service).
# Запуск из этого скрипта отключён, чтобы избежать двойного запуска.
# powermate -d &

# Переходим в директорию вашего проекта
cd /home/orr/GitHub/OrrClockLinux/ || exit 1

# Активируем виртуальное окружение
source venv/bin/activate || exit 1

# Запускаем ваш Python-скрипт
exec python main.py

# Что здесь происходит:
#
# 1. Скрипт переходит к следующим строкам: 
#    cd, source и, наконец, python main.py.
#
# powermate запускается отдельно через systemd user service (powermate.service),
# поэтому из этого скрипта не запускается.
#
