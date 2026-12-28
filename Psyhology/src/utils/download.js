import { getAdminCompareReport, getProtocolReport } from '@/api/client'

/**
 * Извлекает имя скачиваемого файла из заголовка `Content-Disposition`,
 * поддерживая форматы RFC 5987 `filename*=UTF-8''...` и `filename="..."`.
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
        // Игнорируем некорректный UTF-8 процентный формат и пробуем fallback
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
 * Скачивает бинарный ответ как файл, извлекая имя из `Content-Disposition`.
 *
 * @param {Response} response
 * @param {string} fallbackFilename
 * @returns {Promise<void>}
 */
async function triggerBlobDownload(response, fallbackFilename) {
  const blob = await response.blob()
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

/**
 * Загружает PDF-отчёт протокола и инициирует скачивание файла в браузере.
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
  await triggerBlobDownload(response, `report_${protocolCode || sessionCode}.pdf`)
}

/**
 * Загружает единый PDF-отчёт сравнения двух протоколов и инициирует скачивание в браузере.
 *
 * @param {{ sessionA: string, sessionB: string }} options
 * @returns {Promise<void>}
 */
export async function downloadCompareReportPdf({ sessionA, sessionB }) {
  const response = await getAdminCompareReport(sessionA, sessionB)
  await triggerBlobDownload(response, `compare_${sessionA}_${sessionB}.pdf`)
}
