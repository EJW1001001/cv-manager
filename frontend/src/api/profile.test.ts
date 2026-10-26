import { describe, expect, it } from 'vitest'

import { resumePdfFilename } from './profile'

describe('resumePdfFilename', () => {
  it('uses the profile name', () => {
    expect(resumePdfFilename({ personal_information: { full_name: ' Jane Doe ' } })).toBe('Jane Doe CV.pdf')
  })

  it('falls back when the profile is missing or empty', () => {
    expect(resumePdfFilename(undefined)).toBe('Resume.pdf')
    expect(resumePdfFilename({ personal_information: { full_name: '' } })).toBe('Resume.pdf')
    expect(resumePdfFilename({})).toBe('Resume.pdf')
  })
})
