/**
 * Форматирует миллисекунды в секунды с двумя знаками после запятой (например, "24.35 с").
 * @param {number | null | undefined} durationMs
 * @returns {string}
 */
export function formatSeconds(durationMs) {
  if (typeof durationMs !== 'number' || !Number.isFinite(durationMs)) {
    return '—'
  }
  return `${(Math.max(0, durationMs) / 1000).toFixed(2)} с`
}

/**
 * Форматирует строку ISO-даты и времени в российскую локаль.
 * @param {string | null | undefined} isoValue
 * @param {string} [timeZone]
 * @returns {string}
 */
export function formatDateTime(isoValue, timeZone) {
  if (!isoValue) {
    return '—'
  }
  const parsed = new Date(isoValue)
  if (Number.isNaN(parsed.getTime())) {
    return '—'
  }
  return new Intl.DateTimeFormat('ru-RU', {
    timeZone,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(parsed)
}

const MODE_LABELS = {
  standard_5x5: 'Стандартный 5 × 5',
}

const FONT_SIZE_LABELS = {
  small: 'Малый',
  medium: 'Средний',
  large: 'Крупный',
}

const CONTRAST_LABELS = {
  standard: 'Стандартный',
  high: 'Повышенный',
}

/**
 * Преобразует объект условий TestConditions в список читаемых пар «метка — значение» на русском языке.
 * @param {Record<string, unknown> | null | undefined} conditions
 * @returns {Array<{ key: string, label: string, value: string }>}
 */
export function formatConditionsList(conditions) {
  if (!conditions || typeof conditions !== 'object') {
    return []
  }

  const gridSize = conditions.grid_size ?? 5
  const tableCount = conditions.table_count ?? 5

  return [
    {
      key: 'mode',
      label: 'Режим',
      value: MODE_LABELS[conditions.mode] || String(conditions.mode ?? '—'),
    },
    {
      key: 'grid',
      label: 'Сетка и объём',
      value: `${tableCount} табл. (${gridSize} × ${gridSize})`,
    },
    {
      key: 'font_size',
      label: 'Размер шрифта',
      value: FONT_SIZE_LABELS[conditions.font_size] || String(conditions.font_size ?? '—'),
    },
    {
      key: 'contrast',
      label: 'Контрастность',
      value: CONTRAST_LABELS[conditions.contrast] || String(conditions.contrast ?? '—'),
    },
    {
      key: 'show_timer',
      label: 'Таймер на экране',
      value: conditions.show_timer ? 'Включён' : 'Скрыт',
    },
    {
      key: 'sound_on_error',
      label: 'Звук при ошибке',
      value: conditions.sound_on_error ? 'Включён' : 'Выключен',
    },
  ]
}

/**
 * Возвращает новый перемешанный массив целых чисел от 1 до count (алгоритм Фишера — Йетса).
 * @param {number} [count]
 * @returns {number[]}
 */
export function generateShuffledGrid(count = 25) {
  const numbers = Array.from({ length: count }, (_, idx) => idx + 1)
  for (let i = numbers.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[numbers[i], numbers[j]] = [numbers[j], numbers[i]]
  }
  return numbers
}
