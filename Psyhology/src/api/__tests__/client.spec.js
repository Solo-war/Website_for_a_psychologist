import { afterEach, expect, it, vi } from 'vitest'
import { ApiError, getMe, getProtocols, getProtocolReport, login, recordTable, setUnauthorizedHandler } from '@/api/client'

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

it('getProtocolReport calls fetch with report endpoint and pdf accept header', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(''))
  vi.stubGlobal('fetch', fetch)
  await getProtocolReport('SCH-test123')
  expect(fetch).toHaveBeenLastCalledWith('/api/protocols/SCH-test123/report', expect.objectContaining({
    credentials: 'same-origin',
    headers: { Accept: 'application/pdf' },
  }))

  await getProtocolReport('SCH-test123', true)
  expect(fetch).toHaveBeenLastCalledWith('/api/admin/protocols/SCH-test123/report', expect.objectContaining({
    credentials: 'same-origin',
    headers: { Accept: 'application/pdf' },
  }))
})
