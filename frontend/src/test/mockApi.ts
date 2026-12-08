import { vi } from 'vitest'

/** Відповідь з явним статусом, наприклад 403 з поясненням сервера. */
export class Reply {
  readonly status: number
  readonly body: unknown

  constructor(status: number, body?: unknown) {
    this.status = status
    this.body = body
  }
}

/**
 * Підміна fetch для тестів сторінок. Ключ — "МЕТОД /шлях" (без /api/v1) або лише "/шлях"
 * для GET. Невідомий ендпоінт повертає 404, щоб тест не мовчки проходив.
 */
export function mockApi(routes: Record<string, unknown>) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const method = (init?.method ?? 'GET').toUpperCase()
    const path = url.pathname.replace('/api/v1', '')
    const methodKey = `${method} ${path}`
    const key = has(routes, methodKey) ? methodKey : method === 'GET' && has(routes, path) ? path : null

    if (key === null) {
      return json(404, { detail: `Немає мока для ${methodKey}` })
    }
    const route = routes[key]
    if (route instanceof Reply) {
      return route.body === undefined
        ? new Response(null, { status: route.status })
        : json(route.status, route.body)
    }
    // null — відповідь без тіла (204), як DELETE.
    return route === null ? new Response(null, { status: 204 }) : json(200, route)
  })
}

function has(routes: Record<string, unknown>, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(routes, key)
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
