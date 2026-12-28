import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as apiClient from '@/api/client'
import { downloadCompareReportPdf, downloadProtocolReportPdf } from '@/utils/download'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getProtocolReport: vi.fn(),
    getAdminCompareReport: vi.fn(),
  }
})

describe('downloadProtocolReportPdf', () => {
  let originalCreateObjectURL
  let originalRevokeObjectURL
  let createObjectURLSpy
  let revokeObjectURLSpy
  let anchorClickSpy
  let lastDownloadName

  beforeEach(() => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    lastDownloadName = ''
    originalCreateObjectURL = window.URL.createObjectURL
    originalRevokeObjectURL = window.URL.revokeObjectURL
    createObjectURLSpy = vi.fn().mockReturnValue('blob:mock-pdf')
    revokeObjectURLSpy = vi.fn()
    Object.defineProperty(window.URL, 'createObjectURL', { value: createObjectURLSpy, configurable: true, writable: true })
    Object.defineProperty(window.URL, 'revokeObjectURL', { value: revokeObjectURLSpy, configurable: true, writable: true })
    anchorClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      lastDownloadName = this.download
    })
  })

  afterEach(() => {
    Object.defineProperty(window.URL, 'createObjectURL', { value: originalCreateObjectURL, configurable: true, writable: true })
    Object.defineProperty(window.URL, 'revokeObjectURL', { value: originalRevokeObjectURL, configurable: true, writable: true })
    anchorClickSpy.mockRestore()
    vi.useRealTimers()
  })

  it('uses RFC 5987 UTF-8 filename* when present and defers revokeObjectURL', async () => {
    const encoded = encodeURIComponent('отчёт_PRT-1.pdf')
    apiClient.getProtocolReport.mockResolvedValue(
      new Response(new Uint8Array([0x25, 0x50, 0x44, 0x46]), {
        status: 200,
        headers: {
          'Content-Type': 'application/pdf',
          'Content-Disposition': `attachment; filename="report_PRT-1.pdf"; filename*=UTF-8''${encoded}`,
        },
      }),
    )

    await downloadProtocolReportPdf({ sessionCode: 'SCH-1', isAdmin: false, protocolCode: 'PRT-1' })

    expect(apiClient.getProtocolReport).toHaveBeenCalledWith('SCH-1', false)
    expect(anchorClickSpy).toHaveBeenCalledTimes(1)
    expect(lastDownloadName).toBe('отчёт_PRT-1.pdf')
    expect(revokeObjectURLSpy).not.toHaveBeenCalled()

    vi.advanceTimersByTime(1000)
    expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:mock-pdf')
  })

  it('parses quoted ASCII filename when filename* is absent', async () => {
    apiClient.getProtocolReport.mockResolvedValue(
      new Response('pdf', {
        status: 200,
        headers: { 'Content-Disposition': 'attachment; filename="custom_report.pdf"' },
      }),
    )

    await downloadProtocolReportPdf({ sessionCode: 'SCH-2', isAdmin: true, protocolCode: 'PRT-2' })

    expect(apiClient.getProtocolReport).toHaveBeenCalledWith('SCH-2', true)
    expect(lastDownloadName).toBe('custom_report.pdf')
  })

  it('falls back to report_<protocolCode>.pdf on missing header or malformed filename*', async () => {
    apiClient.getProtocolReport.mockResolvedValueOnce(new Response('pdf', { status: 200 }))
    await downloadProtocolReportPdf({ sessionCode: 'SCH-3', protocolCode: 'PRT-3' })
    expect(lastDownloadName).toBe('report_PRT-3.pdf')

    apiClient.getProtocolReport.mockResolvedValueOnce(
      new Response('pdf', {
        status: 200,
        headers: { 'Content-Disposition': "attachment; filename*=UTF-8''%E0%A4%A" },
      }),
    )
    await downloadProtocolReportPdf({ sessionCode: 'SCH-4' })
    expect(lastDownloadName).toBe('report_SCH-4.pdf')
  })

  it('downloadCompareReportPdf uses Content-Disposition filename and defers revokeObjectURL', async () => {
    const encoded = encodeURIComponent('сравнение_SCH-1_SCH-2.pdf')
    apiClient.getAdminCompareReport.mockResolvedValue(
      new Response(new Uint8Array([0x25, 0x50, 0x44, 0x46]), {
        status: 200,
        headers: {
          'Content-Type': 'application/pdf',
          'Content-Disposition': `attachment; filename="compare_SCH-1_SCH-2.pdf"; filename*=UTF-8''${encoded}`,
        },
      }),
    )

    await downloadCompareReportPdf({ sessionA: 'SCH-1', sessionB: 'SCH-2' })

    expect(apiClient.getAdminCompareReport).toHaveBeenCalledWith('SCH-1', 'SCH-2')
    expect(anchorClickSpy).toHaveBeenCalledTimes(1)
    expect(lastDownloadName).toBe('сравнение_SCH-1_SCH-2.pdf')
    expect(revokeObjectURLSpy).not.toHaveBeenCalled()

    vi.advanceTimersByTime(1000)
    expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:mock-pdf')
  })

  it('downloadCompareReportPdf falls back to compare_<sessionA>_<sessionB>.pdf when header is missing', async () => {
    apiClient.getAdminCompareReport.mockResolvedValue(new Response('pdf', { status: 200 }))

    await downloadCompareReportPdf({ sessionA: 'SCH-A', sessionB: 'SCH-B' })

    expect(apiClient.getAdminCompareReport).toHaveBeenCalledWith('SCH-A', 'SCH-B')
    expect(lastDownloadName).toBe('compare_SCH-A_SCH-B.pdf')
  })
})
