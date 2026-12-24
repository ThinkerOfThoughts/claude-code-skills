import type { AgentInfo, EngineInterface as Engine, Register, TurnUsage } from 'claude-code'

// Relative: written in the session's working folder, the one folder it is installed for.
const LOG = 'stepflow-log.txt'
const PANE = 'stepflow-question'
const QUESTION = 'Test question: red or blue?'
const AGENT = 'step-flow:stepper'
// Three steps, plus one replacement for an agent lost to a restart.
const MAX_SPAWNS = 4

type Stage = 'step1' | 'step2' | 'question' | 'step3' | 'done'
type Result = { step: number; agentId: string; at: string; prev: string; text: string }
type Flow = {
  id: string
  stage: Stage
  spawns: number
  running?: string
  results: Result[]
  answer?: string
}
type End = { reason: string; answer: string; usage?: TurnUsage }

// Module memory only: what this process started itself.
type Mem = { mine: Set<string>; early: Map<string, End>; spawning: number; asking: boolean }

async function now($: Engine) {
  return new Date(await $.clock.now()).toISOString()
}

// Never throws. Appends one line; $.fs has no append, so it is read and rewritten.
async function log($: Engine, by: string, text: string) {
  try {
    const line = `${await now($)} session=${await $.session.id()} by=${by} ${text}\n`
    for (let i = 0; i < 3; i++) {
      let version = 0
      let old = ''
      try {
        version = (await $.fs.stat(LOG)).version ?? 0
        old = await $.fs.read(LOG)
      } catch {
        // no log yet
      }
      if ((await $.fs.write(LOG, old + line, { ifVersion: version })).isSet) return
    }
  } catch {
    // a log that cannot be written must not break anything
  }
}

async function key($: Engine) {
  return `flow:${await $.session.id()}`
}
async function load($: Engine) {
  return (await $.store.get(await key($))) as Flow | undefined
}
async function save($: Engine, flow: Flow) {
  await $.store.set(await key($), flow)
}

async function runStep($: Engine, mem: Mem, by: string): Promise<string> {
  const flow = await load($)
  if (!flow || flow.stage === 'question' || flow.stage === 'done') return 'No step to run.'
  if (mem.spawning > 0) return 'An agent is already starting.'
  if (flow.spawns >= MAX_SPAWNS) {
    await log($, by, `refused: agent cap of ${MAX_SPAWNS} reached`)
    return 'Agent cap reached. Use /stepflow reset.'
  }
  const step = Number(flow.stage.slice(4))
  const last = flow.results.at(-1)?.text ?? ''
  const prompt =
    step === 1
      ? 'Name one animal. Reply with the animal name only.'
      : step === 2
        ? `Write one short rhyming line about this: ${last}`
        : `Write one sentence that uses "${flow.answer}". An earlier line, for context: ${last}`
  mem.spawning++
  try {
    flow.spawns++
    delete flow.running
    await save($, flow)
    const started = await $.agent.spawn({
      prompt,
      description: `step-flow step ${step}`,
      subagentType: AGENT,
      model: 'haiku',
    })
    if (started.deny !== undefined || started.agentId === undefined) {
      await log($, by, `step ${step} agent not started: ${started.deny ?? 'no agent id'}`)
      return `Step ${step} agent did not start.`
    }
    const id = started.agentId
    mem.mine.add(id)
    const current = await load($)
    if (current?.id !== flow.id) return 'The flow was reset meanwhile.'
    current.running = id
    await save($, current)
    await log($, by, `step ${step} agent started id=${id}`)
    const end = mem.early.get(id)
    if (end) await finished($, mem, id, end)
    return `Step ${step} agent started.`
  } catch (error) {
    await log($, by, `error starting step ${step}: ${String(error)}`)
    return `Step ${step} agent did not start: ${String(error)}`
  } finally {
    mem.spawning--
    if (mem.spawning === 0) mem.early.clear()
  }
}

async function finished($: Engine, mem: Mem, agentId: string, end: End) {
  const flow = await load($)
  if (!flow || flow.running !== agentId) return
  const step = Number(flow.stage.slice(4))
  delete flow.running
  const u = end.usage
  const tokens = u
    ? ` tokens: input=${u.input_tokens} output=${u.output_tokens} cache_write=${u.cache_creation_input_tokens} cache_read=${u.cache_read_input_tokens}`
    : ''
  const text = end.answer.trim()
  if (end.reason !== 'answer' || text === '') {
    await save($, flow)
    await log($, 'code', `step ${step} agent ended without an answer (${end.reason}); stopped${tokens}`)
    return
  }
  const prev = flow.results.at(-1)
  flow.results.push({
    step,
    agentId,
    at: await now($),
    prev: prev ? `step ${prev.step} agent ${prev.agentId}` : 'none',
    text,
  })
  flow.stage = step === 1 ? 'step2' : step === 2 ? 'question' : 'done'
  await save($, flow)
  await log($, 'code', `step ${step} done id=${agentId} result=${JSON.stringify(text)} now=${flow.stage}${tokens}`)
  // The spawn below must not wait on the one that is still unwinding.
  if (flow.stage === 'step2') $.clock.after(1, () => void runStep($, mem, 'code'))
  if (flow.stage === 'question') $.clock.after(1, () => void ask($, mem, 'code'))
}

async function answer($: Engine, mem: Mem, value: string, by: string) {
  const flow = await load($)
  if (!flow || flow.stage !== 'question') {
    await log($, by, 'answer ignored: the flow is not at the question')
    return
  }
  flow.answer = value
  flow.stage = 'step3'
  await save($, flow)
  await log($, by, `question answered ${JSON.stringify(value)}`)
  await runStep($, mem, 'code')
}

async function ask($: Engine, mem: Mem, by: string) {
  if (mem.asking) return
  mem.asking = true
  try {
    await log($, by, 'question dialog opened')
    const value = (await $.ui.ask(QUESTION, ['red', 'blue'])).trim()
    if (value === '') await log($, 'person or app', 'question closed with an empty answer; stopped')
    else await answer($, mem, value, 'person (dialog)')
  } catch (error) {
    await log($, 'person or app', `question closed without an answer; stopped (${String(error)})`)
  } finally {
    mem.asking = false
  }
}

function describe(flow: Flow | undefined) {
  if (!flow) return 'step-flow: no flow in this session. /stepflow start'
  return [
    `step-flow: stage ${flow.stage}${flow.stage === 'question' ? ' (waiting for your answer)' : ''}`,
    `agents started: ${flow.spawns}, recorded as running: ${flow.running ?? 'none'}`,
    ...flow.results.map(r => `step ${r.step} at ${r.at} agent ${r.agentId} after ${r.prev}: ${r.text}`),
    `answer: ${flow.answer ?? 'none'}`,
    `log: ${LOG}`,
  ].join('\n')
}

async function command($: Engine, mem: Mem, word: string, by: string): Promise<string> {
  const flow = await load($)
  if (word === '' || word === 'status') return describe(flow)
  if (word === 'reset') {
    await $.store.delete(await key($))
    await log($, by, 'flow reset')
    return 'step-flow: flow reset.'
  }
  if (word === 'start') {
    if (flow && flow.stage !== 'done') return `A flow is already open.\n${describe(flow)}`
    await save($, { id: String(await $.clock.now()), stage: 'step1', spawns: 0, results: [] })
    await log($, by, 'flow started')
    return runStep($, mem, by)
  }
  if (word !== 'continue' && word !== 'pane') {
    return 'Use /stepflow start, status, continue, pane or reset.'
  }
  if (!flow || flow.stage === 'done') return describe(flow)
  if (flow.stage === 'question') {
    if (word === 'pane') {
      await $.ui.open({ id: PANE, title: 'Step flow question' })
      await log($, by, 'question pane opened')
      return 'Question pane opened.'
    }
    if (mem.asking) return 'The question dialog is already open.'
    $.clock.after(1, () => void ask($, mem, by))
    return 'Asking again.'
  }
  if (word === 'pane') return 'The flow is not at the question.'
  if (flow.running !== undefined) {
    const live = (await $.agent.list()).some(
      (a: AgentInfo) => a.id === flow.running && ['pending', 'running', 'waiting'].includes(a.status),
    )
    if (live) return `The agent ${flow.running} is still running.`
    await log($, by, `agent ${flow.running} is gone without a result; replacing it`)
  }
  return runStep($, mem, by)
}

export const register: Register = on => {
  const mem: Mem = { mine: new Set(), early: new Map(), spawning: 0, asking: false }

  on('session.start', async ($, e, next) => {
    try {
      await $.command.register({
        name: 'stepflow',
        description: 'Test flow: start, status, continue, pane, reset',
        argumentHint: '[start|status|continue|pane|reset]',
        immediate: true,
      })
      await $.agent.register({
        name: 'stepper',
        description: 'Internal to the step-flow test mod. Not for delegation.',
        prompt: 'Answer with exactly one short sentence or the one word asked for. Use no tools.',
        tools: [],
        omitClaudeMd: true,
        model: 'haiku',
      })
      // A restart only shows where the flow stands. Nothing is started here.
      const flow = await load($)
      if (flow && flow.stage !== 'done') {
        $.ui.toast(`step-flow is stopped at ${flow.stage}. /stepflow status`)
        await log($, 'code', `session start: flow found at ${flow.stage}, nothing started`)
      }
    } catch (error) {
      await log($, 'code', `hook error in session.start: ${String(error)}`)
    }
    return next(e)
  })

  on('command.run', { command: 'stepflow' }, async ($, e) => {
    try {
      const word = e.args.trim().toLowerCase()
      return { text: await command($, mem, word, `person-or-caller (${e.origin?.kind})`) }
    } catch (error) {
      await log($, 'code', `hook error in command.run: ${String(error)}`)
      return { text: `step-flow error: ${String(error)}` }
    }
  })

  // Keep the step agent out of the model's list of agent types.
  on('agent.offer', { agent: AGENT }, () => ({ isOffered: false })).catch(($, e, next) => next(e))

  // Our agents' reports are recorded here, so the main model is not woken.
  on('agent.report', { subagentType: AGENT }, ($, e, next) =>
    mem.mine.has(e.agentId) || mem.spawning > 0
      ? { consumed: 'step-flow recorded this result' }
      : next(e),
  ).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const id = e.agentId
    if (id === undefined || (!mem.mine.has(id) && mem.spawning === 0)) return next(e)
    const end = { reason: e.reason, answer: e.answer, usage: e.usage }
    const out = await next(e)
    try {
      if (mem.mine.has(id)) await finished($, mem, id, end)
      else mem.early.set(id, end)
    } catch (error) {
      await log($, 'code', `hook error in turn.complete: ${String(error)}`)
    }
    return out
  }).catch(($, e, next) => next(e))

  // The gate. The matcher means the engine calls this for marked commands only.
  on('tool.call', { tool: 'Bash', command: /FLOWTEST-(GATED|CRASH|SLOW)/ }, async ($, e, next) => {
    if (e.command.includes('FLOWTEST-CRASH')) throw new Error('deliberate test crash')
    if (e.command.includes('FLOWTEST-SLOW')) {
      // Longer than the hook budget (10 s, or 40 s): the engine then asks .catch.
      await $.clock.sleep(60_000, { signal: next.signal })
      return { deny: 'step-flow: FLOWTEST-SLOW is always refused (the slow check ran to its end).' }
    }
    const flow = await load($)
    if (flow?.stage === 'done') {
      await log($, 'code', 'gate allowed a FLOWTEST-GATED call')
      return next(e)
    }
    const at = flow ? flow.stage : 'no flow'
    await log($, 'code', `gate refused a FLOWTEST-GATED call at ${at}`)
    return {
      deny: `step-flow: FLOWTEST-GATED is only allowed when the flow is finished. It is at: ${at}. Do not work around this.`,
    }
  }).catch(($, e, next) => {
    if (next.called) return next(e)
    void log($, 'code', `hook error in the gate: ${String(next.error.message ?? next.error)}; refused`)
    return { deny: 'step-flow: the check failed (error or time limit), so the call is refused.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, ($, e) => {
    const { Box, Text, Button, Input } = $.ui.resolve(e)
    const pick = async (value: string) => {
      if (value.trim() === '') return
      await $.ui.close({ id: PANE })
      await answer($, mem, value.trim(), 'person (pane)')
    }

    return (
      <Box flexDirection="column" gap={1}>
        <Text>{QUESTION}</Text>
        <Box gap={1}>
          <Button key="red" label="red" onPress={() => pick('red')} />
          <Button key="blue" label="blue" onPress={() => pick('blue')} />
        </Box>
        <Input key="other" label="Something else" submitLabel="Send" onSubmit={pick} />
      </Box>
    )
  })
}
