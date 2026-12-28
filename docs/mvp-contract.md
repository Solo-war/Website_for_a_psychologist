# Контракт MVP приложения «Таблицы Шульте» (срез UC-01–UC-04)

Документ фиксирует единый контракт для фронтенда (`Psyhology/`), бэкенда (`backend/`) и базы данных (`db`) первого сквозного среза MVP на основе `Schulte_Use_Cases.md`.

> **Актуализация (этап авторизации и кабинета психолога):** модель пользователей/сессий, удаление анонимного `demo-subject`, привязка UC-01–UC-04 к авторизованному пациенту и маршруты UC-06/UC-08/UC-09 зафиксированы.
> **Актуализация (индексы ЭР/ВР/ПУ и сводка психолога):** классический расчёт `ЭР`, `ВР`, `ПУ` и сводка `GET /api/admin/protocols/summary` зафиксированы.

---

## 1. Граница среза и правила методики

- Реализованы UC-01–UC-04, авторизация и кабинет психолога (UC-06, UC-08, UC-09), включая сводку результатов, сравнение двух протоколов пациента (UC-07, фронтенд-режим в истории), вкладку «Справка» (`HelpView.vue` для пациента), а также выгрузка PDF-отчётов по протоколам (UC-11).
- UC-05 и UC-10 остаются для следующих этапов.
- Стандартный тест состоит из **5 таблиц 5 × 5** с числами от `1` до `25`.
- Время измеряется отдельно для каждой таблицы (в миллисекундах, `duration_ms >= 0`).
- Ошибочное нажатие увеличивает счётчик ошибок текущей таблицы (`errors_count += 1`), таймер продолжает идти, система продолжает ожидать то же целевое число.
- Прервать тест (UC-01, А2) можно **после показа очередной таблицы до первого нажатия на любое число в ней**. После первого нажатия на число в текущей таблице кнопка прерывания блокируется до перехода к следующей таблице.
- Клиент измеряет время и фиксирует нажатия. Сервер проверяет принадлежность сеанса пациенту, статус, последовательность таблиц и диапазон измерений (каждое значение и итоговая сумма от 0 до 2 147 483 647).
- **Индексы ЭР, ВР и ПУ:** рассчитываются автоматически для завершённых сеансов из 5 таблиц при `total_duration_ms > 0` (времена $t_1 \dots t_5$ в секундах): `ЭР = round((t1+t2+t3+t4+t5)/5, 2)`, `ВР = round(t1 / ЭР_raw, 2)`, `ПУ = round(t4 / ЭР_raw, 2)` (`indices.available = true`). Для неполных/прерванных сеансов и при нулевом общем времени `indices.available = false`.

---

## 2. Состояния тестового сеанса

| Код статуса | Отображаемое название | Как возникает | Доступные действия |
|---|---|---|---|
| `in_progress` | В процессе | Создан сеанс при старте теста (`POST /api/sessions`). | Фиксация завершённой таблицы (`POST /api/sessions/{session_code}/tables`), прерывание до первого нажатия в текущей таблице (`POST /api/sessions/{session_code}/abort`). |
| `completed` | Завершён | Зафиксирована 5-я таблица (`table_number = 5`). | Автоматически сохраняется в историю (`saved_protocols`) в той же транзакции. Доступен просмотр результата в UC-02 и истории в UC-04. |
| `aborted` | Прерван | Сеанс прерван пользователем кнопкой «Прервать тест». | Автоматически сохраняется в историю (`saved_protocols`) в той же транзакции с доступными измерениями (0–4 завершённых таблиц). Брошенные `in_progress` сеансы в историю не попадают. |

**Правило автосохранения в историю:**
- Переход в статус `completed` (фиксация 5-й таблицы) и явное прерывание (`aborted`) **автоматически** создают запись в `saved_protocols` в той же транзакции БД.
- Ручная кнопка «Сохранить» для пациента отсутствует. Эндпоинт `POST /api/protocols` сохранён для идемпотентной обратной совместимости (`completed` и `aborted`, для `in_progress` возвращает `409 SESSION_NOT_COMPLETED`).

---

## 3. Модель данных PostgreSQL

### 3.1. `subjects` — испытуемые
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `SERIAL` | `PRIMARY KEY` | Стабильный внутренний идентификатор испытуемого |
| `subject_code` | `VARCHAR(64)` | `UNIQUE NOT NULL` | Внешний код пациента (`SUBJ-<uuid4_short>`) |
| `display_name` | `VARCHAR(255)` | `NOT NULL` | Отображаемое имя |
| `user_id` | `INTEGER` | `UNIQUE REFERENCES users(id) ON DELETE SET NULL` | Учётная запись пациента, у исторических записей может быть NULL |
| `is_demo` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Признак демонстрационного испытуемого |
| `is_archived` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Признак архивации |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Дата создания |

### 3.2. `test_sessions` — тестовые сеансы
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `SERIAL` | `PRIMARY KEY` | Внутренний ID сеанса |
| `session_code` | `VARCHAR(64)` | `UNIQUE NOT NULL` | Уникальный код сеанса (`SCH-<uuid4_short>`) |
| `subject_id` | `INTEGER` | `NOT NULL REFERENCES subjects(id)` | Связь с испытуемым |
| `status` | `VARCHAR(32)` | `NOT NULL` | `in_progress` \| `completed` \| `aborted` |
| `mode` | `VARCHAR(32)` | `NOT NULL DEFAULT 'standard_5x5'` | Режим тестирования |
| `conditions` | `JSONB` | `NOT NULL` | Зафиксированные при старте условия прохождения |
| `started_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Время начала сеанса |
| `finished_at` | `TIMESTAMPTZ` | `NULL` | Время завершения или прерывания |
| `aborted_at_table_number` | `SMALLINT` | `NULL` | Номер очередной таблицы при прерывании |

### 3.3. `session_table_measurements` — измерения таблиц
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `SERIAL` | `PRIMARY KEY` | ID измерения |
| `session_id` | `INTEGER` | `NOT NULL REFERENCES test_sessions(id) ON DELETE CASCADE` | Ссылка на сеанс |
| `table_number` | `SMALLINT` | `NOT NULL CHECK (table_number BETWEEN 1 AND 5)` | Номер таблицы (`1..5`) |
| `duration_ms` | `INTEGER` | `NOT NULL CHECK (duration_ms >= 0)` | Время прохождения таблицы (мс) |
| `errors_count` | `INTEGER` | `NOT NULL DEFAULT 0 CHECK (errors_count >= 0)` | Количество ошибок в таблице |
| `completed_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Время фиксации таблицы |
| — | — | `UNIQUE (session_id, table_number)` | Не более одного измерения на номер таблицы |

### 3.4. `saved_protocols` — сохранённые протоколы (UC-03 / UC-04)
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `SERIAL` | `PRIMARY KEY` | ID протокола |
| `protocol_code` | `VARCHAR(64)` | `UNIQUE NOT NULL` | Уникальный код протокола (`PRT-<uuid4_short>`) |
| `session_id` | `INTEGER` | `UNIQUE NOT NULL REFERENCES test_sessions(id)` | Ссылка на сеанс (1 к 1) |
| `session_code` | `VARCHAR(64)` | `UNIQUE NOT NULL` | Код сеанса (идемпотентный ключ сохранения) |
| `subject_id` | `INTEGER` | `NOT NULL REFERENCES subjects(id)` | Связь с испытуемым |
| `status` | `VARCHAR(32)` | `NOT NULL` | `completed` \| `aborted` |
| `conditions` | `JSONB` | `NOT NULL` | Условия прохождения сеанса |
| `measurements` | `JSONB` | `NOT NULL` | Снимок массива измерений `[{table_number, duration_ms, errors_count}]` |
| `total_duration_ms` | `INTEGER` | `NOT NULL` | Суммарное время по таблицам (мс) |
| `total_errors` | `INTEGER` | `NOT NULL` | Суммарное число ошибок |
| `indices` | `JSONB` | `NOT NULL` | Статус и значения ЭР, ВР, ПУ |
| `tested_at` | `TIMESTAMPTZ` | `NOT NULL` | Время завершения теста |
| `saved_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Время сохранения в историю |

### 3.5. Учётные записи и авторизация

- `users` содержит уникальный логин, хеш пароля scrypt, роль `admin` или `patient`, отображаемое имя, признак активности и дату создания. При запуске синхронизируется администратор из переменных окружения.
- `auth_sessions` содержит уникальный хеш непрозрачного идентификатора сессии, ссылку на `users.id` (ON DELETE CASCADE), даты создания и истечения. Клиент хранит идентификатор в cookie `schulte_session` (HttpOnly, SameSite=Lax). Срок жизни по умолчанию 720 часов.
- При запуске сервера удаляются истёкшие сессии. Успешный вход также очищает истёкшие сессии соответствующей учётной записи.
- Пациент связан с одной записью `subjects`. Архивация блокирует вход и отзывает сессии, сброс пароля также отзывает сессии. Сохранённые протоколы остаются доступны психологу.

---

## 4. Общие структуры JSON

### `TestConditions`
```json
{
  "mode": "standard_5x5",
  "table_count": 5,
  "grid_size": 5,
  "font_size": "medium",
  "contrast": "standard",
  "show_timer": true,
  "sound_on_error": false
}
```

### `TableMeasurement`
```json
{
  "table_number": 1,
  "duration_ms": 24350,
  "errors_count": 1
}
```

### `IndicesBlock`
```json
{
  "available": true,
  "er": 23.52,
  "vr": 1.04,
  "pu": 0.99,
  "reason": null
}
```

### `SessionResponse`
```json
{
  "session_code": "SCH-8a1f3c9b2e10",
  "subject": {
    "id": 1,
    "subject_code": "SUBJ-8a1f3c9b2e",
    "display_name": "Иванов И.И.",
    "is_demo": false,
    "is_archived": false
  },
  "status": "completed",
  "status_label": "Завершён",
  "mode": "standard_5x5",
  "conditions": {
    "mode": "standard_5x5",
    "table_count": 5,
    "grid_size": 5,
    "font_size": "medium",
    "contrast": "standard",
    "show_timer": true,
    "sound_on_error": false
  },
  "measurements": [
    { "table_number": 1, "duration_ms": 24350, "errors_count": 1 },
    { "table_number": 2, "duration_ms": 22100, "errors_count": 0 },
    { "table_number": 3, "duration_ms": 25800, "errors_count": 2 },
    { "table_number": 4, "duration_ms": 23400, "errors_count": 0 },
    { "table_number": 5, "duration_ms": 21950, "errors_count": 1 }
  ],
  "total_duration_ms": 117600,
  "total_errors": 4,
  "indices": {
    "available": true,
    "er": 23.52,
    "vr": 1.04,
    "pu": 0.99,
    "reason": null
  },
  "is_saved": false,
  "started_at": "2026-12-05T13:10:00Z",
  "finished_at": "2026-12-05T13:12:00Z",
  "aborted_at_table_number": null
}
```

### `ProtocolResponse`
```json
{
  "protocol_code": "PRT-4d2e9a1c7f01",
  "session_code": "SCH-8a1f3c9b2e10",
  "subject": {
    "id": 1,
    "subject_code": "SUBJ-8a1f3c9b2e",
    "display_name": "Иванов И.И.",
    "is_demo": false,
    "is_archived": false
  },
  "status": "completed",
  "status_label": "Завершён",
  "conditions": {
    "mode": "standard_5x5",
    "table_count": 5,
    "grid_size": 5,
    "font_size": "medium",
    "contrast": "standard",
    "show_timer": true,
    "sound_on_error": false
  },
  "measurements": [
    { "table_number": 1, "duration_ms": 24350, "errors_count": 1 },
    { "table_number": 2, "duration_ms": 22100, "errors_count": 0 },
    { "table_number": 3, "duration_ms": 25800, "errors_count": 2 },
    { "table_number": 4, "duration_ms": 23400, "errors_count": 0 },
    { "table_number": 5, "duration_ms": 21950, "errors_count": 1 }
  ],
  "total_duration_ms": 117600,
  "total_errors": 4,
  "indices": {
    "available": true,
    "er": 23.52,
    "vr": 1.04,
    "pu": 0.99,
    "reason": null
  },
  "tested_at": "2026-12-05T13:12:00Z",
  "saved_at": "2026-12-05T13:12:05Z"
}
```

---

## 5. Спецификация методов API

Базовый префикс: `/api`.

### 5.1. `GET /api/health`
Проверка работоспособности сервера и соединения с PostgreSQL.
- **Ответ `200 OK`:**
```json
{ "status": "ok", "database": "ok" }
```
- **Ответ `503 Service Unavailable`:** при недоступности БД.

### 5.2. Авторизация

- `POST /api/auth/login` принимает `{"username":"ivanov","password":"..."}`, возвращает `AuthMeResponse` и устанавливает cookie.
- Успешный повторный вход отзывает прежний токен, переданный этим браузером, в той же транзакции, в которой создаётся новая сессия.
- `GET /api/auth/me` возвращает текущего пользователя и связанного испытуемого (для администратора `subject: null`).
- `POST /api/auth/logout` отзывает текущую сессию, удаляет cookie и возвращает `{"status":"ok"}`.
- Недействительная сессия возвращает `401 UNAUTHENTICATED`. Запоздавший ответ 401 не изменяет cookie, чтобы сохранить возможность нового входа. Ответы API содержат `Cache-Control: no-store`.

Пример `AuthMeResponse` пациента:
```json
{
  "user": {
    "id": 2,
    "username": "ivanov",
    "role": "patient",
    "display_name": "Иванов И.И."
  },
  "subject": {
    "id": 1,
    "subject_code": "SUBJ-8a1f3c9b2e",
    "display_name": "Иванов И.И.",
    "is_demo": false,
    "is_archived": false
  }
}
```

Все методы сеансов и истории в разделах 5.3–5.9 требуют активной авторизации пациента. Доступ к чужому сеансу или протоколу возвращает `403 FORBIDDEN`.

### 5.3. `POST /api/sessions`
Начать новый тестовый сеанс (UC-01) для пациента из текущей авторизованной сессии. Тело запроса отсутствует.
- **Ответ `201 Created`:** `SessionResponse` со статусом `"in_progress"` и пустым списком `measurements`.

### 5.4. `POST /api/sessions/{session_code}/tables`
Зафиксировать прохождение одной таблицы `1..5` (UC-01).
При фиксации таблицы № 5 статус сеанса переходит в `"completed"`.
- **Запрос:**
```json
{
  "table_number": 1,
  "duration_ms": 24350,
  "errors_count": 1
}
```
- **Ответ `200 OK`:** обновлённый `SessionResponse`.
- Повторная отправка последнего уже записанного измерения с теми же номером, временем и количеством ошибок возвращает существующее состояние сеанса без повторной записи.
- **Ошибки:** `404 SESSION_NOT_FOUND`, `409 SESSION_NOT_IN_PROGRESS`, `409 INVALID_TABLE_SEQUENCE`, `422 VALIDATION_ERROR`.

### 5.5. `POST /api/sessions/{session_code}/abort`
Прервать активный сеанс до первого нажатия на число в очередной таблице (UC-01, А2).
- **Запрос (тело опционально):**
```json
{ "current_table_number": 4 }
```
- **Ответ `200 OK`:** обновлённый `SessionResponse` со статусом `"aborted"`, `status_label: "Прерван"` и доступными измерениями завершённых таблиц.
- Сервер проверяет, что указанная таблица следующая после завершённых, либо определяет её самостоятельно при отсутствии номера. Повторный запрос с тем же номером уже прерванного сеанса возвращает его состояние.
- **Ошибки:** `404 SESSION_NOT_FOUND`, `409 SESSION_NOT_IN_PROGRESS`, `409 INVALID_TABLE_SEQUENCE`.

### 5.6. `GET /api/sessions/{session_code}`
Получить текущий сеанс для просмотра результата (UC-02).
- **Ответ `200 OK`:** `SessionResponse`.
- **Ошибки:** `404 SESSION_NOT_FOUND`.

### 5.7. `POST /api/protocols`
Сохранить завершённый сеанс в историю (UC-03). Повторный запрос с тем же `session_code` идемпотентен (А3).
- **Запрос:**
```json
{ "session_code": "SCH-8a1f3c9b2e10" }
```
- **Ответ `201 Created`** (первое сохранение) или **`200 OK`** (повторное сохранение с тем же `session_code`):
```json
{
  "created": true,
  "message": "Результат сохранён",
  "protocol": { "...": "ProtocolResponse" }
}
```
- **Ошибки:** `404 SESSION_NOT_FOUND`, `409 SESSION_NOT_COMPLETED` (для `aborted` или `in_progress`).

### 5.8. `GET /api/protocols`
Получить список сохранённых завершённых протоколов испытуемого (UC-04), отсортированный по убыванию `saved_at`.
- **Параметры query:** `limit` (1–200, по умолчанию 50), `offset` (0–9 223 372 036 854 775 807, по умолчанию 0).
- Список и общее количество записей берутся из одного снимка данных PostgreSQL.
- Если при обновлении выборки текущая страница опустела, интерфейс возвращается к последней доступной странице.
- **Ответ `200 OK`:**
```json
{
  "subject": {
    "id": 1,
    "subject_code": "SUBJ-8a1f3c9b2e",
    "display_name": "Иванов И.И.",
    "is_demo": false,
    "is_archived": false
  },
  "total": 1,
  "limit": 50,
  "offset": 0,
  "items": [
    {
      "protocol_code": "PRT-4d2e9a1c7f01",
      "session_code": "SCH-8a1f3c9b2e10",
      "status": "completed",
      "status_label": "Завершён",
      "total_duration_ms": 117600,
      "total_errors": 4,
      "tables_completed": 5,
      "tested_at": "2026-12-05T13:12:00Z",
      "saved_at": "2026-12-05T13:12:05Z"
    }
  ]
}
```
- При пустой истории `items: []` (UC-04 А1).

### 5.9. `GET /api/protocols/{session_code}`
Получить подробный сохранённый протокол по `session_code` (UC-04).
- Значения ЭР, ВР и ПУ рассчитываются по сохранённому снимку измерений с проверкой всех пяти уникальных номеров таблиц. Это обеспечивает единый расчёт в деталях и сводке, включая исторические записи.
- **Ответ `200 OK`:** `ProtocolResponse`.
- **Ошибки:** `404 PROTOCOL_NOT_FOUND`.

### 5.9.1. `GET /api/protocols/{session_code}/report` (UC-11)
Скачать PDF-отчёт по сохранённому протоколу авторизованного пациента.
- **Ответ `200 OK`:** `application/pdf`, заголовки `Content-Disposition: attachment; filename="report_<protocol_code>.pdf"; filename*=UTF-8''...` и `Cache-Control: no-store`.
- Отчёт формируется с локализованным статусом (`STATUS_LABELS`), временем в UTC, отсортированными по `table_number` измерениями (и в таблице, и на графике) и пересчитанными индексами ЭР, ВР, ПУ через `compute_indices(...)`.
- **Ошибки:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `404 PROTOCOL_NOT_FOUND`.

### 5.10. Кабинет психолога

Все маршруты требуют роли администратора.

| Метод | Маршрут | Назначение |
|---|---|---|
| GET | `/api/admin/patients` | Список пациентов, фильтры `include_archived`, `search` |
| POST | `/api/admin/patients` | Создание пациента (`display_name`, `username`, `password`) |
| PATCH | `/api/admin/patients/{subject_code}` | Изменение имени и/или логина |
| POST | `/api/admin/patients/{subject_code}/password` | Смена пароля (`password`) и отзыв сессий |
| POST | `/api/admin/patients/{subject_code}/archive` | Архивация или восстановление (`is_archived`) |
| GET | `/api/admin/patients/{subject_code}/protocols` | История пациента с `limit`, `offset` |
| GET | `/api/admin/protocols/{session_code}` | Подробный протокол пациента |
| GET | `/api/admin/protocols/{session_code}/report` | Выгрузка PDF-отчёта по протоколу (UC-11, `application/pdf`, `Cache-Control: no-store`, `Content-Disposition: attachment`) |
| GET | `/api/admin/protocols/compare/report` | Единый PDF-отчёт сравнения двух протоколов (`session_a`, `session_b`; ошибки `401`, `403`, `404`, `422` при `session_a == session_b`) |
| GET | `/api/admin/protocols/summary` | Сводка и средние по всей отфильтрованной выборке |

Карточка выданных учётных данных пациента сохраняется при переключении вкладок психолога до её закрытия или выхода из кабинета.

Сводка принимает `subject_code`, `include_archived` (по умолчанию true), `include_completed` (по умолчанию true), `include_aborted` (по умолчанию false), `date_from`, `date_to` (включительные календарные даты UTC), `limit` и `offset`. Возвращает `total`, `limit`, `offset`, `items` с построчными измерениями (включая `status`, `status_label`, `tables_completed`) и `averages` по всем совпавшим протоколам (если включены оба статуса — средние считаются вместе по всем совпавшим строкам; если оба выключены — пустой ответ). Исторический демонстрационный испытуемый исключён из кабинета психолога.

---

## 6. Формат ошибок API

Все предсказуемые ошибки возвращаются в едином формате:
```json
{
  "error": {
    "code": "SESSION_NOT_COMPLETED",
    "message": "Сохранение доступно только для завершённого сеанса: показатели полной серии отсутствуют."
  }
}
```

| HTTP-код | `error.code` | Когда возникает |
|---|---|---|
| `401` | `UNAUTHENTICATED` / `INVALID_CREDENTIALS` | Отсутствие действующей сессии или неверные учётные данные |
| `403` | `FORBIDDEN` / `ACCOUNT_ARCHIVED` / `ACCOUNT_DISABLED` | Недостаточно прав, архивированная или отключённая учётная запись |
| `404` | `SUBJECT_NOT_FOUND` | Испытуемый с таким `subject_code` не найден |
| `404` | `SESSION_NOT_FOUND` | Сеанс с таким `session_code` не найден |
| `404` | `PROTOCOL_NOT_FOUND` | Сохранённый протокол с таким `session_code` не найден |
| `409` | `SUBJECT_ARCHIVED` | Попытка начать тест для архивного испытуемого |
| `409` | `SESSION_NOT_IN_PROGRESS` | Недопустимое изменение завершённого/прерванного сеанса |
| `409` | `USERNAME_TAKEN` / `LEGACY_SUBJECT_NO_ACCOUNT` | Конфликт логина или отсутствие учётной записи у исторического пациента |
| `409` | `INVALID_TABLE_SEQUENCE` | Нарушена последовательность номеров таблиц (`1..5`) |
| `409` | `SESSION_NOT_COMPLETED` | Попытка сохранить в историю сеанс со статусом `in_progress` или `aborted` (UC-03, А2) |
| `422` | `VALIDATION_ERROR` | Некорректные входные данные (например, `duration_ms < 0` или `table_number` вне `1..5`) |
| `500` / `503` | `INTERNAL_ERROR` / `DATABASE_UNAVAILABLE` | Ошибка сервера или БД |

---

## 7. Критерии приёмки первого среза

1. После `docker compose up --build` на чистой БД доступна страница входа, работает `GET /api/health`, администратор может войти и создать пациента.
2. При отсутствии сохранённых протоколов авторизованный пациент видит **«История пуста»**.
3. В UC-01 испытуемый проходит 5 таблиц 5 × 5, ошибочные нажатия увеличивают счётчик ошибок без сброса ожидаемого числа, время измеряется раздельно для каждой таблицы.
4. До первого нажатия на число в текущей таблице доступно прерывание теста (UC-01, А2); после первого нажатия на число прерывание в этой таблице недоступно. При прерывании перед первым нажатием на 4-й таблице UC-02 показывает статус **«Прерван»** и 3 измерения завершённых таблиц.
5. В UC-02 экран результата показывает статус, времена и ошибки по завершённым таблицам, график времени по таблицам, а также рассчитанные индексы ЭР, ВР и ПУ (для завершённой серии из 5 таблиц) или сообщение об их недоступности (при прерванном тесте).
6. До нажатия **«Сохранить»** завершённый сеанс отсутствует в истории (UC-04).
7. По кнопке **«Сохранить»** (UC-03) протокол записывается в PostgreSQL и появляется сообщение **«Результат сохранён»**. Повторный вызов сохранения с тем же `session_code` возвращает тот же протокол без создания дубликата в БД.
8. После `docker compose down && docker compose up -d` (с сохранением тома PostgreSQL) сохранённый протокол по-прежнему открывается из истории (UC-04).
