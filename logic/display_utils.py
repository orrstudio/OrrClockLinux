import logging
import os
import platform
import signal
import subprocess
import json
import time
from kivy.core.window import Window
from kivy.utils import platform as kivy_platform

logger = logging.getLogger(__name__)


def _ensure_hyprland_env():
    """Гарантирует наличие HYPRLAND_INSTANCE_SIGNATURE для работы hyprctl."""
    if os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        return True

    # Пытаемся найти сигнатуру из папки с сокетами Hyprland
    try:
        hypr_dir = os.path.join(os.path.expanduser('~'), '.local', 'state', 'hypr')
        if not os.path.isdir(hypr_dir):
            hypr_dir = f'/run/user/{os.getuid()}/hypr'
        if os.path.isdir(hypr_dir):
            for entry in os.listdir(hypr_dir):
                entry_path = os.path.join(hypr_dir, entry)
                if os.path.isdir(entry_path) and entry.count('_') >= 2:
                    # Проверяем, что есть сокет внутри
                    if os.path.exists(os.path.join(entry_path, '.socket.sock')):
                        os.environ['HYPRLAND_INSTANCE_SIGNATURE'] = entry
                        return True
    except Exception as e:
        logger.debug(f'Failed to scan hypr socket dir: {e}')

    # Пытаемся получить сигнатуру из hyprctl instances
    try:
        result = subprocess.run(
            ['hyprctl', 'instances', '-j'],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            instances = json.loads(result.stdout)
            if instances:
                sig = instances[0].get('signature', '')
                if sig:
                    os.environ['HYPRLAND_INSTANCE_SIGNATURE'] = sig
                    return True
    except Exception as e:
        logger.debug(f'Failed to detect Hyprland instance: {e}')
    return False


def _run_hyprctl(args, retries=3, delay=0.5):
    """Выполняет hyprctl команду с повторными попытками."""
    _ensure_hyprland_env()
    last_error = None
    for attempt in range(retries):
        try:
            result = subprocess.run(
                ['hyprctl'] + args,
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()
            last_error = f'return code {result.returncode}: {result.stderr.strip()}'
        except Exception as e:
            last_error = str(e)
        if attempt < retries - 1:
            time.sleep(delay)
    logger.debug(f'hyprctl error after {retries} attempts: {last_error}')
    return None


def get_monitor_info():
    """
    Возвращает информацию о всех реальных мониторах через hyprctl.
    Если hyprctl недоступен — fallback на Window.system_size.
    """
    output = _run_hyprctl(['monitors', '-j'])
    if output:
        try:
            monitors = json.loads(output)
            result = []
            for m in monitors:
                result.append({
                    'id': m.get('id', 0),
                    'name': m.get('name', 'Unknown'),
                    'width': m.get('width', Window.system_size[0]),
                    'height': m.get('height', Window.system_size[1]),
                    'x': m.get('x', 0),
                    'y': m.get('y', 0),
                    'is_primary': m.get('focused', False),
                })
            return result
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.debug(f'Failed to parse hyprctl monitors: {e}')

    # Fallback — один виртуальный экран
    return [{
        'id': 0,
        'name': 'Screen',
        'width': Window.system_size[0],
        'height': Window.system_size[1],
        'x': 0,
        'y': 0,
        'is_primary': True
    }]


def _parse_coord(value):
    """Парсит координату из hyprctl JSON."""
    if value is None:
        return 0, 0
    if isinstance(value, (int, float)):
        return int(value), 0
    if isinstance(value, str):
        parts = value.split(',')
        if len(parts) == 2:
            try:
                return int(parts[0]), int(parts[1])
            except ValueError:
                return 0, 0
        try:
            return int(value), 0
        except ValueError:
            return 0, 0
    if isinstance(value, list) and len(value) >= 2:
        try:
            return int(value[0]), int(value[1])
        except (ValueError, TypeError):
            return 0, 0
    return 0, 0


def _parse_size(value):
    """Парсит размер из hyprctl JSON."""
    return _parse_coord(value)


def get_window_info_from_hyprctl():
    """
    Возвращает информацию о окне приложения из hyprctl clients (по PID).
    Возвращает dict с ключами: address, monitor, floating, x, y, width, height или None.
    """
    output = _run_hyprctl(['clients', '-j'])
    if not output:
        return None

    try:
        clients = json.loads(output)
        my_pid = os.getpid()
        for client in clients:
            if client.get('pid') == my_pid:
                at_x, at_y = _parse_coord(client.get('at', '0,0'))
                size_w, size_h = _parse_size(client.get('size', '0,0'))
                return {
                    'address': client.get('address', ''),
                    'monitor': client.get('monitor', 0),
                    'floating': client.get('floating', 0),
                    'x': at_x,
                    'y': at_y,
                    'width': size_w,
                    'height': size_h,
                }
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.debug(f'Failed to parse hyprctl clients: {e}')

    return None


def get_window_info():
    """
    Возвращает текущие координаты и размеры окна.
    Сначала пробуем hyprctl (точно в Wayland), fallback на Window.
    """
    info = get_window_info_from_hyprctl()
    if info:
        return info
    return {
        'address': '',
        'monitor': 0,
        'floating': 0,
        'x': Window.left,
        'y': Window.top,
        'width': Window.width,
        'height': Window.height,
    }


def find_current_monitor():
    """
    Возвращает монитор, на котором сейчас находится окно приложения.
    """
    monitors = get_monitor_info()
    if not monitors:
        return None

    window_info = get_window_info_from_hyprctl()
    if window_info:
        monitor_id = window_info.get('monitor', 0)
        for m in monitors:
            if m['id'] == monitor_id:
                return m

    return monitors[0]


def move_window(x, y, retries=3):
    """
    Перемещает окно приложения на указанные координаты через hyprctl.
    Нужно в Wayland, так как Window.left/top не работают.
    """
    _ensure_hyprland_env()
    for attempt in range(retries):
        try:
            subprocess.run(
                ['hyprctl', 'dispatch', f'movewindow pixel {x} {y}'],
                capture_output=True, text=True, timeout=5
            )
            return
        except Exception as e:
            logger.debug(f'Failed to move window (attempt {attempt + 1}): {e}')
            if attempt < retries - 1:
                time.sleep(0.5)


def set_floating(address, floating=True, retries=3):
    """
    Устанавливает плавающий режим для окна по его адресу.
    Использует hyprctl dispatch togglefloating только если текущее состояние
    не совпадает с желаемым (чтобы не случайно выключить плавающий режим).
    """
    if not address:
        logger.debug('set_floating: пустой адрес окна')
        return
    _ensure_hyprland_env()
    for attempt in range(retries):
        try:
            # Проверяем текущее состояние floating для этого окна
            current = get_window_info_from_hyprctl()
            if current and current.get('address') == address:
                current_floating = bool(current.get('floating', 0))
                if current_floating == bool(floating):
                    return  # Уже в нужном состоянии, не трогаем

            # Используем match по заголовку, так как адрес может быть нестабильным
            subprocess.run(
                ['hyprctl', 'dispatch', 'togglefloating', f'title:Adhan'],
                capture_output=True, text=True, timeout=5
            )
            logger.debug(f'Window {address}: floating set to {floating}')
            return
        except Exception as e:
            logger.debug(f'Failed to set floating (attempt {attempt + 1}): {e}')
            if attempt < retries - 1:
                time.sleep(0.5)


def is_mobile_device():
    """
    Проверяет, является ли устройство мобильным
    """
    return platform in ('android', 'ios')
