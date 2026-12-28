/**
 * Класс: структурированная ошибка API-клиента, соответствующая контракту ошибок backend.
 * Отвечает за хранение сообщения, HTTP-статуса, кода ошибки и дополнительных деталей ответа.
 */
export class ApiError extends Error {
  /**
   * @param {string} message
   * @param {{ status?: number, code?: string, details?: unknown }} [options]
   */
  constructor(message, options = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = options.status ?? 0
    this.code = options.code ?? 'UNKNOWN_ERROR'
    this.details = options.details ?? null
  }
}

let unauthorizedHandler = null
let authVersion = 0

/**
 * Регистрирует обработчик, вызываемый при ответе HTTP 401 от любого авторизованного API-запроса.
 * @param {(() => void) | null} fn
 */
export function setUnauthorizedHandler(fn) {
  authVersion += 1
  unauthorizedHandler = typeof fn === 'function' ? fn : null
}

function createNetworkError(err) {
  return new ApiError(
    'Не удалось подключиться к серверу. Проверьте, что backend запущен и доступен.',
    {
      status: 0,
      code: 'NETWORK_ERROR',
      details: err,
    },
  )
}

/**
 * Выполняет HTTP-запрос к backend (`/api`) с общим отслеживанием версии авторизации,
 * обработкой ответа 401 и нормализацией сетевых ошибок.
 *
 * @param {string} path
 * @param {RequestInit & { json?: unknown }} [options]
 * @returns {Promise<Response>}
 */
async function fetchWithAuth(path, options = {}) {
  const requestAuthVersion = authVersion
  const { json, headers: customHeaders, ...fetchOptions } = options
  const headers = new Headers(customHeaders || {})
  if (!headers.has('Accept')) {
    headers.set('Accept', 'application/json')
  }

  if (json !== undefined) {
    headers.set('Content-Type', 'application/json')
    fetchOptions.body = JSON.stringify(json)
  }

  let response
  try {
    response = await fetch(path, {
      credentials: 'same-origin',
      ...fetchOptions,
      headers,
    })
  } catch (err) {
    throw createNetworkError(err)
  }

  if (
    response.status === 401 &&
    requestAuthVersion === authVersion &&
    path !== '/api/auth/login' &&
    path !== '/api/auth/me' &&
    unauthorizedHandler
  ) {
    authVersion += 1
    unauthorizedHandler()
  }

  return response
}

/**
 * Выполняет HTTP-запрос к backend (`/api`) и разбирает JSON-ответ
 * (или возвращает сырой объект `Response` при статусе 2xx, если указано `responseType: 'response'`).
 *
 * @template T
 * @param {string} path
 * @param {RequestInit & { json?: unknown, responseType?: 'json' | 'response' }} [options]
 * @returns {Promise<T>}
 */
async function request(path, options = {}) {
  const { responseType = 'json', ...fetchOptions } = options
  const response = await fetchWithAuth(path, fetchOptions)

  if (responseType === 'response' && response.ok) {
    return response
  }

  let rawText
  try {
    rawText = await response.text()
  } catch (err) {
    throw createNetworkError(err)
  }

  let data = null

  if (rawText) {
    try {
      data = JSON.parse(rawText)
    } catch {
      if (!response.ok) {
        throw new ApiError(
          `Ошибка сервера (HTTP ${response.status}). Некорректный формат ответа.`,
          {
            status: response.status,
            code: 'INVALID_RESPONSE',
            details: rawText,
          },
        )
      }
      throw new ApiError('Получен некорректный JSON-ответ от сервера.', {
        status: response.status,
        code: 'INVALID_JSON',
        details: rawText,
      })
    }
  }

  if (!response.ok) {
    const errorMessage =
      data?.error?.message ||
      data?.detail ||
      data?.message ||
      `Ошибка запроса (HTTP ${response.status})`
    const errorCode = data?.error?.code || `HTTP_${response.status}`

    throw new ApiError(errorMessage, {
      status: response.status,
      code: errorCode,
      details: data,
    })
  }

  if (path === '/api/auth/login' || path === '/api/auth/logout') authVersion += 1
  return data
}

/**
 * Проверяет доступность backend и PostgreSQL.
 * @returns {Promise<{ status: string, database: string }>}
 */
export function getHealth() {
  return request('/api/health', { method: 'GET' })
}

/**
 * Аутентифицирует пользователя (пациента или администратора) по логину и паролю.
 * @param {string} username
 * @param {string} password
 */
export function login(username, password) {
  authVersion += 1
  return request('/api/auth/login', {
    method: 'POST',
    json: { username, password },
  })
}

/**
 * Завершает сеанс текущего пользователя и очищает cookie сессии.
 */
export function logout() {
  authVersion += 1
  return request('/api/auth/logout', { method: 'POST' })
}

/**
 * Запрашивает данные текущего авторизованного пользователя и связанного профиля испытуемого (если есть).
 */
export function getMe() {
  return request('/api/auth/me', { method: 'GET' })
}

/**
 * Запускает новую сессию тестирования Шульте для авторизованного пациента (UC-01).
 */
export function createSession() {
  return request('/api/sessions', {
    method: 'POST',
  })
}

/**
 * Сохраняет замер завершённой таблицы для активной сессии (UC-01).
 * @param {string} sessionCode
 * @param {{ table_number: number, duration_ms: number, errors_count: number }} payload
 */
export function recordTable(sessionCode, payload) {
  return request(`/api/sessions/${encodeURIComponent(sessionCode)}/tables`, {
    method: 'POST',
    json: payload,
  })
}

/**
 * Прерывает активную сессию тестирования до первого нажатия в текущей таблице (UC-01 A2).
 * @param {string} sessionCode
 * @param {number} [currentTableNumber]
 */
export function abortSession(sessionCode, currentTableNumber) {
  const json =
    currentTableNumber !== undefined ? { current_table_number: currentTableNumber } : {}
  return request(`/api/sessions/${encodeURIComponent(sessionCode)}/abort`, {
    method: 'POST',
    json,
  })
}

/**
 * Загружает существующую сессию по её коду session_code (UC-02).
 * @param {string} sessionCode
 */
export function getSession(sessionCode) {
  return request(`/api/sessions/${encodeURIComponent(sessionCode)}`, {
    method: 'GET',
  })
}

/**
 * Идемпотентно сохраняет завершённую сессию в историю протоколов (UC-03).
 * @param {string} sessionCode
 */
export function saveProtocol(sessionCode) {
  return request('/api/protocols', {
    method: 'POST',
    json: { session_code: sessionCode },
  })
}

/**
 * Загружает краткий список сохранённых протоколов для авторизованного пациента (UC-04).
 * @param {{ limit?: number, offset?: number }} [options]
 */
export function getProtocols({ limit = 50, offset = 0 } = {}) {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  return request(`/api/protocols?${query.toString()}`, {
    method: 'GET',
  })
}

/**
 * Загружает подробный сохранённый протокол по session_code (UC-04).
 * @param {string} sessionCode
 */
export function getProtocol(sessionCode) {
  return request(`/api/protocols/${encodeURIComponent(sessionCode)}`, {
    method: 'GET',
  })
}

/**
 * Возвращает список пациентов для кабинета психолога (UC-08).
 * @param {{ includeArchived?: boolean, search?: string }} [options]
 */
export function listAdminPatients({ includeArchived = true, search = '' } = {}) {
  const query = new URLSearchParams({
    include_archived: String(includeArchived),
  })
  if (search && search.trim()) {
    query.set('search', search.trim())
  }
  return request(`/api/admin/patients?${query.toString()}`, { method: 'GET' })
}

/**
 * Создаёт учётную запись пациента (UC-08).
 * @param {{ display_name: string, username: string, password: string }} payload
 */
export function createAdminPatient(payload) {
  return request('/api/admin/patients', {
    method: 'POST',
    json: payload,
  })
}

/**
 * Обновляет display_name и/или username пациента (UC-08).
 * @param {string} subjectCode
 * @param {{ display_name?: string, username?: string }} payload
 */
export function updateAdminPatient(subjectCode, payload) {
  return request(`/api/admin/patients/${encodeURIComponent(subjectCode)}`, {
    method: 'PATCH',
    json: payload,
  })
}

/**
 * Сбрасывает пароль пациента и отзывает его активные сессии (UC-08).
 * @param {string} subjectCode
 * @param {string} password
 */
export function resetAdminPatientPassword(subjectCode, password) {
  return request(`/api/admin/patients/${encodeURIComponent(subjectCode)}/password`, {
    method: 'POST',
    json: { password },
  })
}

/**
 * Архивирует или восстанавливает учётную запись пациента (UC-08).
 * @param {string} subjectCode
 * @param {boolean} isArchived
 */
export function setAdminPatientArchived(subjectCode, isArchived) {
  return request(`/api/admin/patients/${encodeURIComponent(subjectCode)}/archive`, {
    method: 'POST',
    json: { is_archived: isArchived },
  })
}

/**
 * Загружает сохранённые протоколы выбранного пациента для просмотра психологом (UC-09).
 * @param {string} subjectCode
 * @param {{ limit?: number, offset?: number }} [options]
 */
export function getAdminPatientProtocols(subjectCode, { limit = 50, offset = 0 } = {}) {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  return request(
    `/api/admin/patients/${encodeURIComponent(subjectCode)}/protocols?${query.toString()}`,
    { method: 'GET' },
  )
}

/**
 * Загружает подробный сохранённый протокол по session_code для просмотра психологом (UC-09).
 * @param {string} sessionCode
 */
export function getAdminProtocol(sessionCode) {
  return request(`/api/admin/protocols/${encodeURIComponent(sessionCode)}`, {
    method: 'GET',
  })
}

/**
 * Загружает сводку сохранённых протоколов по всем пациентам и средние показатели по фильтру для психолога.
 * @param {{ subjectCode?: string, dateFrom?: string, dateTo?: string, includeArchived?: boolean, includeCompleted?: boolean, includeAborted?: boolean, limit?: number, offset?: number }} [options]
 */
export function getAdminProtocolsSummary({
  subjectCode = '',
  dateFrom = '',
  dateTo = '',
  includeArchived = true,
  includeCompleted = true,
  includeAborted = false,
  limit = 50,
  offset = 0,
} = {}) {
  const query = new URLSearchParams({
    include_archived: String(includeArchived),
    include_completed: String(includeCompleted),
    include_aborted: String(includeAborted),
    limit: String(limit),
    offset: String(offset),
  })
  if (subjectCode && subjectCode.trim()) {
    query.set('subject_code', subjectCode.trim())
  }
  if (dateFrom) {
    query.set('date_from', dateFrom)
  }
  if (dateTo) {
    query.set('date_to', dateTo)
  }
  return request(`/api/admin/protocols/summary?${query.toString()}`, {
    method: 'GET',
  })
}

/**
 * Запрашивает PDF-отчёт протокола для скачивания.
 * @param {string} sessionCode
 * @param {boolean} [isAdmin=false]
 * @returns {Promise<Response>} HTTP-ответ с телом application/pdf
 */
export function getProtocolReport(sessionCode, isAdmin = false) {
  const path = isAdmin
    ? `/api/admin/protocols/${encodeURIComponent(sessionCode)}/report`
    : `/api/protocols/${encodeURIComponent(sessionCode)}/report`
  return request(path, {
    method: 'GET',
    headers: { Accept: 'application/pdf' },
    responseType: 'response',
  })
}

/**
 * Запрашивает единый PDF-отчёт сравнения двух протоколов для администратора.
 * @param {string} sessionA
 * @param {string} sessionB
 * @returns {Promise<Response>} HTTP-ответ с телом application/pdf
 */
export function getAdminCompareReport(sessionA, sessionB) {
  const query = new URLSearchParams({
    session_a: sessionA,
    session_b: sessionB,
  })
  return request(`/api/admin/protocols/compare/report?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/pdf' },
    responseType: 'response',
  })
}

