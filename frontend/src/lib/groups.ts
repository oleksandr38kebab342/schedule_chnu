/**
 * Курс групи визначається за першою цифрою назви:
 * 124 → 1 курс, 224 → 2 курс, КН-321 → 3 курс.
 * Окреме поле «Курс» у формі не потрібне — воно лише дублювало назву.
 */
export function courseFromGroupName(name: string): number | null {
  const match = name.match(/[1-6]/)
  return match ? Number(match[0]) : null
}
