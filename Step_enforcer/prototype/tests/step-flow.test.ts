import { expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'

declare const console: { log: (text: string) => void }

// Stands for the engine beneath the mod. Nothing real is spawned or written.
function world(on: On, seed: Record<string, unknown> = {}) {
  const seen = { spawned: [] as string[], log: '', asked: 0, live: [] as string[] }
  const clock = mock.clock(on)
  mock.store(on, seed)
  on('session.id', () => ({ value: 'S1' }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: { command: 'stepflow' } }))
  on('agent.register', () => ({ value: { agent: 'step-flow:stepper' } }))
  on('agent.list', () => ({ value: seen.live.map(id => ({ id, status: 'running' })) as never }))
  on('ui.toast', () => ({ value: undefined }))
  on('fs.stat', () => ({ value: { kind: 'file', size: 0, mtimeMs: 0, isLink: false, version: 1 } }))
  on('fs.read', () => ({ value: seen.log }))
  on('fs.write', (_, e) => {
    seen.log = e.text
    return { value: { isSet: true, version: 1 } }
  })
  on('agent.spawn', (_, e) => {
    seen.spawned.push(e.prompt)
    return { model: 'haiku', agentId: `a${seen.spawned.length}` }
  })
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('tool.call', { tool: 'AskUserQuestion' }, (_, e) => {
    seen.asked++
    const question = e.questions[0]!.question
    return { result: { questions: e.questions, answers: { [question]: 'blue' } } }
  })
  on('tool.call', { tool: 'Bash' }, () => ({ result: { stdout: 'ran', stderr: '' } }))
  return { seen, clock }
}

const done = (agentId: string, answer: string) => ({
  agentId,
  answer,
  reason: 'answer' as const,
  durationMs: 1,
  isAborted: false,
  turnId: `t-${agentId}`,
})
const bash = (command: string) => ({ tool: 'Bash' as const, command })

// The test kit drops the agent id a stand-in spawn answers (only the real engine
// sets it), so the step-to-step chain cannot be tested here. Test it live.
test('start spawns step 1 only, and the gate is closed', async ($, on) => {
  const { seen, clock } = world(on)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  expect(seen.spawned).toHaveLength(0)
  expect((await $.tool.call(bash('echo FLOWTEST-GATED'))).deny).toMatch(/no flow/)
  await $.command.run({ command: 'stepflow', args: 'start' } as never)
  expect(seen.spawned).toHaveLength(1)
  await $.turn.complete(done('other', 'zebra'))
  await clock.advance(5)
  expect(seen.spawned).toHaveLength(1)
})

test('a finished flow opens the gate', async ($, on) => {
  world(on, { 'flow:S1': { id: '1', stage: 'done', spawns: 3, results: [] } })
  expect((await $.tool.call(bash('echo FLOWTEST-GATED'))).deny).toBeUndefined()
})

test('the dialog answer reaches step 3', async ($, on) => {
  const { seen, clock } = world(on, {
    'flow:S1': { id: '1', stage: 'question', spawns: 2, results: [] },
  })
  await $.command.run({ command: 'stepflow', args: 'continue' } as never)
  await clock.advance(5)
  expect(seen.asked).toBe(1)
  expect(seen.spawned[0]).toMatch(/blue/)
})

test('crash is refused, an unmarked call passes', async ($, on) => {
  const { seen, clock } = world(on)
  expect((await $.tool.call(bash('echo FLOWTEST-CRASH'))).deny).toMatch(/check failed/)
  await clock.settle()
  expect((await $.tool.call(bash('echo hello'))).deny).toBeUndefined()
  expect(seen.log).toMatch(/hook error in the gate/)
})

test('a check over the hook budget is refused', { timeoutMs: 58_000 }, async ($, on) => {
  world(on)
  const from = Date.now()
  expect((await $.tool.call(bash('echo FLOWTEST-SLOW'))).deny).toMatch(/check failed/)
  console.log(`slow check refused after ${Date.now() - from} ms`)
})

test('after a restart nothing starts until continue', async ($, on) => {
  const { seen } = world(on, {
    'flow:S1': { id: '1', stage: 'step2', spawns: 2, running: 'lost', results: [] },
  })
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  expect(seen.spawned).toHaveLength(0)
  const status = await $.command.run({ command: 'stepflow', args: 'status' } as never)
  expect(status.text).toMatch(/stage step2/)
  await $.command.run({ command: 'stepflow', args: 'continue' } as never)
  expect(seen.spawned).toHaveLength(1)
})

test('continue starts no second agent while one runs', async ($, on) => {
  const { seen } = world(on, {
    'flow:S1': { id: '1', stage: 'step1', spawns: 1, running: 'x', results: [] },
  })
  seen.live.push('x')
  await $.command.run({ command: 'stepflow', args: 'continue' } as never)
  expect(seen.spawned).toHaveLength(0)
})

test('the pane takes typed text', async ($, on) => {
  const { seen } = world(on, {
    'flow:S1': { id: '1', stage: 'question', spawns: 2, results: [] },
  })
  on('ui.close', () => ({ value: undefined }))
  const ui = await $.ui.mount({
    plugin: 'step-flow',
    surface: 'desktop',
    component: 'Pane',
    requestId: 'stepflow-question',
    props: {
      title: 'q',
      isFocused: true,
      bodyColumns: 40,
      placement: 'dock',
      scroll: { offset: 0, bodyRows: 20 },
      view: {},
    },
  })
  await ui.input({ key: 'other', text: 'green', kind: 'submit' })
  expect(seen.spawned[0]).toMatch(/green/)
  await ui.unmount()
})
