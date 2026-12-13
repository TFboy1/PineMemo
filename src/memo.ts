import { UsersRound, Lightbulb, Box } from 'lucide-vue-next'

export const kinds = {
  person: { name: '人物', icon: UsersRound, hint: '姓名或称呼', prompt: '认识了谁？聊了什么、对方需要什么、约好了什么？' },
  exhibit: { name: '展品', icon: Box, hint: '展品或项目名', prompt: '记录展位号、产品特点或现场演示的亮点…' },
  idea: { name: '灵感', icon: Lightbulb, hint: '灵感主题', prompt: '有什么新想法？下一步可以怎么验证？' }
}
export type Kind = keyof typeof kinds
export type Task = {text: string; done: boolean}
export type Card = {kind: Kind; title: string; note: string; tasks: Task[]}
export type Memo = Card & {
  id: string; at: string; source: string; transcript: string; duration: number
  marks: number[]; revision: number; photo: boolean; status: 'pending' | 'ready' | 'silent' | 'failed' | 'filter_failed'
  highlights: {original:number; clips:{start:number; end:number; offset:number}[]} | null
}
export type Device = {connected: boolean; info: string; waiting: number; cloud: boolean; asr: boolean; filter: boolean; version: number[]}

export function calendarDay(value = new Date()) {
  return new Date(value.getTime() + 8 * 3600000).toISOString().slice(0, 10)
}
export function offset(day: string, amount: number) {
  return calendarDay(new Date(Date.parse(day + 'T12:00:00+08:00') + amount * 86400000))
}
export function clock(seconds: number) {
  return [Math.floor(seconds / 60), Math.floor(seconds % 60)].map(part => String(part).padStart(2, '0')).join(':')
}
export const endpoint = (row: Memo) => '/api/memories/' + row.id
export const photoUrl = (row: Memo) => endpoint(row) + '/photo?v=' + row.revision
export const fields = ({kind, title, note, tasks, revision}: Memo) => ({kind, title, note, tasks: tasks.map(item => ({...item})), revision})

export async function api<T>(path: string, method = 'GET', body?: unknown, token = ''): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: {'Content-Type': 'application/json', 'X-PineMemo': '1', ...(token ? {'X-Map-Key': token} : {})},
    body: body ? JSON.stringify(body) : undefined
  })
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    throw new Error(typeof detail === 'string' ? detail : '操作未完成，请检查内容长度或服务状态')
  }
  return response.json()
}

export function report(day: string, rows: Memo[]) {
  const sections = ['# 松忆 · ' + day, '', '共记录 ' + rows.length + ' 次，按时间排列。']
  for (const row of rows.slice().reverse()) {
    sections.push('', '## ' + row.at.slice(11, 16) + ' · ' + kinds[row.kind].name + '｜' + row.title, row.note || row.transcript)
    for (const item of row.tasks) sections.push('- [' + (item.done ? 'x' : ' ') + '] ' + item.text)
  }
  return sections.join('\n')
}

export function download(text: string, day: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }))
  link.download = '松忆-' + day + '.md'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
