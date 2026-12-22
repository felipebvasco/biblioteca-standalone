import { describe, expect, it } from 'vitest'

import { formatTime, isTime } from '../utils/time'

describe('TimeField', () => {
  it('puts the colon in as the digits are typed', () => {
    expect(formatTime('8')).toBe('8')
    expect(formatTime('083')).toBe('08:3')
    expect(formatTime('0830')).toBe('08:30')
    expect(formatTime('08:30')).toBe('08:30')
    expect(formatTime('08300')).toBe('08:30')
    expect(formatTime('8h30')).toBe('83:0')
  })

  it('accepts only real 24-hour times', () => {
    expect(isTime('00:00')).toBe(true)
    expect(isTime('18:45')).toBe(true)
    expect(isTime('23:59')).toBe(true)
    expect(isTime('24:00')).toBe(false)
    expect(isTime('12:60')).toBe(false)
    expect(isTime('8:00')).toBe(false)
  })
})
