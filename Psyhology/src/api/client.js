/**
 * Structured API error matching the MVP backend error contract.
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

/**
 * Performs an HTTP request against the `/api` backend and parses JSON responses.
 *
 * @template T
 * @param {string} path
 * @param {RequestInit & { json?: unknown }} [options]
 * @returns {Promise<T>}
 */
async function request(path, options = {}) {
  const { json, headers: customHeaders, ...fetchOptions } = options
  const headers = new Headers(customHeaders || {})
  headers.set('Accept', 'application/json')

  if (json !== undefined) {
    headers.set('Content-Type', 'application/json')
    fetchOptions.body = JSON.stringify(json)
  }

  let response
  try {
    response = await fetch(path, {
      ...fetchOptions,
      headers,
    })
  } catch (err) {
    throw new ApiError(
      'Не удалось подключиться к серверу. Проверьте, что backend запущен и доступен.',
      {
        status: 0,
        code: 'NETWORK_ERROR',
        details: err,
      },
    )
  }

  const rawText = await response.text()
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

  return data
}

/**
 * Checks backend and PostgreSQL health.
 * @returns {Promise<{ status: string, database: string }>}
 */
export function getHealth() {
  return request('/api/health', { method: 'GET' })
}

/**
 * Fetches the active demo subject.
 * @returns {Promise<{ id: number, subject_code: string, display_name: string, is_demo: boolean, is_archived: boolean }>}
 */
export function getDemoSubject() {
  return request('/api/subjects/demo', { method: 'GET' })
}

/**
 * Starts a new Schulte test session (UC-01).
 * @param {string} [subjectCode]
 */
export function createSession(subjectCode = 'demo-subject') {
  return request('/api/sessions', {
    method: 'POST',
    json: { subject_code: subjectCode },
  })
}

/**
 * Records a completed table measurement for an in-progress session (UC-01).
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
 * Aborts an active test session before the first click in the current table (UC-01 A2).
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
 * Fetches an existing session by session_code (UC-02).
 * @param {string} sessionCode
 */
export function getSession(sessionCode) {
  return request(`/api/sessions/${encodeURIComponent(sessionCode)}`, {
    method: 'GET',
  })
}

/**
 * Saves a completed session to protocol history idempotently (UC-03).
 * @param {string} sessionCode
 */
export function saveProtocol(sessionCode) {
  return request('/api/protocols', {
    method: 'POST',
    json: { session_code: sessionCode },
  })
}

/**
 * Fetches saved protocol summaries for a subject (UC-04).
 * @param {string} [subjectCode]
 * @param {{ limit?: number, offset?: number }} [options]
 */
export function getProtocols(subjectCode = 'demo-subject', { limit = 50, offset = 0 } = {}) {
  const query = new URLSearchParams({
    subject_code: subjectCode,
    limit: String(limit),
    offset: String(offset),
  })
  return request(`/api/protocols?${query.toString()}`, {
    method: 'GET',
  })
}

/**
 * Fetches detailed saved protocol by session_code (UC-04).
 * @param {string} sessionCode
 */
export function getProtocol(sessionCode) {
  return request(`/api/protocols/${encodeURIComponent(sessionCode)}`, {
    method: 'GET',
  })
}
