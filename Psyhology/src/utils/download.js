import { getProtocolReport } from '@/api/client'

/**
 * Extracts the download filename from a `Content-Disposition` header,
 * supporting both RFC 5987 `filename*=UTF-8''...` and `filename="..."`.
 *
 * @param {string} contentDisposition
 * @param {string} fallbackFilename
 * @returns {string}
 */
function extractFilename(contentDisposition, fallbackFilename) {
  if (!contentDisposition) {
    return fallbackFilename
  }

  const utf8Match = contentDisposition.match(/filename\*\s*=\s*utf-8'[^']*'([^;\r\n]+)/i)
  if (utf8Match?.[1]) {
    const raw = utf8Match[1].trim().replace(/^["']|["']$/g, '')
    if (raw) {
      try {
        return decodeURIComponent(raw)
      } catch {
        return raw
      }
    }
  }

  const quotedMatch = contentDisposition.match(/filename\s*=\s*"([^"\r\n]+)"/i)
  if (quotedMatch?.[1]?.trim()) {
    return quotedMatch[1].trim()
  }

  const plainMatch = contentDisposition.match(/filename\s*=\s*([^;\r\n]+)/i)
  if (plainMatch?.[1]?.trim()) {
    return plainMatch[1].trim()
  }

  return fallbackFilename
}

/**
 * Fetches a protocol PDF report and triggers a browser file download.
 *
 * @param {{ sessionCode: string, isAdmin?: boolean, protocolCode?: string }} options
 * @returns {Promise<void>}
 */
export async function downloadProtocolReportPdf({
  sessionCode,
  isAdmin = false,
  protocolCode = '',
}) {
  const response = await getProtocolReport(sessionCode, isAdmin)
  const blob = await response.blob()
  const fallbackFilename = `report_${protocolCode || sessionCode}.pdf`
  const contentDisposition = response.headers?.get?.('Content-Disposition') || ''
  const filename = extractFilename(contentDisposition, fallbackFilename)

  const url = window.URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  try {
    anchor.click()
  } finally {
    anchor.remove()
    setTimeout(() => window.URL.revokeObjectURL(url), 1000)
  }
}
