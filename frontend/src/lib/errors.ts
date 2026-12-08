import { ApiError } from '../api/client'

const GENERIC_MESSAGE = /^Помилка запиту \(\d+\)$/

/**
 * Текст помилки для користувача. Якщо сервер не передав пояснення,
 * 403 пояснюємо явно, а решту показуємо з fallback.
 */
export function errorText(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    if (cause.status === 403 && GENERIC_MESSAGE.test(cause.message)) {
      return 'Недостатньо прав для цієї дії. Зверніться до адміністратора вищого рівня.'
    }
    return cause.message || fallback
  }
  return cause instanceof Error && cause.message ? cause.message : fallback
}
