import { describe, expect, it } from 'vitest'

import { courseFromGroupName } from './groups'

describe('courseFromGroupName', () => {
  it('бере курс із першої цифри назви', () => {
    expect(courseFromGroupName('124')).toBe(1)
    expect(courseFromGroupName('224')).toBe(2)
    expect(courseFromGroupName('КН-321')).toBe(3)
    expect(courseFromGroupName('ПЗ-321')).toBe(3)
    expect(courseFromGroupName('КН-421')).toBe(4)
    expect(courseFromGroupName('326,326сх група')).toBe(3)
  })

  it('повертає null, якщо цифри немає', () => {
    expect(courseFromGroupName('Група')).toBeNull()
    expect(courseFromGroupName('')).toBeNull()
  })
})
