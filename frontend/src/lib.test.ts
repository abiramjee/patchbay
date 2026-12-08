import { describe, expect, it } from 'vitest'
import { demoSearch, layout, tokenize } from './lib'

const chunk = (path: string, text: string) => ({ path, text, symbol: '', start: 1, end: 1 })

describe('demo search', () => {
  const chunks = [chunk('auth.py', 'def verify_password(password)'), chunk('chart.py', 'draw a chart')]
  it('splits identifiers', () => expect(tokenize('getUserName snake_case')).toEqual(['get', 'user', 'name', 'snake', 'case']))
  it('ranks the matching file first', () => expect(demoSearch(chunks, 'password')[0].path).toBe('auth.py'))
  it('returns nothing for no match', () => expect(demoSearch(chunks, 'zzzz')).toEqual([]))
})

describe('graph layout', () => {
  it('places imported files to the right', () => {
    const pos = layout(['a', 'b'], [{ source: 'a', target: 'b' }])
    expect(pos.get('b')!.x).toBeGreaterThan(pos.get('a')!.x)
  })
  it('terminates on cycles', () => {
    expect(layout(['a', 'b'], [{ source: 'a', target: 'b' }, { source: 'b', target: 'a' }]).size).toBe(2)
  })
})
