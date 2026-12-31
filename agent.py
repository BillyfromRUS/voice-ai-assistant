from collections import deque
import difflib
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import warnings
import webbrowser
from ddgs import DDGS
import easyocr
import keyboard
import numpy as np
import ollama
import pyautogui
import pygetwindow as gw
import pyperclip
import sounddevice as sd
import torch
from faster_whisper import WhisperModel
from scipy.signal import resample

warnings.filterwarnings("ignore", category=UserWarning)
pyautogui.FAILSAFE = True

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
MEMORY_PATH = os.path.join(BASE_DIR, "memory.json")

def load_agent_config():
    defaults = {
        "voice": "xenia",
        "speed": 1.0,
        "greeting": "Привет! Я готова к работе.",
        "activation_mode": "hybrid",
        "wake_word": "нова",
        "push_to_talk_key": "alt gr",
        "model": "qwen3:8b",
        "custom_apps": {},
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                defaults.update(json.load(f))
        except Exception as e:
            print(f"Ошибка чтения config.json: {e}")
    return defaults

def load_memory() -> list[str]:
    if os.path.exists(MEMORY_PATH):
        try:
            with open(MEMORY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
    return []

def save_memory(notes: list[str]) -> None:
    with open(MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)

CFG = load_agent_config()
VOICE_SPEAKER = CFG["voice"]
SPEECH_SPEED = float(CFG["speed"])
GREETING_TEXT = CFG["greeting"]
ACTIVATION_MODE = CFG["activation_mode"]
WAKE_WORD = CFG["wake_word"].lower().strip()
PUSH_TO_TALK_KEY = CFG["push_to_talk_key"].lower().strip()
MODEL_NAME = CFG["model"]
CUSTOM_APPS = {k.lower().strip(): v for k, v in CFG.get("custom_apps", {}).items() if v}
SAMPLE_RATE = 16000

try:
    default_mic = sd.query_devices(kind="input")["name"]
except Exception:
    default_mic = "Неизвестный микрофон"

print(
    f"Режим: {ACTIVATION_MODE} | Имя: {WAKE_WORD} | Клавиша: {PUSH_TO_TALK_KEY} | Голос: {VOICE_SPEAKER} ({SPEECH_SPEED}x)"
)
print(f"Активный микрофон: {default_mic}")
print("1/4 Загружаю распознавание речи (Whisper)...")
stt_model = WhisperModel("small", device="cpu", compute_type="int8")

print("2/4 Загружаю русский голос (Silero TTS v5)...")
tts_model, _ = torch.hub.load(
    "snakers4/silero-models",
    model="silero_tts",
    language="ru",
    speaker="v5_ru",
)
tts_model.to(torch.device("cpu"))

print("3/4 Загружаю зрение экрана (EasyOCR RU/EN)...")
ocr_reader = easyocr.Reader(["ru", "en"], gpu=False)

def split_text_chunks(text: str, max_len: int = 350) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) + 1 <= max_len:
            current = f"{current} {sent}".strip()
        else:
            if current:
                chunks.append(current)
            while len(sent) > max_len:
                cut = sent.rfind(" ", 0, max_len)
                if cut == -1:
                    cut = max_len
                chunks.append(sent[:cut].strip())
                sent = sent[cut:].strip()
            current = sent
    if current:
        chunks.append(current)
    return chunks

def speak(text: str, listen_after: bool = True) -> bool:
    clean_text = re.sub(r"[*#`•]", "", text).strip()
    if not clean_text:
        return False
    print(f"Агент: {clean_text}")

    for chunk in split_text_chunks(clean_text, max_len=350):
        try:
            audio = tts_model.apply_tts(
                text=chunk, speaker=VOICE_SPEAKER, sample_rate=48000
            )
            audio_np = audio.numpy()

            if SPEECH_SPEED != 1.0 and SPEECH_SPEED > 0:
                new_length = int(len(audio_np) / SPEECH_SPEED)
                audio_np = resample(audio_np, new_length)

            sd.play(audio_np, samplerate=48000)
            sd.wait()
        except Exception as e:
            print(f"[Ошибка озвучки фрагмента]: {e}")

    time.sleep(0.4)
    return listen_after and (ACTIVATION_MODE in ("wake_word", "hybrid", "continuous"))

def is_ptt_pressed() -> bool:
    if PUSH_TO_TALK_KEY in ("alt gr", "right alt"):
        return keyboard.is_pressed("alt gr") or keyboard.is_pressed("right alt")
    return keyboard.is_pressed(PUSH_TO_TALK_KEY)

def record_push_to_talk() -> np.ndarray:
    print("\n[Удерживайте клавишу, чтобы говорить... (Esc — выход)]")
    while not is_ptt_pressed():
        if keyboard.is_pressed("esc"):
            raise SystemExit("Выход по нажатию Esc")
        sd.sleep(50)

    print("Слушаю (по клавише)...")
    chunks = []
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32") as stream:
        while is_ptt_pressed():
            data, _ = stream.read(1024)
            chunks.append(data.copy())

    if not chunks:
        return np.array([], dtype=np.float32)
    return np.concatenate(chunks, axis=0).flatten()

def record_voice_activated(
    threshold: float = 0.004,
    silence_duration: float = 1.2,
    wait_timeout: float | None = None,
) -> tuple[np.ndarray, bool]:
    """Слушает микрофон с пред-буфером (не обрезает начало фразы)."""
    if wait_timeout is not None:
        print(f"\n[Жду вашего ответа ({int(wait_timeout)} сек)...]")
    elif ACTIVATION_MODE == "hybrid":
        print(f"\n[Жду имя «{WAKE_WORD.capitalize()}» или удержание клавиши... (Esc — выход)]")
    elif ACTIVATION_MODE == "wake_word":
        print(f"\n[Жду обращения по имени «{WAKE_WORD.capitalize()}»... (Esc — выход)]")
    else:
        print("\n[Слушаю микрофон... (Esc — выход)]")

    chunk_samples = int(SAMPLE_RATE * 0.1)
    pre_buffer = deque(maxlen=6)
    chunks = []
    speaking = False
    silent_chunks = 0
    max_silent_chunks = int(silence_duration / 0.1)
    start_time = time.time()

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32") as stream:
        while True:
            if keyboard.is_pressed("esc"):
                raise SystemExit("Выход по нажатию Esc")

            if ACTIVATION_MODE == "hybrid" and is_ptt_pressed():
                print("Слушаю (по клавише)...")
                key_chunks = []
                while is_ptt_pressed():
                    data, _ = stream.read(chunk_samples)
                    key_chunks.append(data.copy())
                if not key_chunks:
                    return np.array([], dtype=np.float32), True
                return np.concatenate(key_chunks, axis=0).flatten(), True

            if not speaking and wait_timeout is not None and (time.time() - start_time) > wait_timeout:
                print("[Окно диалога закрыто, жду позывной]")
                return np.array([], dtype=np.float32), False

            data, _ = stream.read(chunk_samples)
            rms = float(np.sqrt(np.mean(data ** 2)))

            if rms > threshold:
                if not speaking:
                    speaking = True
                    print("Слышу речь...")
                    chunks.extend(pre_buffer)
                silent_chunks = 0
                chunks.append(data.copy())
            elif speaking:
                chunks.append(data.copy())
                silent_chunks += 1
                if silent_chunks >= max_silent_chunks:
                    break
            else:
                pre_buffer.append(data.copy())

    if not chunks:
        return np.array([], dtype=np.float32), False
    return np.concatenate(chunks, axis=0).flatten(), False

# --- Инструменты управления компьютером, памятью и интернетом ---

def remember_fact(fact: str) -> str:
    """Сохраняет пожелание, правило или факт о пользователе в постоянную память на будущее."""
    notes = load_memory()
    clean_fact = fact.strip()
    if clean_fact and clean_fact not in notes:
        notes.append(clean_fact)
        save_memory(notes)
    return f"Запомнила в постоянную память: {clean_fact}"

def forget_fact(keyword: str) -> str:
    """Удаляет из постоянной памяти запись, содержащую указанное ключевое слово."""
    notes = load_memory()
    new_notes = [n for n in notes if keyword.lower() not in n.lower()]
    if len(new_notes) == len(notes):
        return f"Запись со словом «{keyword}» в памяти не найдена."
    save_memory(new_notes)
    return f"Удалила записи со словом «{keyword}»."

def web_search(query: str) -> str:
    """Ищет актуальную информацию, новости, курсы валют, факты и ответы на вопросы в интернете."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, region="ru-ru", max_results=3))
        if not results:
            return "По этому запросу в интернете ничего не найдено."
        snippets = [f"{r['title']}: {r['body']}" for r in results]
        return "\n".join(snippets)
    except Exception as e:
        return f"Ошибка поиска в интернете: {e}"

def media_control(action: str, steps: int = 5) -> str:
    """Управляет громкостью звука и воспроизведением медиа на компьютере.
    action: 'volume_up' (погромче), 'volume_down' (потише), 'mute' (выключить или включить звук),
    'play_pause' (пауза или продолжить), 'next' (следующий трек), 'prev' (предыдущий трек).
    steps: количество шагов изменения громкости (по умолчанию 5, это примерно 10 процентов)."""
    act = action.lower().strip()
    count = max(1, min(int(steps), 25))
    if act == "volume_up":
        for _ in range(count):
            pyautogui.press("volumeup")
        return f"Увеличил громкость на {count * 2} процентов"
    elif act == "volume_down":
        for _ in range(count):
            pyautogui.press("volumedown")
        return f"Уменьшил громкость на {count * 2} процентов"
    elif act == "mute":
        pyautogui.press("volumemute")
        return "Переключил беззвучный режим"
    elif act == "play_pause":
        pyautogui.press("playpause")
        return "Нажал паузу или воспроизведение"
    elif act == "next":
        pyautogui.press("nexttrack")
        return "Переключил на следующий трек"
    elif act == "prev":
        pyautogui.press("prevtrack")
        return "Переключил на предыдущий трек"
    return "Неизвестная медиа-команда"

def get_current_location() -> str:
    """Определяет текущий город и регион пользователя по IP-адресу."""
    try:
        url = "http://ip-api." + "com" + "/json/?lang=ru"
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return f"Вы находитесь в городе {data.get('city', 'неизвестно')}, регион: {data.get('regionName', '')}."
    except Exception as e:
        return f"Не удалось определить местоположение: {e}"

def get_weather(city: str = "", days: int = 1) -> str:
    """Возвращает текущую погоду и прогноз на несколько дней (от 1 до 16) в указанном городе.
    Для погоды на сегодня передавай days=1, на неделю — days=7, на две недели или месяц — days=14."""
    target_city = city.strip()
    if not target_city:
        return "Ошибка: не указан город. Сначала вызови get_current_location, чтобы узнать город пользователя."
    try:
        geo_query = urllib.parse.urlencode({"name": target_city, "count": 1, "language": "ru", "format": "json"})
        geo_url = "https://geocoding-api." + "open-meteo.com" + "/v1/search?" + geo_query
        with urllib.request.urlopen(geo_url, timeout=6) as resp:
            geo_data = json.loads(resp.read().decode("utf-8"))

        results = geo_data.get("results")
        if not results:
            return f"Город {target_city} не найден."

        lat = results[0]["latitude"]
        lon = results[0]["longitude"]
        found_name = results[0].get("name", target_city)

        req_days = min(max(1, int(days)), 16)
        w_query = urllib.parse.urlencode({
            "latitude": lat,
            "longitude": lon,
            "current_weather": "true",
            "daily": "temperature_2m_max,temperature_2m_min",
            "timezone": "auto",
            "forecast_days": req_days,
        })
        w_url = "https://api." + "open-meteo.com" + "/v1/forecast?" + w_query
        with urllib.request.urlopen(w_url, timeout=6) as resp:
            w_data = json.loads(resp.read().decode("utf-8"))

        cw = w_data["current_weather"]
        temp = cw["temperature"]
        wind = cw["windspeed"]
        sign = "плюс " if temp > 0 else ("минус " if temp < 0 else "")
        res = f"В городе {found_name} сейчас {sign}{abs(temp)} градусов, ветер {wind} километров в час."

        if req_days > 1 and "daily" in w_data:
            daily = w_data["daily"]
            forecast_parts = []
            for d, t_max, t_min in zip(daily["time"], daily["temperature_2m_max"], daily["temperature_2m_min"]):
                forecast_parts.append(f"{d}: днём {t_max}, ночью {t_min}")
            res += f" Прогноз на {req_days} дней: " + "; ".join(forecast_parts) + "."
        return res
    except Exception as e:
        return f"Не удалось получить погоду: {e}"

def _ocr_fast():
    screenshot = pyautogui.screenshot()
    w, h = screenshot.size
    small_img = screenshot.resize((w // 2, h // 2))
    return ocr_reader.readtext(np.array(small_img))

def read_screen_text() -> str:
    """Сканирует текущий экран, возвращает заголовок активного окна и видимый текст."""
    print("[Сканирую весь экран]...")
    active_win = gw.getActiveWindow()
    win_title = active_win.title if active_win else "Неизвестное окно"

    results = _ocr_fast()
    lines = []
    for _, detected_text, prob in results:
        if prob >= 0.35 and len(detected_text.strip()) > 1:
            lines.append(detected_text.strip())

    screen_dump = " | ".join(lines[:70])
    return f"Активное окно: {win_title}. Текст на экране: {screen_dump}"

def click_text_on_screen(target_text: str, clicks: int = 1) -> str:
    """Ищет указанный текст или начало заголовка на экране и кликает по центру найденного элемента."""
    print(f"[Поиск на экране]: «{target_text}»...")
    results = _ocr_fast()

    query = target_text.strip().lower()
    query_words = [w for w in re.findall(r"\w+", query) if len(w) >= 2]
    short_prefix = " ".join(query_words[:3])

    exact_match = None
    partial_match = None
    prefix_match = None

    for bbox, detected_text, prob in results:
        if prob < 0.25:
            continue
        text_low = detected_text.strip().lower()
        if text_low == query:
            exact_match = (bbox, detected_text)
            break
        if (query in text_low or (len(text_low) >= 6 and text_low in query)) and partial_match is None:
            partial_match = (bbox, detected_text)
        if short_prefix and short_prefix in text_low and prefix_match is None:
            prefix_match = (bbox, detected_text)

    match = exact_match or partial_match or prefix_match
    if not match:
        return f"Текст «{target_text}» на экране не найден."

    bbox, found_label = match
    xs = [pt[0] for pt in bbox]
    ys = [pt[1] for pt in bbox]
    cx, cy = int(sum(xs) / 4) * 2, int(sum(ys) / 4) * 2

    pyautogui.moveTo(cx, cy, duration=0.25)
    pyautogui.click(cx, cy, clicks=clicks)
    time.sleep(0.2)
    return f"Нажал на «{found_label}» в координатах ({cx}, {cy})"

def focus_window(title_part: str) -> str:
    """Выводит открытое окно на передний план."""
    all_windows = [w for w in gw.getAllWindows() if w.title.strip()]
    matches = [w for w in all_windows if title_part.lower() in w.title.lower()]
    if title_part.lower() in ("notepad", "блокнот"):
        matches = [w for w in matches if "notepad++" not in w.title.lower()]

    if not matches:
        available = ", ".join(w.title for w in all_windows[:10])
        return f"Окно «{title_part}» не найдено. Сейчас открыты окна: {available}"

    win = matches[0]
    try:
        if win.isMinimized:
            win.restore()
        pyautogui.press("alt")
        win.activate()
        time.sleep(0.25)
        pyautogui.click(win.left + win.width // 2, win.top + win.height // 2)
        time.sleep(0.2)
    except Exception as e:
        return f"Не удалось активировать окно: {e}"
    return f"Активировал окно «{win.title}»"

def search_youtube(query: str) -> str:
    """Открывает страницу поиска видео или музыки на YouTube по заданному запросу."""
    params = urllib.parse.urlencode({"search_query": query})
    url = "https://" + "youtube.com" + "/results?" + params
    webbrowser.open(url)
    time.sleep(3.0)
    return f"Открыл страницу поиска YouTube по запросу: {query}"

def open_url(url: str) -> str:
    """Открывает произвольный сайт по ссылке в браузере по умолчанию."""
    if not url.startswith("http"):
        url = "https://" + url
    webbrowser.open(url)
    time.sleep(2.0)
    return f"Открыл сайт {url}"

def open_windows_settings(section: str = "sound") -> str:
    """Открывает системные параметры Windows. Доступные разделы (section):
    'sound' (звук и микрофон), 'privacy-microphone' (доступ к микрофону),
    'bluetooth' (устройства и блютуз), 'network' (сеть и интернет),
    'display' (экран), 'apps' (приложения), 'windowsupdate' (обновления)."""
    uri = f"ms-settings:{section.strip()}"
    os.startfile(uri)
    time.sleep(2.0)
    return f"Открыл настройки Windows ({uri})"

def open_app(app_name: str) -> str:
    """Запускает программу на Windows или открывает популярный сайт."""
    key = app_name.lower().strip()

    if key in CUSTOM_APPS:
        exe_path = CUSTOM_APPS[key]
        os.startfile(exe_path)
        time.sleep(2.5)
        return f"Запустил пользовательскую программу {app_name}"

    web_shortcuts = {
        "youtube": "https://youtube.com",
        "ютуб": "https://youtube.com",
        "яндекс": "https://ya.ru",
        "yandex": "https://ya.ru",
        "google": "https://google.com",
        "гугл": "https://google.com",
        "вк": "https://vk.com",
        "vk": "https://vk.com",
    }
    if key in web_shortcuts:
        return open_url(web_shortcuts[key])

    apps = {
        "браузер": ("start chrome", "Chrome"),
        "chrome": ("start chrome", "Chrome"),
        "excel": ("start excel", "Excel"),
        "эксель": ("start excel", "Excel"),
        "аксель": ("start excel", "Excel"),
        "иксель": ("start excel", "Excel"),
        "xl": ("start excel", "Excel"),
        "vs code": ("code", "Visual Studio Code"),
        "vscode": ("code", "Visual Studio Code"),
        "блокнот": ("notepad", "Блокнот"),
        "notepad": ("notepad", "Блокнот"),
        "калькулятор": ("calc", "Калькулятор"),
        "проводник": ("explorer", "Проводник"),
        "терминал": ("start cmd", "cmd"),
    }
    if key in apps:
        cmd, win_title = apps[key]
    else:
        cmd, win_title = f"start {app_name}", app_name

    subprocess.Popen(cmd, shell=True)
    time.sleep(2.5)
    focus_window(win_title)
    return f"Запустил и активировал {app_name}"

def mouse_action(action: str, x: int = 0, y: int = 0, clicks: int = 1) -> str:
    if action == "move":
        pyautogui.moveTo(x, y, duration=0.25)
        return f"Переместил курсор в ({x}, {y})"
    elif action == "click":
        if x > 0 or y > 0:
            pyautogui.click(x, y, clicks=clicks)
        else:
            pyautogui.click(clicks=clicks)
        return "Выполнил клик мышью"
    elif action == "double_click":
        pyautogui.doubleClick()
        return "Выполнил двойной клик"
    elif action == "right_click":
        pyautogui.rightClick()
        return "Нажал правую кнопку мыши"
    elif action == "scroll_down":
        pyautogui.scroll(-500)
        return "Прокрутил страницу вниз"
    elif action == "scroll_up":
        pyautogui.scroll(500)
        return "Прокрутил страницу вверх"
    return "Неизвестное действие мыши"

def keyboard_action(action: str, value: str, press_enter: bool = False) -> str:
    if action == "type":
        pyperclip.copy(value)
        time.sleep(0.1)
        keyboard.send("ctrl+v")
        if press_enter:
            time.sleep(0.1)
            keyboard.send("enter")
        return f"Ввёл текст: {value}"
    elif action == "hotkey":
        keyboard.send(value.lower().replace(" ", ""))
        time.sleep(0.2)
        return f"Нажал клавиши: {value}"
    return "Неизвестное действие клавиатуры"

TOOLS = [
    remember_fact,
    forget_fact,
    web_search,
    media_control,
    get_weather,
    get_current_location,
    search_youtube,
    read_screen_text,
    click_text_on_screen,
    focus_window,
    open_url,
    open_app,
    open_windows_settings,
    mouse_action,
    keyboard_action,
]
TOOL_MAP = {fn.__name__: fn for fn in TOOLS}

def build_system_prompt() -> str:
    """Динамически собирает системный промпт с актуальными пожеланиями из memory.json на лету."""
    notes = load_memory()
    saved_notes = "\n- ".join(notes) if notes else "пока пусто"
    custom_names = ", ".join(CUSTOM_APPS.keys()) if CUSTOM_APPS else "нет"
    return (
        "Ты голосовой ИИ-ассистент Нова на Windows со зрением экрана. Отвечай разговорным русским языком, "
        "без нумерованных списков, звёздочек и спецсимволов (твой ответ озвучивается вслух). "
        "Для обычных команд и вопросов отвечай очень кратко (1-2 предложения), но если просят рассказать сказку, историю или подробно что-то объяснить — рассказывай развёрнуто и до конца. "
        "НИКОГДА не используй в ответах сокращения и символы вроде 'км/ч', '°C', '+', '%', 'м/с' — всегда пиши их словами полностью ('километров в час', 'градусов Цельсия', 'плюс', 'процентов'). "
        "НИКОГДА не выдумывай отговорки про 'политические причины', 'международные нормы' или 'политику безопасности' — если какой-то инструмент не сработал, честно скажи, что сайт не ответил. "
        "ВАЖНО: Никогда не говори 'попробую', 'сейчас сделаю' или 'ищу', если ты в этом же ответе НЕ вызвала нужный инструмент! "
        "Выполняй все шаги задачи сама до конца с помощью инструментов, не проси пользователя нажимать клавиши вручную. "
        f"Пользовательские программы, доступные для запуска через open_app: {custom_names}. "
        "Если пользователь просит запомнить правило, пожелание или факт на будущее — вызови remember_fact(fact='...'). Если просит забыть — forget_fact(keyword='...'). "
        "Для управления громкостью (погромче, потише, выключить звук) и плеером (пауза, следующий трек) вызывай media_control. "
        "Для актуальных новостей, курсов валют, расписаний и любых вопросов из интернета вызывай web_search. "
        "Для погоды: если город не указан — сначала вызови get_current_location(), затем get_weather(city=..., days=...). "
        "Для погоды на сегодня передавай days=1, на неделю — days=7. Если пользователь просит погоду на месяц — вызови get_weather с days=14, озвучь тенденцию на ближайшие две недели и поясни, что точный прогноз доступен максимум на 14 дней. "
        "Для открытия настроек Windows (звук, микрофон, блютуз, экран, сеть) всегда вызывай open_windows_settings, а не keyboard_action. "
        "Если пользователь просит найти И ВКЛЮЧИТЬ (запустить) видео, клип или музыку на YouTube — действуй строго по шагам: "
        "1) вызови search_youtube(query='...'); "
        "2) вызови read_screen_text(), чтобы увидеть названия роликов на экране; "
        "3) вызови click_text_on_screen(target_text='...') с коротким точным фрагментом названия из прочитанного текста (например, первые 2-3 слова названия клипа, без скобок). "
        "Если пользователь просит просто найти или показать список — достаточно шага 1 (search_youtube). "
        "Если программа уже открыта — вызови focus_window. "
        "В Excel клик по 'A1' или 'B1' выделяет поле адреса — после него обязательно нажми 'enter', чтобы перейти в саму ячейку. "
        "Любую формулу в Excel всегда начинай со знака '=' и не ставь '=' в конце (например, '=2+2', а не '2+2='). "
        "Учитывай ошибки распознавания речи: 'XL', 'аксель', 'трой XL' означают excel.\n"
        f"СОХРАНЁННЫЕ ПОЖЕЛАНИЯ И ПРАВИЛА ПОЛЬЗОВАТЕЛЯ (всегда учитывай их в ответах):\n- {saved_notes}"
    )

messages = [{"role": "system", "content": build_system_prompt()}]

CHAT_OPTIONS = {
    "repeat_penalty": 1.18,
    "num_predict": 650,
}

print("4/4 Готово! Агент со зрением экрана запущен.")
awaiting_reply = speak(GREETING_TEXT, listen_after=True)

NOVA_ALIASES = {
    "нова",
    "нового",
    "ново",
    "новы",
    "нову",
    "нове",
    "новой",
    "новое",
    "новые",
    "новай",
    "ноба",
    "nova",
}

def strip_wake_word(text: str) -> tuple[bool, str]:
    words = re.findall(r"\w+", text.lower())
    matched_word = None
    for w in words[:3]:
        if WAKE_WORD == "нова" and w in NOVA_ALIASES:
            matched_word = w
            break
        ratio = difflib.SequenceMatcher(None, WAKE_WORD, w).ratio()
        if WAKE_WORD in w or (len(w) >= 4 and w in WAKE_WORD) or ratio >= 0.72:
            matched_word = w
            break

    if not matched_word:
        return False, text

    cleaned = re.sub(
        rf"^.*?\b{re.escape(matched_word)}\b[,.\s!?]*",
        "",
        text,
        count=1,
        flags=re.IGNORECASE,
    ).strip()
    return True, cleaned

while True:
    used_hotkey = False

    if awaiting_reply:
        audio_data, used_hotkey = record_voice_activated(wait_timeout=8.0)
        if len(audio_data) < SAMPLE_RATE * 0.4:
            awaiting_reply = False
            continue
    elif ACTIVATION_MODE == "push_to_talk":
        audio_data = record_push_to_talk()
        used_hotkey = True
    else:
        audio_data, used_hotkey = record_voice_activated()

    max_volume = float(np.max(np.abs(audio_data))) if len(audio_data) > 0 else 0.0
    if len(audio_data) < SAMPLE_RATE * 0.5 or max_volume < 0.005:
        awaiting_reply = False
        continue

    segments, _ = stt_model.transcribe(
        audio_data,
        language="ru",
        initial_prompt=f"{WAKE_WORD.capitalize()}, кто ты, что ты умеешь, сделай погромче, какая погода на неделю, запомни.",
        vad_filter=True,
        condition_on_previous_text=False,
    )

    user_text = " ".join(seg.text for seg in segments).strip()
    if not user_text:
        awaiting_reply = False
        continue

    need_wake_check = (ACTIVATION_MODE in ("wake_word", "hybrid")) and not awaiting_reply and not used_hotkey
    found_wake, cleaned_text = strip_wake_word(user_text)

    if need_wake_check:
        if not found_wake:
            print(f"[Фоновая речь без имени]: {user_text}")
            continue
        user_text = cleaned_text
        if not user_text:
            awaiting_reply = speak("Да, слушаю?", listen_after=True)
            continue
    elif found_wake:
        user_text = cleaned_text
        if not user_text:
            awaiting_reply = speak("Да, слушаю?", listen_after=True)
            continue

    awaiting_reply = False
    print(f"Вы: {user_text}")

    # Обновляем системный промпт на лету (подхватывает любые изменения из memory.json без перезапуска)
    messages[0]["content"] = build_system_prompt()
    messages.append({"role": "user", "content": user_text})

    response = ollama.chat(
        model=MODEL_NAME,
        messages=messages,
        tools=TOOLS,
        think=False,
        options=CHAT_OPTIONS,
    )
    messages.append(response.message)

    steps = 0
    while response.message.tool_calls and steps < 5:
        steps += 1
        for tool_call in response.message.tool_calls:
            fn_name = tool_call.function.name
            fn_args = tool_call.function.arguments
            print(f"[Действие {steps}]: {fn_name}({fn_args})")
            try:
                result = TOOL_MAP[fn_name](**fn_args)
            except Exception as e:
                result = f"Ошибка выполнения: {e}"

            messages.append(
                {
                    "role": "tool",
                    "content": str(result),
                    "tool_name": fn_name,
                }
            )

        # Обновляем промпт снова на случай, если только что сработал remember_fact или forget_fact
        messages[0]["content"] = build_system_prompt()
        response = ollama.chat(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            think=False,
            options=CHAT_OPTIONS,
        )
        messages.append(response.message)

    awaiting_reply = speak(response.message.content, listen_after=True)
