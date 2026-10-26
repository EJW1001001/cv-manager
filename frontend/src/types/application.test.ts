import { describe, expect, it } from 'vitest'

import { normalizeApplicationData } from './application'

describe('normalizeApplicationData', () => {
  it('coerces loosely-typed AI output into form fields', () => {
    expect(
      normalizeApplicationData({
        company: 'Acme',
        job: 'Intern',
        skills_have: ['Python', ' SQL ', ''],
        interest_level: '7.9',
        ats_score: '',
        keyword_match: 'n/a',
      }),
    ).toEqual({
      company: 'Acme',
      job_title: 'Intern',
      job_description: '',
      skills_have: 'Python, SQL',
      skills_missing: '',
      status: 'In Progress',
      job_url: '',
      interest_level: 7,
      notes: '',
      ats_score: null,
      keyword_match: 0,
    })
  })

  it('prefers job_title over job', () => {
    expect(normalizeApplicationData({ job_title: 'A', job: 'B' }).job_title).toBe('A')
  })
})
