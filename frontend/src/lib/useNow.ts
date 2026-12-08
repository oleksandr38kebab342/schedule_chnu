import { useEffect, useState } from 'react'

/** Поточний час, що оновлюється сам: потрібен для підсвітки «зараз іде». */
export function useNow(intervalMs = 30_000): Date {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), intervalMs)
    return () => window.clearInterval(timer)
  }, [intervalMs])

  return now
}
