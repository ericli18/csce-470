import assert from 'node:assert/strict'
import test from 'node:test'
import { mergePapers, readSavedPapers, SAVED_PAPERS_KEY } from '../src/lib/saved-papers.ts'

const item = (pmid, title = 'Paper') => ({
  alertId: 1, alertQuery: 'heart', paper: {
    pmid, title, date: '2026-11-27', score: 1, url: `https://pubmed.ncbi.nlm.nih.gov/${pmid}/`,
    pub_types: [], abstract: 'Abstract', journal: null, keywords: [], mesh: [], n_authors: null, doi: null,
  },
})

test('saved papers remain available when their feed disappears', () => {
  const paper = item('123')
  const storage = { getItem: (key) => key === SAVED_PAPERS_KEY ? JSON.stringify([paper]) : null }
  assert.deepEqual(mergePapers([], readSavedPapers(storage), () => true), [paper])
})

test('current feed metadata takes precedence over saved copies', () => {
  assert.deepEqual(mergePapers([item('123', 'Current')], [item('123', 'Older')], () => true), [item('123', 'Current')])
})

test('saved copies that are no longer starred or archived are dropped', () => {
  const stillSaved = new Set(['2'])
  assert.deepEqual(
    mergePapers([item('3')], [item('1'), item('2')], (pmid) => stillSaved.has(pmid)).map((i) => i.paper.pmid),
    ['3', '2'],
  )
})

test('invalid or inaccessible storage does not crash the app', () => {
  assert.deepEqual(readSavedPapers({ getItem: () => '{broken' }), [])
  assert.deepEqual(readSavedPapers({ getItem: () => { throw new Error('denied') } }), [])
  assert.deepEqual(readSavedPapers({ getItem: () => JSON.stringify([null, { paper: {} }]) }), [])
})
