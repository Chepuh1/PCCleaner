"""Язык интерфейса: русский по умолчанию, английский через словарь EN."""

import ctypes

from pcc.state import load_state


# ───────────────────────── Язык интерфейса (русский / English) ─────────────────────────
def detect_lang():
    """Язык из настроек; при первом запуске — по языку Windows (ru/uk/be → русский)."""
    lang = load_state().get("lang")
    if lang in ("ru", "en"):
        return lang
    try:
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return "ru" if lid in (0x19, 0x22, 0x23) else "en"
    except Exception:
        return "ru"


LANG = detect_lang()


def apply_language(lang):
    """Делает язык текущим. Тексты берутся через T() при создании виджетов, поэтому после
    смены языка интерфейс перестраивается (CleanerApp.rebuild_ui)."""
    global LANG
    LANG = lang if lang in ("ru", "en") else "ru"


LANGUAGES = (("ru", "Русский"), ("en", "English"))  # названия — на своём языке, не переводятся


def T(text):
    """Перевод строки интерфейса. Ключ — русский текст; нет перевода — русский как есть."""
    return EN.get(text, text) if LANG == "en" else text


EN = {
    # ── Автозагрузка ──
    '🚀  Автозагрузка': '🚀  Startup',
    'Автозагрузка': 'Startup',
    'Параметры Windows': 'Windows Settings',
    'Запускать PCCleaner вместе с Windows': 'Start PCCleaner with Windows',
    'Свёрнутым, без сканирования диска — чтобы работало автовключение игрового режима':
        'Minimized, without a disk scan — so that game mode can turn on automatically',
    'Отключить отмеченные': 'Disable selected',
    'Включить отмеченные': 'Enable selected',
    'Расположение': 'Location',
    'Загрузка…': 'Loading…',
    'Включено: {0} из {1}': 'Enabled: {0} of {1}',
    '   •   Отмечено: {0}': '   •   Selected: {0}',
    'Отметьте программы в списке.': 'Select programs in the list.',
    'Отметьте программу в списке.': 'Select a program in the list.',
    'Отключить автозапуск ({0} шт.)?\n\nПрограммы не удаляются: они просто не будут запускаться '
    'вместе с Windows. Включить обратно можно здесь или в Диспетчере задач.':
        'Disable startup for {0} item(s)?\n\nPrograms are not removed: they just won’t start '
        'with Windows. You can turn them back on here or in Task Manager.',
    '\n\nСреди них компоненты Windows и драйверов: {0}. Например, без службы звука может не '
    'определяться подключение наушников.':
        '\n\nThey include Windows and driver components: {0}. For example, without the audio '
        'service headphone connection may not be detected.',
    'Включено': 'Enabled',
    'Отключено': 'Disabled',
    'Не удалось изменить: {0}.\n\nЗаписи для всех пользователей (значок 🛡) меняются только с '
    'правами администратора.':
        'Could not change: {0}.\n\nEntries for all users (🛡 icon) can be changed only with '
        'administrator rights.',
    'Файл программы не найден:\n{0}': 'Program file not found:\n{0}',
    'Не удалось изменить автозапуск PCCleaner.': 'Could not change PCCleaner startup.',
    'Реестр • только вы': 'Registry • you only',
    'Реестр • все пользователи': 'Registry • all users',
    'Реестр • 32-бит, все': 'Registry • 32-bit, all users',
    'Папка автозагрузки': 'Startup folder',
    'Общая папка автозагрузки': 'Common startup folder',

    # ── Игровой режим: профили игр, видеокарта, аппаратное планирование GPU ──
    '✔ Игровой режим Windows включён, фоновая запись игр отключена':
        '✔ Windows Game Mode enabled, background game recording disabled',
    '✔ Прозрачность и эффекты переведены в режим производительности':
        '✔ Transparency and effects set for performance',
    'Найти игры': 'Find games',
    '🔍  Найти игры': '🔍  Find games',
    'Игры, которые уже распознала Windows, и программы, запущенные сейчас. Запустите игру, '
    'если её нет в списке, и нажмите «Обновить».':
        'Games Windows has already recognized and programs running right now. If a game is '
        'missing, start it and click “Refresh”.',
    'Добавить отмеченные': 'Add selected',
    'Поиск…': 'Searching…',
    'Игра': 'Game',
    'Запущена': 'Running',
    'Найдено: {0}   •   Отмечено: {1}': 'Found: {0}   •   Selected: {1}',
    'Отметьте игры в списке.': 'Select games in the list.',
    'Максимальная производительность': 'Maximum performance',
    'схема питания Windows': 'Windows power plan',
    'и отключение фоновой записи игр': 'and background game recording off',
    'Без прозрачности и анимаций': 'No transparency or animations',
    'визуальные эффекты Windows': 'Windows visual effects',
    'Без Power Throttling': 'No Power Throttling',
    'нужны права администратора': 'requires administrator rights',
    'Игры и профили': 'Games and profiles',
    '🎮  Игры и профили': '🎮  Games and profiles',
    'Когда запускается игра из списка, PCCleaner сам включает игровой режим с её настройками '
    'и возвращает всё обратно после выхода из игры. Отметьте одну или несколько игр, чтобы '
    'изменить их профиль.':
        'When a game from the list starts, PCCleaner turns on game mode with that game’s '
        'settings and restores everything after you quit. Select one or more games to edit '
        'their profile.',
    '+ Выбрать exe…': '+ Choose exe…',
    'Список игр пуст.\n\nНажмите «Найти игры» — там игры, которые уже распознала Windows,\n'
    'и запущенные сейчас программы.':
        'The game list is empty.\n\nClick “Find games” to see games Windows has recognized\n'
        'and programs running now.',
    'Включать игровой режим при запуске': 'Turn on game mode at launch',
    'ЧТО МЕНЯТЬ': 'WHAT TO CHANGE',
    'ВИДЕОКАРТА ДЛЯ ИГРЫ': 'GRAPHICS CARD FOR THE GAME',
    'Не менять': 'Don’t change',
    'Высокая производительность': 'High performance',
    'Энергосбережение': 'Power saving',
    'Решает Windows': 'Let Windows decide',
    'Файл не найден': 'File not found',
    'Авто ✔': 'Auto ✔',
    'Авто выкл': 'Auto off',
    'Игр в списке: {0}   •   Отмечено: {1}': 'Games in list: {0}   •   Selected: {1}',
    'Профиль игры': 'Game profile',
    'Отметьте игру в списке слева': 'Select a game in the list on the left',
    'Отмечено игр: {0}': 'Games selected: {0}',
    'Изменения применятся ко всем отмеченным': 'Changes apply to all selected games',
    'не задано': 'not set',
    'Сейчас в Windows: {0}.': 'Currently in Windows: {0}.',
    'Нет данных о видеокартах.': 'No graphics card data.',
    'На этом ПК одна видеокарта — выбор обычно не нужен.':
        'This PC has one graphics card — usually no choice is needed.',
    'Windows запоминает выбор для exe — он действует всегда, даже без PCCleaner.':
        'Windows remembers the choice for the exe — it applies always, even without PCCleaner.',
    'Не менять (как настроено в Windows)': 'Don’t change (as set in Windows)',
    'Энергосбережение — {0}': 'Power saving — {0}',
    'Высокая производительность — {0}': 'High performance — {0}',
    'Не удалось сохранить выбор видеокарты.': 'Could not save the graphics card choice.',
    'Exe-файл игры': 'Game exe file',
    'Убрать из списка игр: {0}?\n\nВыбор видеокарты для них вернётся к прежней настройке '
    'Windows.':
        'Remove games from the list: {0}?\n\nTheir graphics card choice will return to the '
        'previous Windows setting.',
    'Игра «{0}» ещё запущена, игровой режим включён для неё автоматически.\n\nВернуть обычные '
    'настройки сейчас?\n\nДа — вернуть сейчас.\nНет — оставить; настройки вернутся при '
    'следующем запуске PCCleaner.':
        '“{0}” is still running and game mode was turned on for it automatically.\n\n'
        'Restore normal settings now?\n\nYes — restore now.\nNo — keep them; settings will be '
        'restored the next time PCCleaner starts.',
    'Автовключение при запуске игр из списка': 'Auto-enable when a listed game starts',
    'Аппаратное планирование GPU': 'Hardware-accelerated GPU scheduling',
    '🎯  Игры и профили': '🎯  Games and profiles',
    'Список игр пуст — добавьте их в «Игры и профили»':
        'The game list is empty — add games in “Games and profiles”',
    'Игр в списке: {0}, с автовключением: {1}  •  работает, пока PCCleaner открыт или свёрнут':
        'Games in list: {0}, auto-enabled: {1}  •  works while PCCleaner is open or minimized',
    'Сначала добавьте игры в список — откроется окно «Игры и профили».':
        'Add games to the list first — the “Games and profiles” window will open.',
    'Видеокарта не поддерживает': 'Not supported by the graphics card',
    'Доступно только в Windows': 'Available on Windows only',
    'Включится после перезагрузки': 'Turns on after restart',
    'Выключится после перезагрузки': 'Turns off after restart',
    'Сейчас включено': 'Currently on',
    'Сейчас выключено': 'Currently off',
    'менять — с правами администратора': 'changing requires administrator rights',
    'Включить аппаратное планирование GPU?\n\nВидеокарта сама управляет своей памятью и '
    'очередью кадров: обычно это немного снижает задержку и нагрузку на процессор в играх. '
    'Изредка вызывает подтормаживания в старых играх или при записи видео.\n\nИзменение '
    'вступит в силу после перезагрузки.':
        'Turn on hardware-accelerated GPU scheduling?\n\nThe graphics card manages its own '
        'memory and frame queue: this usually slightly lowers latency and CPU load in games. '
        'Occasionally it causes stutter in older games or while recording video.\n\nThe change '
        'takes effect after a restart.',
    'Выключить аппаратное планирование GPU?\n\nИмеет смысл, если после его включения появились '
    'подтормаживания или вылеты.\n\nИзменение вступит в силу после перезагрузки.':
        'Turn off hardware-accelerated GPU scheduling?\n\nWorth doing if stutter or crashes '
        'appeared after turning it on.\n\nThe change takes effect after a restart.',
    'Не удалось изменить настройку. Нужны права администратора.':
        'Could not change the setting. Administrator rights are required.',
    'Перезагрузите компьютер, чтобы изменение вступило в силу':
        'Restart the computer for the change to take effect',
    'Настройка вернулась к текущему состоянию': 'The setting is back to its current state',
    '🎮  Включён автоматически: {0}': '🎮  Turned on automatically: {0}',
    '{0} закрыта — настройки возвращены': '{0} closed — settings restored',

    '{0:.1f} / {1:.1f} ГБ': '{0:.1f} / {1:.1f} GB',
    '{0:.1f} ГБ':
        '{0:.1f} GB',
    'Б':
        'B',
    'КБ':
        'KB',
    'МБ':
        'MB',
    'ГБ':
        'GB',
    'ТБ':
        'TB',
    'Временные файлы пользователя':
        'User temporary files',
    'Папка %TEMP% — мусор от программ и установщиков':
        '%TEMP% folder — leftovers from programs and installers',
    'Временные файлы Windows':
        'Windows temporary files',
    'Кэш ускорения запуска программ — очистка замедлит их запуск':
        'Program launch cache — cleaning it slows program startup',
    'Кэш миниатюр и значков':
        'Thumbnail and icon cache',
    'thumbcache / iconcache проводника':
        'Explorer thumbcache / iconcache',
    'Дампы сбоев':
        'Crash dumps',
    'Файлы отчётов об ошибках приложений':
        'Application error report files',
    'Кэш Google Chrome':
        'Google Chrome cache',
    'Закройте браузер перед очисткой':
        'Close the browser before cleaning',
    'Кэш Microsoft Edge':
        'Microsoft Edge cache',
    'Корзина':
        'Recycle Bin',
    'Удалённые файлы будут стёрты безвозвратно':
        'Deleted files will be erased permanently',
    '✔ Анимации окон отключены':
        '✔ Window animations disabled',
    'Часть визуальных эффектов применится после перезахода в Windows.':
        'Some visual effects will apply after you sign in to Windows again.',
    'Приложение Microsoft Store':
        'Microsoft Store app',
    'Собираю список файлов…':
        'Collecting the file list…',
    'Найдено: {0}':
        'Found: {0}',
    '   •   Отмечено: {0} ({1})':
        '   •   Selected: {0} ({1})',
    'Удалить отмеченные файлы: {0} шт. (≈ {1})?\n\nЭто действие необратимо — файлы не попадут в корзину.':
        'Delete the selected files: {0} (≈ {1})?\n\nThis cannot be undone — the files will not go to the Recycle Bin.',
    'Удалить выбранные файлы (≈ {0})?\n\n':
        'Delete the selected files (≈ {0})?\n\n',
    'Файлы, которые сейчас используются, будут пропущены.':
        'Files that are currently in use will be skipped.',
    'Освободить память пользовательских программ?\n\nКритические процессы Windows, службы, антивирус и античиты затронуты не будут.':
        'Free up memory used by user programs?\n\nCritical Windows processes, services, antivirus and anti-cheat software will not be affected.',
    'Программ: {0}   •   Отмечено: {1}':
        'Programs: {0}   •   Selected: {1}',
    'Выбрано: {0} из {1}':
        'Selected: {0} of {1}',
    'Готово: {0}  •  файлов: {1}  •  {2} → {3}  •  {4:.1f} с':
        'Done: {0}  •  files: {1}  •  {2} → {3}  •  {4:.1f} s',
    'Нужно разрешение':
        'Permission required',
    'занят':
        'in use',
    '✖ Схема максимальной производительности недоступна на этом ПК':
        '✖ The Ultimate Performance power plan is not available on this PC',
    '✔ Игровой режим Windows включён, фоновая запись игр отключена, прозрачность и эффекты переведены в режим производительности':
        '✔ Windows Game Mode enabled, background game recording disabled, transparency and effects set for performance',
    '✔ Отключено энергосбережение процессов (Power Throttling)':
        '✔ Process power saving disabled (Power Throttling)',
    '✔ Схема питания, реестр и анимации возвращены как было.':
        '✔ Power plan, registry and animations restored.',
    'Настройки PCCleaner':
        'PCCleaner settings',
    'PowerShell: профиль':
        'PowerShell: profile',
    'PowerShell 7: профиль':
        'PowerShell 7: profile',
    'VS Code: настройки':
        'VS Code: settings',
    'Windows Terminal: настройки':
        'Windows Terminal: settings',
    'Файл hosts':
        'hosts file',
    'н/д':
        'n/a',
    'Белый список':
        'Whitelist',
    'Особые файлы — выбор для удаления':
        'Special files — choose what to delete',
    ' (показаны первые {0})':
        ' (showing the first {0})',
    '\n\nПри отказе в доступе для файла будет изменён владелец и выданы права администраторам.':
        '\n\nIf access is denied, the file owner will be changed and administrators will be granted access.',
    'Файлов к удалению':
        'Files to delete',
    'Выбрано категорий':
        'Categories selected',
    'Больше всего места занимает':
        'Takes up the most space',
    'Очистить':
        'Clean',
    'Сканировать':
        'Scan',
    '📂  Особые файлы':
        '📂  Special files',
    'Удалять скрытые и системные файлы':
        'Delete hidden and system files',
    'Файлы с атрибутами «скрытый» и «системный» внутри выбранных папок':
        'Files with the “hidden” and “system” attributes inside the selected folders',
    'Принудительное удаление защищённых файлов':
        'Force-delete protected files',
    '\n• Исключены белым списком: {0}.':
        '\n• Excluded by the whitelist: {0}.',
    '\n• Будут удалены скрытые и системные файлы в выбранных папках.':
        '\n• Hidden and system files in the selected folders will be deleted.',
    '\n• Для защищённых файлов будет изменён владелец и выданы права администраторам.':
        '\n• For protected files, the owner will be changed and administrators will be granted access.',
    'НАГРУЗКА НА СИСТЕМУ':
        'SYSTEM LOAD',
    'Процессор':
        'Processor',
    'Видеокарта':
        'Graphics card',
    'Память':
        'Memory',
    'ОЧИСТКА ОПЕРАТИВНОЙ ПАМЯТИ':
        'RAM CLEANUP',
    '🧠  Очистить память':
        '🧠  Free up memory',
    'ИГРОВОЙ РЕЖИМ':
        'GAME MODE',
    '\n\nДополнительно будет сброшен кэш памяти Windows.':
        '\n\nThe Windows memory cache will also be flushed.',
    'Удалить выбранные':
        'Uninstall selected',
    'Тихое удаление, если поддерживается':
        'Silent uninstall, if supported',
    'Без окон деинсталлятора. Строки с замком 🔒 — защищённые компоненты, их удалить нельзя':
        'No uninstaller windows. Rows with a lock 🔒 are protected components and cannot be removed',
    '\n… и ещё {0}':
        '\n… and {0} more',
    '💾  Создать бэкап':
        '💾  Create backup',
    '📂  Открыть папку':
        '📂  Open folder',
    'Папка бэкапов':
        'Backup folder',
    'Имя архива':
        'Archive name',
    'Пропускать кэш и служебные папки':
        'Skip cache and service folders',
    'Cache, node_modules, __pycache__, .venv, logs и т. п. — бэкап быстрее и меньше':
        'Cache, node_modules, __pycache__, .venv, logs, etc. — faster and smaller backup',
    'Сильное сжатие':
        'Strong compression',
    'Архив меньше, но создаётся в несколько раз дольше':
        'Smaller archive, but takes several times longer to create',
    '   •   {0}{1}, файлов: {2}':
        '   •   {0}{1}, files: {2}',
    '  •  пропущено: {0}':
        '  •  skipped: {0}',
    'PCCleaner — чёткая графика':
        'PCCleaner — crisp graphics',
    'Для ровной сглаженной графики нужен модуль Pillow, но он не установлен в этом окружении Python. Без него края диаграмм и кнопок получаются рваными.\n\nУстановить сейчас? (pip install pillow, нужен интернет, около 10–30 секунд)\n\nДа — установить и перезапустить\nНет — не предлагать больше\nОтмена — спросить в следующий раз':
        "Smooth, anti-aliased graphics require the Pillow module, but it is not installed in this Python environment. Without it, the edges of charts and buttons look jagged.\n\nInstall it now? (pip install pillow, requires internet, about 10–30 seconds)\n\nYes — install and restart\nNo — don't ask again\nCancel — ask next time",
    'Установка Pillow':
        'Installing Pillow',
    'Скрытый':
        'Hidden',
    'Системный':
        'System',
    'Только чтение':
        'Read-only',
    'Игровой режим доступен только в Windows.':
        'Game mode is available only on Windows.',
    'Игровой режим уже включён.':
        'Game mode is already on.',
    '✔ Схема питания: максимальная производительность':
        '✔ Power plan: Ultimate Performance',
    '✖ Не удалось переключить схему питания':
        '✖ Could not switch the power plan',
    '• Power Throttling не изменён — нужны права администратора':
        '• Power Throttling unchanged — administrator rights required',
    'Игровой режим не был включён.':
        'Game mode was not on.',
    '+ Файлы':
        '+ Files',
    '+ Папка':
        '+ Folder',
    'Файлы для белого списка':
        'Files for the whitelist',
    'Папка для белого списка':
        'Folder for the whitelist',
    'Такого пути не существует.':
        'This path does not exist.',
    'Отметьте строки в списке.':
        'Check rows in the list.',
    'Выбрать всё':
        'Select all',
    'Снять выбор':
        'Clear selection',
    '+ Добавить папку':
        '+ Add folder',
    'Обновить':
        'Refresh',
    'Поиск…   ':
        'Searching…   ',
    'Папка для поиска особых файлов':
        'Folder to search for special files',
    'Папка защищена':
        'Protected folder',
    'Эта папка относится к Windows, Program Files или загрузчику.\nУдаление файлов в ней может сломать систему, поэтому она недоступна.':
        'This folder belongs to Windows, Program Files or the boot loader.\nDeleting files in it can break the system, so it is not available.',
    'Особые файлы':
        'Special files',
    'Ничего не отмечено.':
        'Nothing is checked.',
    'Подтверждение':
        'Confirmation',
    'Удаление…':
        'Deleting…',
    'Готов к работе':
        'Ready',
    'Получение доступа через права администратора (takeown / icacls)':
        'Gaining access with administrator rights (takeown / icacls)',
    'Требуется запуск от администратора':
        'Requires running as administrator',
    '{0} из {1}':
        '{0} of {1}',
    'к очистке':
        'to clean',
    'Сканирование…':
        'Scanning…',
    'Ничего не выбрано.':
        'Nothing is selected.',
    'Очистка…':
        'Cleaning…',
    'нет данных':
        'no data',
    'Очистка памяти':
        'Memory cleanup',
    'Выполняю…':
        'Working…',
    'Игровой режим':
        'Game mode',
    'Доступно только в Windows.':
        'Available only on Windows.',
    'По имени':
        'By name',
    'По размеру':
        'By size',
    'Загрузка…   ':
        'Loading…   ',
    'Программы':
        'Programs',
    'Удаление программ':
        'Uninstall programs',
    'Будут запущены программы удаления ({0} шт.):\n\n{1}\n\nЭто необратимо. Продолжить?':
        'Uninstallers will be launched for {0} program(s):\n\n{1}\n\nThis cannot be undone. Continue?',
    '+ Типовые конфиги':
        '+ Standard configs',
    'Отметьте, что сохранить, и нажмите «Создать бэкап»':
        'Check what to save and click “Create backup”',
    'Бэкап':
        'Backup',
    'Все найденные типовые конфиги уже в списке.':
        'All standard configs found are already in the list.',
    'Отметьте строки, которые нужно убрать из списка.':
        'Check the rows you want to remove from the list.',
    'Убрать из списка отмеченные пункты ({0})?\n\nСами файлы на диске не удаляются.':
        'Remove the checked items from the list ({0})?\n\nThe files themselves are not deleted from disk.',
    'Куда сохранять бэкапы':
        'Where to save backups',
    'Отметьте в списке хотя бы один существующий файл или папку.':
        'Check at least one existing file or folder in the list.',
    'Укажите полный путь к папке для бэкапов, например D:\\Backups.':
        'Enter the full path to the backup folder, for example D:\\Backups.',
    'Введите имя архива.':
        'Enter an archive name.',
    'Файл «{0}» уже есть в этой папке.\n\nДа — заменить\nНет — сохранить под новым именем\nОтмена — ничего не делать':
        'The file “{0}” already exists in this folder.\n\nYes — replace it\nNo — save under a new name\nCancel — do nothing',
    '✖  Отменить':
        '✖  Cancel',
    'Подготовка…':
        'Preparing…',
    'Не удалось создать архив:\n\n{0}':
        'Could not create the archive:\n\n{0}',
    'Не удалось установить Pillow автоматически.\nУстановите вручную: откройте терминал PyCharm и выполните\n\n    pip install pillow\n\n':
        'Could not install Pillow automatically.\nInstall it manually: open the PyCharm terminal and run\n\n    pip install pillow\n\n',
    'Архивирую: {0}':
        'Archiving: {0}',
    'Убрать отмеченные':
        'Remove checked',
    'Добавить':
        'Add',
    '🛡 В белый список':
        '🛡 To whitelist',
    'Сейчас создаётся бэкап. Прервать его и выйти?\n\nНезаконченный архив будет удалён.':
        'A backup is being created. Stop it and exit?\n\nThe unfinished archive will be deleted.',
    '🧹  Очистка':
        '🧹  Cleanup',
    '⚡  Производительность':
        '⚡  Performance',
    '📦  Программы':
        '📦  Programs',
    '💾  Бэкап':
        '💾  Backup',
    '  •  нужны права администратора':
        '  •  administrator rights required',
    '🛡  Белый список':
        '🛡  Whitelist',
    'Очищаю: {0}…':
        'Cleaning: {0}…',
    'Не удалось запросить права:\n{0}':
        'Could not request rights:\n{0}',
    '🎮  Игровой режим: ВКЛ':
        '🎮  Game mode: ON',
    '🎮  Игровой режим: ВЫКЛ':
        '🎮  Game mode: OFF',
    'Будут применены настройки для максимальной производительности:\n\n• схема питания «Максимальная производительность»;\n• Игровой режим Windows включён, фоновая запись игр отключена;\n• прозрачность, анимации и визуальные эффекты отключены;\n• отключено энергосбережение процессов (нужны права администратора).\n\nПовторное нажатие кнопки вернёт все настройки как были. Включить?':
        'Maximum performance settings will be applied:\n\n• “Ultimate Performance” power plan;\n• Windows Game Mode on, background game recording off;\n• transparency, animations and visual effects off;\n• process power saving off (requires administrator rights).\n\nClicking the button again restores all settings. Turn on?',
    'Применяю настройки…':
        'Applying settings…',
    'Возвращаю прежние настройки…':
        'Restoring previous settings…',
    'Поиск программы…':
        'Search programs…',
    'Удаляю ({0}/{1}): {2}…':
        'Uninstalling ({0}/{1}): {2}…',
    'Обзор':
        'Browse',
    'По умолчанию':
        'Default',
    'Нельзя добавить папку с бэкапами саму в себя:\n':
        'You cannot add the backup folder to itself:\n',
    'Папка для бэкапа':
        'Folder to back up',
    'Будет создан: {0}    •    в имени можно использовать {{date}}, {{time}}, {{pc}}':
        'Will be created: {0}    •    you can use {{date}}, {{time}}, {{pc}} in the name',
    'Введите имя архива':
        'Enter an archive name',
    'Не удалось открыть папку:\n{0}':
        'Could not open the folder:\n{0}',
    'Отменяю…':
        'Cancelling…',
    'Не удалось создать папку:\n{0}\n\n{1}':
        'Could not create the folder:\n{0}\n\n{1}',
    'Папка бэкапов находится внутри временных файлов, которые удаляет вкладка «Очистка».\nБэкапы могут быть стёрты при очистке. Всё равно сохранить сюда?':
        'The backup folder is inside the temporary files that the “Cleanup” tab deletes.\nBackups may be erased during cleanup. Save here anyway?',
    'Бэкап отменён — незаконченный архив удалён':
        'Backup cancelled — the unfinished archive was deleted',
    'Ошибка: {0}':
        'Error: {0}',
    '… и ещё {0}':
        '… and {0} more',
    'Архив создан, но часть файлов и папок ({0}) прочитать не удалось — они заняты другой программой или нет доступа:\n\n':
        'The archive was created, but some files and folders ({0}) could not be read — they are in use by another program or access is denied:\n\n',
    'Pillow установлен. Запустите программу снова.':
        'Pillow is installed. Start the program again.',
    'Файлы и папки из этого списка исключаются из сканирования и очистки. Папка защищает всё содержимое. Скрытые файлы можно добавить, вставив путь в поле ниже или отметив их в окне «Особые файлы».':
        'Files and folders in this list are excluded from scanning and cleanup. A folder protects all of its contents. Hidden files can be added by pasting the path into the field below or by checking them in the “Special files” window.',
    'Путь:':
        'Path:',
    'Папка':
        'Folder',
    'Файл':
        'File',
    'Скрытые, системные, «только чтение» и защищённые файлы в папках очистки. Нажмите на строку, чтобы отметить файл; заголовок столбца сортирует список. Файлы Windows, Program Files и загрузчика сюда не попадают.':
        'Hidden, system, read-only and protected files in the cleanup folders. Click a row to check a file; a column header sorts the list. Files of Windows, Program Files and the boot loader are not listed.',
    'Получать разрешение системы при отказе в доступе':
        'Request system permission when access is denied',
    '🛡  Права администратора':
        '🛡  Administrator rights',
    'ОБЩАЯ СТАТИСТИКА':
        'OVERALL STATISTICS',
    'Освобождает неиспользуемую память пользовательских программ (рабочие наборы). Не затрагиваются: процессы и службы Windows, оболочка Explorer, антивирус, античиты, процессы других сессий и сама программа.':
        'Frees unused memory of user programs (working sets). Not affected: Windows processes and services, the Explorer shell, antivirus, anti-cheat, processes of other sessions and this program itself.',
    'Глубокая очистка: сбросить кэш памяти Windows':
        'Deep cleanup: flush the Windows memory cache',
    'Схема питания «Максимальная производительность», Game Mode Windows, отключение фоновой записи игр, прозрачности и анимаций. Повторное нажатие возвращает все настройки.':
        '“Ultimate Performance” power plan, Windows Game Mode, background game recording, transparency and animations turned off. Clicking again restores all settings.',
    'Установленные программы, игры и приложения':
        'Installed programs, games and apps',
    'Сортировка:':
        'Sort:',
    'Резервная копия файлов и настроек':
        'Backup of files and settings',
    'не найден':
        'not found',
    'На диске свободно {0}, а выбрано {1}.\nАрхив может не поместиться. Продолжить?':
        'Free disk space: {0}, selected: {1}.\nThe archive may not fit. Continue?',
    'Сканирование завершено':
        'Scan complete',
    'Устанавливаю Pillow…\nПодождите, окно закроется само.':
        'Installing Pillow…\nPlease wait, this window will close by itself.',
    'Изменяется владелец файла и выдаются права администраторам':
        'Changes the file owner and grants access to administrators',
    'Удалено файлов: {0}, освобождено {1}.':
        'Files deleted: {0}, freed {1}.',
    '✔ Запущено от администратора':
        '✔ Running as administrator',
    '📁  Файловый менеджер':
        '📁  File manager',
    'О приложении':
        'About',
    'Тема оформления':
        'Theme',
    'Стандартная':
        'Classic',
    'Графит':
        'Graphite',
    'Светлая':
        'Light',
    'Графит и янтарь':
        'Graphite & Amber',
    'Версия {0}':
        'Version {0}',
    'Бесплатная программа для Windows, которая помогает держать компьютер в порядке: освобождает место на диске, ускоряет систему, удаляет ненужные программы и сохраняет важные файлы и настройки в резервную копию.':
        'A free Windows app that helps keep your PC in order: frees up disk space, speeds up the system, removes unneeded programs and backs up important files and settings.',
    'ВОЗМОЖНОСТИ':
        'FEATURES',
    '🧹  Очистка — временные файлы, кэш браузеров, корзина, особые файлы и белый список':
        '🧹  Cleanup — temporary files, browser cache, Recycle Bin, special files and a whitelist',
    '⚡  Производительность — нагрузка CPU, GPU и RAM, очистка памяти и игровой режим':
        '⚡  Performance — CPU, GPU and RAM load, memory cleanup and game mode',
    '📦  Программы — удаление программ, игр и приложений Microsoft Store':
        '📦  Programs — uninstall programs, games and Microsoft Store apps',
    '🚀  Автозагрузка — что запускается вместе с Windows, включение и отключение в один клик':
        '🚀  Startup — what starts with Windows, enable or disable it in one click',
    '💾  Бэкап — архив .zip с файлами и настройками в один клик':
        '💾  Backup — a .zip archive of files and settings in one click',
    'ОБРАТНАЯ СВЯЗЬ':
        'FEEDBACK',
    'Нашли ошибку или есть идея, как сделать программу лучше? Напишите мне — буду рад любому отзыву.':
        'Found a bug or have an idea how to make the app better? Write to me — any feedback is welcome.',
    '📋  Скопировать данные о системе':
        '📋  Copy system info',
    'Скопировано — вставьте в сообщение об ошибке':
        'Copied — paste it into your bug report',
    'Не удалось открыть ссылку:\n{0}':
        'Could not open the link:\n{0}',
    '🛡  Выйти из режима администратора':
        '🛡  Leave administrator mode',
    'Режим администратора':
        'Administrator mode',
    'Программа перезапустится с обычными правами (без администратора). Продолжить?':
        'The program will restart with standard rights (without administrator). Continue?',
    'Сейчас выполняется операция (сканирование, очистка, удаление программ или бэкап).\nДождитесь её окончания.':
        'An operation is in progress (scan, cleanup, uninstall or backup).\nWait for it to finish.',
    'Перезапускаю с обычными правами…':
        'Restarting with standard rights…',
    'Не удалось запустить программу с обычными правами:\n{0}':
        'Could not start the program with standard rights:\n{0}',
    'Новая копия программы не запустилась, поэтому это окно остаётся открытым.\n\nЗапустите программу заново обычным способом (без «Запуск от имени администратора»).':
        'The new copy of the program did not start, so this window stays open.\n\nStart the program again the usual way (without “Run as administrator”).',
    'Стандартные права — часть функций ограничена':
        'Standard rights — some features are limited',
    'Список ожидания; программы могут ненадолго открываться медленнее':
        'Standby list; programs may open a little slower for a short while',
    'Файлы для бэкапа':
        'Files to back up',
    'Готово! Освобождено {0}':
        'Done! Freed {0}',
    '\nНе удалось удалить: {0} (заняты или нет доступа).':
        '\nCould not delete: {0} (in use or access denied).',
    '  (пропущено файлов: {0} — заняты, защищены или в белом списке)':
        '  (files skipped: {0} — in use, protected or whitelisted)',
    'Освобождено ≈ {0}  •  обработано процессов: {1}  •  защищено: {2}':
        'Freed ≈ {0}  •  processes trimmed: {1}  •  protected: {2}',
    '  •  кэш Windows сброшен':
        '  •  Windows cache flushed',
    '  •  кэш Windows сбросить не удалось':
        '  •  could not flush the Windows cache',
    'Не удалось изменить игровой режим':
        'Could not change game mode',
    'Игровой режим включён':
        'Game mode is on',
    'Игровой режим выключен':
        'Game mode is off',
    'Программа':
        'Program',
    'Папка • {0}':
        'Folder • {0}',
    '\n\n✖ — программа не удалена: отмена, ошибка или нужно подтверждение в самой программе (например, в Steam).':
        '\n\n✖ — the program was not removed: cancelled, error, or confirmation is required in the program itself (for example, in Steam).',
    'Удалено: {0} из {1}\n\n':
        'Uninstalled: {0} of {1}\n\n',
    'Язык':
        'Language',
}
