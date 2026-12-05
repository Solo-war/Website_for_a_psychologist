# Таблицы Шульте — MVP (срез UC-01–UC-04)

Первый сквозной срез MVP веб-приложения для проведения тестирования по методике «Таблицы Шульте» (сценарии UC-01–UC-04).

## Стек

- **Frontend:** JavaScript + Vue 3 + Vite (`Psyhology/`), раздаётся через Nginx с проксированием `/api`
- **Backend:** Python + FastAPI (`backend/`)
- **Database:** PostgreSQL 16 (с постоянным Docker-томом `postgres_data`)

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

Полный сброс базы данных (удаление тома `postgres_data`):

```bash
docker compose down -v
```

## Документация

- Общий контракт API и модель данных: [`docs/mvp-contract.md`](docs/mvp-contract.md)
- Конфигурация фронтенда: [`Psyhology/README.md`](Psyhology/README.md)
- Миграции базы данных: управляются через `Alembic` (`backend/alembic/`), автоматически применяются при старте контейнера `backend` (`alembic upgrade head`)

> **Обновление существующей БД (созданной до внедрения Alembic):** если в томе `postgres_data` уже есть таблицы, но отсутствует `alembic_version`, выполните либо полный сброс (`docker compose down -v && docker compose up --build -d`), либо зафиксируйте базовую схему перед обновлением:
> ```bash
> docker compose up -d db
> docker compose run --rm --no-deps backend alembic stamp 0001_initial_schema
> docker compose up --build -d
> ```
> Не используйте `alembic stamp head` на старой схеме — это пропустит миграцию `0002_add_aborted_at_table_number`.

## Проверка и подготовка к демонстрации

Сброс базы в чистое состояние перед показом (удаляет том `postgres_data` и пересоздаёт демонстрационного испытуемого):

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

Запуск сквозной приёмочной проверки браузером (`Playwright`, для чистой БД с проверкой «История пуста»):

```bash
E2E_EXPECT_EMPTY_HISTORY=1 .venv/bin/python -m unittest discover -s tests/e2e -p "test_*.py" -v
```

