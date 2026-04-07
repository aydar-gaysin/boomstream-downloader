# boomstream.com video downloader

The script downloads videos from boomstream.com streaming service.

## Encryption algorithm description

The service stores video chunks encrypted using HLS AES-128 algorithm. In order to decrypt
them AES initialization vector and 128-bit key are required. Initialization vector is encrypted
in the first part of `#EXT-X-MEDIA-READY` variable which is contained in m3u8 playlist using a
simple XOR operation. The key is supposed to be recevied via HTTP using a URL that starts with
`https://play.boomstream.com/api/process/` and contains a long hex key that can be computed
using session token and the second part of `#EXT-X-MEDIA-READY`.

## Quick Start (EN)

### What Boomstream data you need before running

1. **Playback page URL** (required)  
   Example: `https://play.boomstream.com/<code>?display_playlist=1&id_recovery=...`  
   Do not use `chunklist.m3u8` as `--url`; the script expects an HTML playback page.

2. **Authorized browser session** (usually required)  
   If stream is protected, you need session cookies from browser, otherwise you may get 403 for `[KEY]` or chunk URLs.

3. **Optional: resolution**  
   Use `--resolution` if you do not want the highest available stream.

### Where to get these data (Firefox)

1. Open the working Boomstream playback page where video actually plays.
2. Open DevTools -> Network.
3. Verify:
   - playback page returns 200,
   - `api/process/...` returns 200,
   - `chunklist.m3u8` returns 200.
4. Export cookies for `play.boomstream.com` into `cookies.txt` (Netscape format) and put file into project root.

### Setup and run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

.venv/bin/python boomstream.py \
  --url "https://play.boomstream.com/******?display_playlist=1&id_recovery=***-***-***" \
  --cookies-file "cookies.txt" \
  --referer "https://play.boomstream.com/"
```

Runtime artifacts are stored in `.boomstream-runs/<timestamp>/` during execution.  
After successful completion they are removed automatically; only final `.mp4` remains.

### Other useful options

```bash
# force specific quality
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --resolution "1280x720"

# pass raw Cookie header instead of file
.venv/bin/python boomstream.py --url "..." --cookie "name=value; name2=value2"

# increase retries for unstable CDN/network
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --http-retries 12 --http-timeout 45

# keep runtime files for debugging (disabled by default)
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --keep-artifacts

# custom runtime artifacts location
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --runtime-dir ".tmp/boomstream"

# save final MP4 into a separate folder
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --output-dir "./downloads"
```

---

## Быстрый старт (RU)

### Какие данные Boomstream нужны до запуска

1. **Ссылка на страницу плеера** (обязательно)  
   Пример: `https://play.boomstream.com/<code>?display_playlist=1&id_recovery=...`  
   `chunklist.m3u8` не подходит для `--url`: скрипт сначала читает HTML страницы плеера.

2. **Авторизованная сессия браузера** (обычно обязательно)  
   Для защищенного контента нужны cookies, иначе будет 403 на `[KEY]` или на `.ts` чанках.

3. **Опционально: нужное качество**  
   Через `--resolution`, если не хотите максимальное.

### Где взять эти данные (Firefox)

1. Откройте рабочую страницу Boomstream, где видео реально воспроизводится.
2. Откройте DevTools -> Network.
3. Проверьте, что:
   - страница плеера отвечает 200,
   - `api/process/...` отвечает 200,
   - `chunklist.m3u8` отвечает 200.
4. Экспортируйте cookies для `play.boomstream.com` в `cookies.txt` (формат Netscape) и положите файл в корень проекта.

### Установка и запуск

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

.venv/bin/python boomstream.py \
  --url "https://play.boomstream.com/******?display_playlist=1&id_recovery=***-***-***" \
  --cookies-file "cookies.txt" \
  --referer "https://play.boomstream.com/"
```

Во время работы артефакты складываются в `.boomstream-runs/<timestamp>/`.  
После успешного завершения они удаляются автоматически; пользователю остается только `.mp4`.

### Полезные опции

```bash
# выбрать фиксированное качество
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --resolution "1280x720"

# передать сырые cookies строкой
.venv/bin/python boomstream.py --url "..." --cookie "name=value; name2=value2"

# увеличить повторы при нестабильном CDN/сети
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --http-retries 12 --http-timeout 45

# оставить временные файлы для отладки (по умолчанию выключено)
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --keep-artifacts

# своя папка для временных артефактов
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --runtime-dir ".tmp/boomstream"

# сохранить итоговый MP4 в отдельную папку
.venv/bin/python boomstream.py --url "..." --cookies-file "cookies.txt" --output-dir "./downloads"
```

## Requirements

* openssl
* python-requests
* lxml
* ffmpeg (for ts -> mp4 muxing)