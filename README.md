# Таблицы Шульте — MVP (срез UC-01–UC-04)

Первый сквозной срез MVP веб-приложения для проведения тестирования по методике «Таблицы Шульте» (сценарии UC-01–UC-04).

## Стек

- **Frontend:** JavaScript + Vue 3 + Vite (`Psyhology/`), раздаётся через Nginx с проксированием `/api`
- **Backend:** Python + FastAPI (`backend/`)
- **Database:** PostgreSQL 16 (с постоянным именованным Docker-томом `schulte_postgres_data`)

## Запуск приложения

Запуск с чистой базой и сборкой всех сервисов:

```bash
docker compose up --build
```

Для фонового запуска:

```bash
docker compose up --build -d
```

## Адреса после запуска

- **Веб-приложение (Frontend):** http://localhost:5173
- **API-сервер (Backend):** http://localhost:8000/api/health
- **Документация OpenAPI (Swagger):** http://localhost:8000/docs

## Остановка и проверка сохранности данных

Остановка контейнеров с сохранением базы данных:

```bash
docker compose down
```

Повторный запуск без пересоздания данных:

```bash
docker compose up -d
```

Полный сброс базы данных (удаление тома `schulte_postgres_data`):

```bash
docker compose down -v
```

## Первый вход и учётные записи

При первом запуске на чистой базе автоматически создаётся учётная запись администратора-психолога (демонстрационный испытуемый без пароля больше не создаётся):

- **Логин по умолчанию:** `admin`
- **Пароль по умолчанию:** `admin123` (переопределяется через `ADMIN_USERNAME` и `ADMIN_PASSWORD` в `.env` / `docker-compose.yml`)

После входа под администратором создайте учётные записи пациентов (логин и пароль) во вкладке **«Пациенты»**.

Дополнительные переменные окружения сервиса `backend`:
- `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_DISPLAY_NAME` — учётные данные администратора.
- `COOKIE_SECURE` — `false` для локального HTTP (`http://localhost:5173`), `true` для HTTPS.
- `SESSION_TTL_HOURS` — время жизни сессии в часах (по умолчанию `720` — 30 дней).

## Документация

- Базовый контракт MVP (UC-01–UC-04): [`docs/mvp-contract.md`](docs/mvp-contract.md)
- Конфигурация фронтенда: [`Psyhology/README.md`](Psyhology/README.md)
- Миграции базы данных: управляются через `Alembic` (`backend/alembic/`), автоматически применяются при старте контейнера `backend` (`alembic upgrade head`)

> **Обновление существующей БД (созданной до внедрения Alembic):** если в томе `schulte_postgres_data` уже есть таблицы, но отсутствует `alembic_version`, выполните либо полный сброс (`docker compose down -v && docker compose up --build -d`), либо зафиксируйте базовую схему перед обновлением:
> ```bash
> docker compose up -d db
> docker compose run --rm --no-deps backend alembic stamp 0001_initial_schema
> docker compose up --build -d
> ```
> Не используйте `alembic stamp head` на старой схеме — это пропустит миграции `0002` и `0003`.

## Проверка

Сброс базы в чистое состояние (удаляет том `schulte_postgres_data` и пересоздаёт администратора):

```bash
docker compose down -v && docker compose up --build -d
```

Запуск API-тестов бэкенда (`pytest` внутри контейнера):

```bash
docker compose exec -T backend pytest -v
```

Запуск юнит- и компонентных тестов фронтенда (`Vitest`, требуется Node.js `>=22.18` согласно `Psyhology/package.json`):

```bash
npm --prefix Psyhology test
```

Запуск сквозной приёмочной проверки браузером (`Playwright`):

```bash
.venv/bin/python -m unittest discover -s tests/e2e -p "test_*.py" -v
```

