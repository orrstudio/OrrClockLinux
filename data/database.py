# data/database.py
from pathlib import Path
import sqlite3

class SettingsDatabase:
    def __init__(self, db_path='data/settings.db'):
        # Создаем директорию data если её нет
        Path("data").mkdir(exist_ok=True)
        self.db_path = db_path
        self.connection = sqlite3.connect(self.db_path)
        self.cursor = self.connection.cursor()
        self.init_database()
    
    def init_database(self):
        """Инициализация базы данных"""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        
        # Вставляем значения по умолчанию, если их нет
        default_settings = [
            ('color', 'lime'),
            ('debug_mode', '0'),  # По умолчанию отладочный режим выключен
            ('selected_muezzin', 'Default Adhan')  # Значение по умолчанию для выбранного муэдзина
        ]
        
        for key, value in default_settings:
            self.cursor.execute("""
                INSERT OR IGNORE INTO settings (key, value) 
                VALUES (?, ?)
            """, (key, value))
        
        # Создаем таблицу для хранения параметров главного окна, если она не существует
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS window_settings (
                id INTEGER PRIMARY KEY,
                width INTEGER,
                height INTEGER,
                x INTEGER,
                y INTEGER,
                monitor INTEGER DEFAULT 0,
                floating INTEGER DEFAULT 0
            )
        ''')
        # Миграция: добавляем колонки, если таблица уже существует без них
        for col, col_type in [('monitor', 'INTEGER DEFAULT 0'), ('floating', 'INTEGER DEFAULT 0')]:
            try:
                self.cursor.execute(f'ALTER TABLE window_settings ADD COLUMN {col} {col_type}')
                self.connection.commit()
            except Exception:
                # Колонка уже существует — игнорируем
                pass
        
        # Создаем таблицу для хранения параметров окна настроек, если она не существует
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings_window_settings (
                id INTEGER PRIMARY KEY,
                width INTEGER,
                height INTEGER,
                x INTEGER,
                y INTEGER
            )
        ''')
        
        self.connection.commit()

    def get_setting(self, key, default_value=None):
        """
        Получение значения настройки
        
        Args:
            key (str): Ключ настройки
            default_value: Значение по умолчанию, если настройка не найдена
            
        Returns:
            Значение настройки или default_value, если настройка не найдена
            
        Note:
            Для булевых значений возвращает строки '1' (True) или '0' (False)
        """
        # Значения по умолчанию для настроек
        default_settings = {
            'debug_mode': '0',  # По умолчанию отладочный режим выключен
            'color': 'lime',    # Цвет по умолчанию
        }
        
        # Если запрашиваемая настройка есть в значениях по умолчанию,
        # но не указано значение по умолчанию, используем наше
        if key in default_settings and default_value is None:
            default_value = default_settings[key]
        
        try:
            self.cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            result = self.cursor.fetchone()
            
            # Если настройка не найдена, сохраняем значение по умолчанию
            if result is None and key in default_settings:
                self.save_setting(key, default_settings[key])
                return default_settings[key]
                
            return result[0] if result is not None else default_value
            
        except Exception as e:
            from kivy.logger import Logger
            Logger.error(f'Error getting setting {key}: {e}')
            return default_value
    
    def save_setting(self, key, value):
        """Сохранение значения настройки"""
        self.cursor.execute("""
            INSERT OR REPLACE INTO settings (key, value) 
            VALUES (?, ?)
        """, (key, value))
        self.connection.commit()

    def save_window_settings(self, width, height, x, y, monitor=0, floating=0):
        """
        Сохраняет настройки главного окна в БД
        """
        try:
            # Сохраняем абсолютные координаты, монитор и плавающий режим
            self.cursor.execute('''
                INSERT OR REPLACE INTO window_settings 
                (id, width, height, x, y, monitor, floating) 
                VALUES (1, ?, ?, ?, ?, ?, ?)
            ''', (width, height, x, y, monitor, floating))
            self.connection.commit()
        except Exception as e:
            from kivy.logger import Logger
            Logger.error(f'Error saving main window settings: {e}')
            
    def save_settings_window_settings(self, width, height, x, y):
        """
        Сохраняет настройки окна настроек в БД
        """
        try:
            # Сохраняем абсолютные координаты
            self.cursor.execute('''
                INSERT OR REPLACE INTO settings_window_settings 
                (id, width, height, x, y) 
                VALUES (1, ?, ?, ?, ?)
            ''', (width, height, x, y))
            self.connection.commit()
        except Exception as e:
            from kivy.logger import Logger
            Logger.error(f'Error saving settings window settings: {e}')

    def get_window_settings(self):
        """
        Загружает настройки главного окна из БД
        Возвращает кортеж (width, height, x, y, monitor, floating) или None
        """
        try:
            self.cursor.execute('SELECT width, height, x, y, monitor, floating FROM window_settings WHERE id = 1')
            settings = self.cursor.fetchone()
            if settings:
                return settings
        except Exception:
            pass
        return None
        
    def get_settings_window_settings(self):
        """
        Загружает настройки окна настроек из БД
        """
        try:
            self.cursor.execute('SELECT width, height, x, y FROM settings_window_settings WHERE id = 1')
            settings = self.cursor.fetchone()
            if settings:
                return settings
        except Exception as e:
            from kivy.logger import Logger
            Logger.error(f'Error loading settings window settings: {e}')
        return None

    def apply_window_settings(self, window):
        """
        Применяет настройки главного окна
        Если настройки не найдены в базе данных, устанавливает размеры по умолчанию 715x1000
        """
        settings = self.get_window_settings()
        if settings:
            width, height, x, y, monitor, floating = settings
            window.size = (width, height)
            # В Wayland (Hyprland) Window.left/top не работают — позиция задаётся через hyprctl
            # Сохраняем желаемую позицию; перемещение произойдёт из main.py после запуска окна
            window.left = x
            window.top = y
            from kivy.logger import Logger
            Logger.info(f'DataBase: Size: Width:{width} X Height:{height}; Position: Left:{x} X Top:{y}; Monitor:{monitor}; Floating:{bool(floating)}')
        else:
            # Устанавливаем размеры по умолчанию, если настройки не найдены
            width, height = 715, 1000
            window.size = (width, height)
            # Центрируем окно на основном (фокусированном) мониторе, а не на всём system_size
            try:
                from logic.display_utils import get_monitor_info
                monitors = get_monitor_info()
                primary = next((m for m in monitors if m.get('is_primary')), monitors[0] if monitors else None)
                if primary:
                    window.left = primary['x'] + (primary['width'] - width) // 2
                    window.top = primary['y'] + (primary['height'] - height) // 2
                else:
                    window.left = (window.system_size[0] - width) // 2
                    window.top = (window.system_size[1] - height) // 2
            except Exception:
                window.left = (window.system_size[0] - width) // 2
                window.top = (window.system_size[1] - height) // 2
            from kivy.logger import Logger
            Logger.info(f'DataBase: Default: Size: Width:{width} X Height:{height}; Position: Left:{window.left} X Top:{window.top}')
            
    def apply_settings_window_settings(self, window):
        """
        Применяет настройки окна настроек
        Если настройки не найдены в базе данных, оставляет текущие размеры и положение
        """
        settings = self.get_settings_window_settings()
        if settings:
            width, height, x, y = settings
            # Устанавливаем размеры окна
            if hasattr(window, 'size'):
                window.size = (width, height)
            
            # Устанавливаем позицию окна
            if hasattr(window, 'left') and hasattr(window, 'top'):
                window.left = x
                window.top = y
            elif hasattr(window, 'x') and hasattr(window, 'y'):
                window.x = x
                window.y = y
            
            # Принудительно обновляем размеры и позицию
            if hasattr(window, 'do_layout'):
                window.do_layout()
