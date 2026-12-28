import { afterEach, expect, it, vi } from 'vitest'
import {
  ApiError,
  getAdminCompareReport,
  getAdminProtocolsSummary,
  getMe,
  getProtocols,
  getProtocolReport,
  login,
  recordTable,
  setUnauthorizedHandler,
} from '@/api/client'

afterEach(() => {
  setUnauthorizedHandler(null)
  vi.unstubAllGlobals()
})

it('sends authenticated requests and encodes session codes and pagination', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response('{}'))
  vi.stubGlobal('fetch', fetch)
  await recordTable('SCH/a b', { table_number: 1, duration_ms: 1000, errors_count: 0 })
  expect(fetch).toHaveBeenLastCalledWith('/api/sessions/SCH%2Fa%20b/tables', expect.objectContaining({
    method: 'POST',
    credentials: 'same-origin',
    body: '{"table_number":1,"duration_ms":1000,"errors_count":0}',
  }))
  fetch.mockResolvedValue(new Response('{}'))
  await getProtocols({ limit: 50, offset: 50 })
  expect(fetch).toHaveBeenLastCalledWith('/api/protocols?limit=50&offset=50', expect.objectContaining({
    method: 'GET', credentials: 'same-origin',
  }))
})

it('notifies the app of a 401 even when the response body is not JSON', async () => {
  const unauthorized = vi.fn()
  setUnauthorizedHandler(unauthorized)
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  fetch.mockResolvedValueOnce(new Response('<html>Unauthorized</html>', { status: 401 }))
  await expect(getProtocols()).rejects.toMatchObject({ status: 401 })
  expect(unauthorized).toHaveBeenCalledTimes(1)
  fetch.mockResolvedValueOnce(new Response('{}', { status: 401 }))
  await expect(login('user', 'bad')).rejects.toBeInstanceOf(ApiError)
  fetch.mockResolvedValueOnce(new Response('{}', { status: 401 }))
  await expect(getMe()).rejects.toBeInstanceOf(ApiError)
  expect(unauthorized).toHaveBeenCalledTimes(1)
})

it('wraps a network failure while reading the response body in ApiError', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true, status: 200, text: vi.fn().mockRejectedValue(new Error('Connection reset')),
  }))
  await expect(getProtocols()).rejects.toMatchObject({ name: 'ApiError', code: 'NETWORK_ERROR' })
})

it('ignores a delayed 401 from the previous login', async () => {
  let resolveOld
  const unauthorized = vi.fn()
  setUnauthorizedHandler(unauthorized)
  vi.stubGlobal('fetch', vi.fn()
    .mockReturnValueOnce(new Promise((resolve) => { resolveOld = resolve }))
    .mockResolvedValueOnce(new Response('{}')))
  const oldRequest = getProtocols()
  await login('next_user', 'password')
  resolveOld(new Response('{}', { status: 401 }))
  await expect(oldRequest).rejects.toMatchObject({ status: 401 })
  expect(unauthorized).not.toHaveBeenCalled()
})

it('getProtocolReport calls fetch with URL-encoded report endpoint and pdf accept header', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response('%PDF-1.4', { status: 200 }))
  vi.stubGlobal('fetch', fetch)

  const patientResponse = await getProtocolReport('SCH/a b')
  expect(patientResponse).toBeInstanceOf(Response)
  expect(fetch).toHaveBeenLastCalledWith(
    '/api/protocols/SCH%2Fa%20b/report',
    expect.objectContaining({
      method: 'GET',
      credentials: 'same-origin',
    }),
  )
  expect(new Headers(fetch.mock.calls.at(-1)[1].headers).get('Accept')).toBe('application/pdf')

  const adminResponse = await getProtocolReport('SCH/a b', true)
  expect(adminResponse).toBeInstanceOf(Response)
  expect(fetch).toHaveBeenLastCalledWith(
    '/api/admin/protocols/SCH%2Fa%20b/report',
    expect.objectContaining({
      method: 'GET',
      credentials: 'same-origin',
    }),
  )
  expect(new Headers(fetch.mock.calls.at(-1)[1].headers).get('Accept')).toBe('application/pdf')
})

it('getProtocolReport invokes unauthorizedHandler on 401 and respects authVersion', async () => {
  const unauthorized = vi.fn()
  setUnauthorizedHandler(unauthorized)

  let resolveDelayed
  const fetch = vi.fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: 'UNAUTHENTICATED', message: 'Требуется вход' } }), {
        status: 401,
      }),
    )
    .mockReturnValueOnce(new Promise((resolve) => { resolveDelayed = resolve }))
    .mockResolvedValueOnce(new Response('{}', { status: 200 }))

  vi.stubGlobal('fetch', fetch)

  await expect(getProtocolReport('SCH-401')).rejects.toMatchObject({
    name: 'ApiError',
    status: 401,
    code: 'UNAUTHENTICATED',
    message: 'Требуется вход',
  })
  expect(unauthorized).toHaveBeenCalledTimes(1)

  const staleRequest = getProtocolReport('SCH-stale')
  await login('next_user', 'password')
  resolveDelayed(new Response('{}', { status: 401 }))
  await expect(staleRequest).rejects.toMatchObject({ name: 'ApiError', status: 401 })
  expect(unauthorized).toHaveBeenCalledTimes(1)
})

it('getProtocolReport throws ApiError with backend error code and message when response is not ok', async () => {
  const fetch = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        error: { code: 'PROTOCOL_NOT_FOUND', message: 'Протокол не найден' },
      }),
      { status: 404 },
    ),
  )
  vi.stubGlobal('fetch', fetch)

  await expect(getProtocolReport('SCH-missing')).rejects.toMatchObject({
    name: 'ApiError',
    status: 404,
    code: 'PROTOCOL_NOT_FOUND',
    message: 'Протокол не найден',
  })
})

it('getProtocolReport wraps rejected fetch in ApiError with NETWORK_ERROR', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Network down')))

  await expect(getProtocolReport('SCH-net')).rejects.toMatchObject({
    name: 'ApiError',
    status: 0,
    code: 'NETWORK_ERROR',
  })
})

it('getAdminCompareReport calls compare report endpoint with encoded query params and pdf accept header', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response('%PDF-1.4', { status: 200 }))
  vi.stubGlobal('fetch', fetch)

  const response = await getAdminCompareReport('SCH/a 1', 'SCH&b=2')
  expect(response).toBeInstanceOf(Response)
  expect(fetch).toHaveBeenLastCalledWith(
    '/api/admin/protocols/compare/report?session_a=SCH%2Fa+1&session_b=SCH%26b%3D2',
    expect.objectContaining({
      method: 'GET',
      credentials: 'same-origin',
    }),
  )
  expect(new Headers(fetch.mock.calls.at(-1)[1].headers).get('Accept')).toBe('application/pdf')
})

it('getAdminCompareReport propagates backend errors and invokes unauthorizedHandler on 401', async () => {
  const unauthorized = vi.fn()
  setUnauthorizedHandler(unauthorized)

  const fetch = vi.fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: { code: 'VALIDATION_ERROR', message: 'Нельзя сравнить протокол сам с собой' },
        }),
        { status: 422 },
      ),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ error: { code: 'UNAUTHENTICATED', message: 'Требуется вход' } }),
        { status: 401 },
      ),
    )
  vi.stubGlobal('fetch', fetch)

  await expect(getAdminCompareReport('SCH-1', 'SCH-1')).rejects.toMatchObject({
    name: 'ApiError',
    status: 422,
    code: 'VALIDATION_ERROR',
    message: 'Нельзя сравнить протокол сам с собой',
  })
  expect(unauthorized).not.toHaveBeenCalled()

  await expect(getAdminCompareReport('SCH-1', 'SCH-2')).rejects.toMatchObject({
    name: 'ApiError',
    status: 401,
    code: 'UNAUTHENTICATED',
  })
  expect(unauthorized).toHaveBeenCalledTimes(1)
})

it('getAdminProtocolsSummary sends include_completed and include_aborted query params', async () => {
  const fetch = vi.fn().mockImplementation(() => Promise.resolve(new Response('{}')))
  vi.stubGlobal('fetch', fetch)

  await getAdminProtocolsSummary()
  expect(fetch).toHaveBeenLastCalledWith(
    '/api/admin/protocols/summary?include_archived=true&include_completed=true&include_aborted=false&limit=50&offset=0',
    expect.objectContaining({
      method: 'GET',
      credentials: 'same-origin',
    }),
  )

  await getAdminProtocolsSummary({
    subjectCode: ' SUBJ-1 ',
    dateFrom: '2026-12-01',
    dateTo: '2026-12-28',
    includeArchived: false,
    includeCompleted: false,
    includeAborted: true,
    limit: 20,
    offset: 10,
  })
  expect(fetch).toHaveBeenLastCalledWith(
    '/api/admin/protocols/summary?include_archived=false&include_completed=false&include_aborted=true&limit=20&offset=10&subject_code=SUBJ-1&date_from=2026-12-01&date_to=2026-12-28',
    expect.objectContaining({
      method: 'GET',
      credentials: 'same-origin',
    }),
  )
})
