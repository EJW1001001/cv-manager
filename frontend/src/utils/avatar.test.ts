import { describe, expect, it } from 'vitest'

import { chartPalette } from '../theme/tokens'
import { avatarColor, initials } from './avatar'

describe('initials', () => {
  it('uses the first two words', () => {
    expect(initials('acme corp inc')).toBe('AC')
    expect(initials('  Globex ')).toBe('G')
    expect(initials('   ')).toBe('?')
  })
})

describe('avatarColor', () => {
  it('is deterministic and from the palette', () => {
    expect(avatarColor('Acme')).toBe(avatarColor('Acme'))
    expect(chartPalette).toContain(avatarColor('Acme'))
  })
})
