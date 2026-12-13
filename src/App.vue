<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  ArrowRight, BookOpenText, CalendarDays, Check, ChevronLeft, ChevronRight, CircleCheck,
  ClipboardCheck, Compass, Download, History, ListChecks, Mic, NotebookPen, Plus, Radio,
  Search, Settings2, Sparkles, UsersRound, WifiOff
} from 'lucide-vue-next'
import Modal from './Modal.vue'
import Editor from './Editor.vue'
import Scene from './Scene.vue'
import { api, calendarDay, clock, download, endpoint, fields, kinds, offset, photoUrl, report,
  type Device, type Kind, type Memo } from './memo'

const pages = {
  timeline: {title:'时间线', icon: History},
  people: {title:'人物册', icon: UsersRound},
  finds: {title:'展品与灵感', icon: Compass},
  tasks: {title:'待跟进', icon: ListChecks},
  report: {title:'每日复盘', icon: BookOpenText}
}
type Page = keyof typeof pages
const page = ref<Page>('timeline')
const today = ref(calendarDay())
const day = ref(today.value)
const filter = ref<Kind | 'all'>('all')
const records = ref<Memo[]>([])
const device = ref<Device>({connected:false, info:'正在连接', waiting:0, cloud:false, asr:false, filter:false, version:[]})
const token = ref('')
const dialog = ref<'editor' | 'search' | 'settings' | ''>('')
const editor = ref<{row?: Memo; kind: Kind}>({kind:'person'})
const query = ref('')
const hits = ref<string[]>([])
const answer = ref('')
const synthesis = ref('')
const searched = ref(false)
const pending = ref(false)
const error = ref('')
const failed = ref(false)
const message = ref('')
const completed = ref(false)
const dateLabel = computed(() => new Date(day.value + 'T12:00:00+08:00').toLocaleDateString('zh-CN',
  {year:'numeric', month:'long', day:'numeric', weekday:'long', timeZone:'Asia/Shanghai'}))
const byDay = computed(() => records.value.filter(row => row.at.startsWith(day.value)))
const dayMode = computed(() => page.value === 'timeline' || page.value === 'report')
const visible = computed(() => {
  if (page.value === 'people') return records.value.filter(row => row.kind === 'person')
  const list = page.value === 'finds' ? records.value.filter(row => row.kind !== 'person') : byDay.value
  return list.filter(row => filter.value === 'all' || row.kind === filter.value)
})
const tasks = computed(() => records.value.flatMap(row => row.tasks.map((task,index) => ({row,task,index}))))
const todo = computed(() => tasks.value.filter(item => !item.task.done))
const taskList = computed(() => page.value === 'tasks' ? tasks.value.filter(item => item.task.done === completed.value) : todo.value.slice(0,4))
const week = computed(() => {
  const start = (new Date(day.value + 'T12:00:00Z').getUTCDay() + 6) % 7
  return Array.from('一二三四五六日', (title,index) => {
    const date = offset(day.value,index-start)
    return {title,date,has:records.value.some(row => row.at.startsWith(date))}
  })
})
const found = computed(() => hits.value.map(id => records.value.find(row => row.id === id)).filter((row): row is Memo => !!row))
const targetDay = computed(() => dayMode.value ? day.value : today.value)
const dailyText = computed(() => report(day.value,byDay.value) + (synthesis.value ? '\n\n## MAP 复盘\n' + synthesis.value : ''))
let refreshTimer = 0
let toastTimer = 0

function toast(text: string) {
  message.value = text
  clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => message.value = '', 3200)
}
async function refresh(force = false) {
  try {
    const state = await api<Device>('/api/status')
    if (force || String(state.version) !== String(device.value.version)) {
      records.value = await api<Memo[]>('/api/memories')
      synthesis.value = ''
    }
    device.value = state
    failed.value = false
    if (day.value === today.value && calendarDay() !== today.value) selectDay(calendarDay())
    today.value = calendarDay()
  } catch { failed.value = true }
}
async function monitor() {
  await refresh()
  refreshTimer = window.setTimeout(monitor, 4000)
}
function keydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && !dialog.value) {
    event.preventDefault()
    openSearch()
  }
}
onMounted(() => { monitor(); window.addEventListener('keydown', keydown) })
onUnmounted(() => { clearTimeout(refreshTimer); clearTimeout(toastTimer); window.removeEventListener('keydown', keydown) })
function selectDay(value: string) {
  if (!value) return
  day.value = value
  filter.value = 'all'
  synthesis.value = ''
}
function navigate(next: Page) {
  page.value = next
  filter.value = 'all'
  completed.value = false
  window.scrollTo(0,0)
}
function show(row?: Memo, kind?: Kind) {
  editor.value = {row, kind:row?.kind || kind || (filter.value !== 'all' ? filter.value : page.value === 'finds' ? 'exhibit' : 'person')}
  dialog.value = 'editor'
}
function changed() {
  dialog.value = ''
  filter.value = 'all'
  refresh(true)
  toast('记忆库已更新')
}
async function toggle(row: Memo, index: number) {
  const updated = fields(row)
  updated.tasks[index].done = !updated.tasks[index].done
  try {
    await api(endpoint(row), 'PUT', updated)
    await refresh(true)
    toast(updated.tasks[index].done ? '已完成跟进' : '已恢复待办')
  } catch (reason) { toast(String(reason)); await refresh(true) }
}
function openSearch() {
  error.value = ''
  searched.value = false
  query.value = ''
  hits.value = []
  answer.value = ''
  dialog.value = 'search'
}
async function recall(mode: 'ask' | 'search' | 'report') {
  error.value = ''
  if (pending.value || (mode !== 'report' && !query.value.trim())) return
  if (mode !== 'search') {
    if (!token.value && !device.value.cloud) {
      error.value = '请先在「设备与设置」配置个人 MAP Key'
      if (mode === 'report') toast(error.value)
      return
    }
    if (!confirm(mode === 'report' ? '将当天记忆的文字发送给 MAP 生成复盘？' : '将问题和最多 6 条匹配记忆的文字发送给 MAP？')) return
  }
  pending.value = true
  const originalDay = day.value
  try {
    const result = await api<{ids:string[];answer?:string}>('/api/recall','POST',
      {mode,question:query.value,day:day.value}, mode === 'search' ? '' : token.value)
    if (mode === 'report') {
      if (day.value === originalDay) synthesis.value = result.answer || ''
    } else {
      hits.value = result.ids
      answer.value = result.answer || ''
      searched.value = true
    }
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '暂时无法查询'
    if (mode === 'report') toast(error.value)
  } finally { pending.value = false }
}
</script>

<template>
  <aside>
    <div class="brand"><img src="/pine.svg" alt=""/><b>松忆</b><span>PineMemo</span></div>
    <nav aria-label="记忆库">
      <button v-for="(section,key) in pages" :key="key" :class="{active:page === key}" :aria-current="page === key ? 'page' : undefined" @click="navigate(key)">
        <component :is="section.icon"/>{{ section.title }}<b v-if="key === 'tasks' && todo.length">{{ todo.length }}</b>
      </button>
    </nav>
    <button class="connection" @click="dialog = 'settings'">
      <span class="signal" :class="{online:device.connected && !failed}"><Radio/></span>
      <span><b>PineaCAM</b><small>{{ failed ? '服务离线' : device.info }}</small></span><ChevronRight/>
    </button>
    <button class="settings" @click="dialog = 'settings'"><Settings2/>设备与设置</button>
  </aside>
  <main>
    <header class="top">
      <button class="mobile-brand" aria-label="设备与设置" @click="dialog = 'settings'"><img src="/pine.svg" alt=""/></button>
      <h1>{{ pages[page].title }}</h1>
      <span class="spacer"></span>
      <button class="search" aria-label="搜索记忆" @click="openSearch"><Search/><span>搜索记忆，或问一句…</span><kbd>Ctrl K</kbd></button>
      <button class="primary" @click="show()"><Plus/>记一笔</button>
    </header>
    <p v-if="failed" role="alert" class="notice"><WifiOff/>电脑端服务未连接，正在重试。</p>
    <div v-if="dayMode" class="hero">
      <Scene/>
      <div class="hero-content">
        <div class="line date">
          <label class="calendar"><CalendarDays/>{{ dateLabel }}<input type="date" aria-label="选择日期" :value="day" :max="today" @change="selectDay(($event.target as HTMLInputElement).value)"/></label>
          <button class="icon" aria-label="前一天" @click="selectDay(offset(day,-1))"><ChevronLeft/></button>
          <button class="icon" aria-label="后一天" :disabled="day >= today" @click="selectDay(offset(day,1))"><ChevronRight/></button>
        </div>
        <h2>{{ page === 'report' ? '一天的收获' : day === today ? '今日记忆' : '往日记忆' }}</h2>
        <div class="counts">
          <span v-for="(item,key) in kinds" :key="key"><component :is="item.icon"/>{{ item.name }} <strong>{{ byDay.filter(row => row.kind === key).length }}</strong></span>
        </div>
      </div>
    </div>

    <div class="layout" :class="{wide:!dayMode}">
      <section v-if="page === 'report'" class="stack">
        <div class="section-head wrap">
          <h2>收获清单</h2><span class="spacer"></span>
          <button class="secondary" :disabled="pending || !byDay.length" @click="recall('report')"><Sparkles/>{{ pending ? '整理中…' : 'MAP 复盘' }}</button>
          <button class="secondary" :disabled="!byDay.length" @click="download(dailyText,day)"><Download/>导出 Markdown</button>
        </div>
        <div v-if="synthesis" class="box"><h3>MAP 复盘</h3><p class="copy">{{ synthesis }}</p></div>
        <div v-if="byDay.length" class="box report">
          <button v-for="(row,index) in byDay" :key="row.id" @click="show(row)">
            <small>[{{ index+1 }}] {{ row.at.slice(11,16) }} · {{ kinds[row.kind].name }}</small>
            <h3>{{ row.title }}</h3>
            <p class="copy">{{ row.note || row.transcript || '尚未补充文字' }}</p>
            <p v-for="(item,number) in row.tasks" :key="number">{{ item.done ? '☑' : '☐' }} {{ item.text }}</p>
          </button>
        </div>
        <div v-else class="empty"><BookOpenText/><h3>当天还没有记录</h3><button class="text-button" @click="show()">写下第一笔<ArrowRight/></button></div>
      </section>
      <section v-else-if="page !== 'tasks'">
        <div class="section-head">
          <div v-if="page !== 'people'" class="tabs">
            <button :class="{chosen:filter === 'all'}" @click="filter='all'">全部</button>
            <template v-for="(item,key) in kinds" :key="key">
              <button v-if="page !== 'finds' || key !== 'person'" :class="{chosen:filter === key}" @click="filter=key">{{ item.name }}</button>
            </template>
          </div>
          <h2 v-else>遇见的人</h2>
          <small>共 {{ visible.length }} 条</small>
        </div>
        <div v-if="visible.length" :class="page === 'timeline' ? 'timeline' : 'gallery'">
          <button v-for="row in visible" :key="row.id" class="event" @click="show(row)">
            <time v-if="page === 'timeline'">{{ row.at.slice(11,16) }}</time>
            <div class="sheet">
              <img v-if="row.photo" :src="photoUrl(row)" :alt="row.title" loading="lazy"/>
              <div v-else-if="page !== 'timeline'" class="placeholder" :class="row.kind"><component :is="kinds[row.kind].icon"/></div>
              <div class="event-body">
                <div class="line meta"><span class="tag" :class="row.kind"><component :is="kinds[row.kind].icon"/>{{ kinds[row.kind].name }}</span>
                  <small>{{ page === 'timeline' ? row.source : row.at.slice(0,10) }}</small>
                  <small v-if="row.duration" class="line"><Mic/>{{ row.highlights && row.status === 'ready' ? '精选 ' : '' }}{{ clock(row.duration) }}</small>
                </div>
                <h3>{{ row.title }}</h3>
                <p v-if="row.status === 'pending'">{{ row.highlights ? '正在本地转写并筛选重点…' : '正在本地转写…' }}</p>
                <p v-else-if="row.highlights && row.status !== 'ready'">处理未完成，录音暂存中，点击重试</p>
                <p v-else>{{ row.note || row.transcript || (row.duration ? '点击回听录音' : row.highlights ? '未筛出重点，未保留录音' : '点击补充关键信息') }}</p>
                <small v-if="row.tasks.some(task => !task.done)" class="follow"><ClipboardCheck/>{{ row.tasks.filter(task => !task.done).length }} 项待跟进</small>
              </div>
            </div>
          </button>
        </div>
        <div v-else-if="page === 'timeline' && filter === 'all'" class="start box">
          <div class="line"><span class="tile"><NotebookPen/></span><h3>记下今天的第一件事</h3></div>
          <p>在松果上点选模式自动记录，或从这里开始一条手记。</p>
          <button v-for="(item,key) in kinds" :key="key" @click="show(undefined,key)">
            <span class="tile" :class="key"><component :is="item.icon"/></span>
            <span><b>{{ ['认识新朋友','收藏展品','捕捉灵感'][Object.keys(kinds).indexOf(key)] }}</b>
              <small>{{ key === 'person' ? '留影、交流要点和下次联系' : key === 'exhibit' ? '展台、产品亮点和体验' : '刚冒出来的想法或语音备忘' }}</small></span>
            <Plus/>
          </button>
        </div>
        <div v-else class="empty"><NotebookPen/><h3>这里还没有记忆</h3><button class="text-button" @click="show()">添加一条<ArrowRight/></button></div>
      </section>

      <div v-if="dayMode || page === 'tasks'" class="stack">
        <section v-if="dayMode" class="box calendar-box">
          <div class="section-head"><h3>记忆日历</h3><button class="text-button" @click="selectDay(today)">今天</button></div>
          <div class="week"><button v-for="item in week" :key="item.date" :disabled="item.date>today" :class="{current:item.date===day, dotted:item.has}" @click="selectDay(item.date)">
            <small>{{ item.title }}</small><span>{{ Number(item.date.slice(-2)) }}</span>
          </button></div>
        </section>
        <section class="box task-panel">
          <div class="section-head">
            <div v-if="page === 'tasks'" class="tabs">
              <button :class="{chosen:!completed}" @click="completed=false">待跟进 {{ todo.length }}</button>
              <button :class="{chosen:completed}" @click="completed=true">已完成 {{ tasks.length-todo.length }}</button>
            </div>
            <template v-else>
              <h3>待跟进 <small>{{ todo.length }}</small></h3>
              <button class="text-button" @click="navigate('tasks')">全部<ChevronRight/></button>
            </template>
          </div>
          <div v-for="{task,row,index} in taskList" :key="row.id + ':' + index" class="task">
            <button class="tick" :class="{done:task.done}" :aria-label="task.done ? '恢复待办' : '标为完成'" @click="toggle(row,index)"><Check v-if="task.done"/></button>
            <button @click="show(row)">{{ task.text }}<small>{{ row.title }} · {{ row.at.slice(5,10) }}</small></button>
          </div>
          <div v-if="!taskList.length" class="task-empty"><CircleCheck/><span>{{ completed ? '还没有已完成的事项' : '暂时没有待跟进事项' }}</span></div>
        </section>
        <button v-if="page === 'timeline'" class="recap" @click="navigate('report')"><BookOpenText/>查看每日复盘<span class="spacer"></span><ArrowRight/></button>
      </div>
    </div>
  </main>

  <Editor v-if="dialog === 'editor'" v-bind="editor" :day="targetDay" :token="token" :cloud="device.cloud" @changed="changed" @close="dialog=''"/>
  <Modal v-if="dialog === 'settings'" title="设备与设置" @close="dialog=''">
    <div class="modal-body stack">
      <h3>PineaCAM · {{ failed ? '电脑服务离线' : device.info }}</h3>
      <p>征得同意后，在松果上点选模式即开始录音。人物模式自动抓拍并选一张人像，展品模式保留清晰画面，灵感模式只录音。点「结束保存」后等待同步。</p>
      <p>设备端待同步 {{ device.waiting }} 条 · {{ device.asr ? '本地语音模型已就绪' : '转写模型未就绪，仍可播放录音' }}</p>
      <p>新的人物、展品录音同步后由本机 Qwen 筛选，只保留重点音频与对应文字。手动标记优先保留。灵感录音保持完整。不会自动上传到云端。</p>
      <small v-if="!device.filter">本地筛选模型未就绪，原音会暂存，安装模型后请重试。</small>
      <label class="field">MAP 个人 API Key（可选）
        <input type="password" autocomplete="off" v-model.trim="token" :placeholder="device.cloud ? '电脑端已配置密钥' : '仅在当前页面内存中使用'"/>
      </label>
      <small>只有在你确认后，MAP 整理、问答或复盘才会发送所选资料，可能消耗额度。刷新页面会清空手填密钥。</small>
      <button class="primary" @click="dialog=''">完成</button>
    </div>
  </Modal>
  <Modal v-if="dialog === 'search'" title="检索记忆" @close="dialog=''">
    <div class="modal-body stack">
      <form class="line" @submit.prevent="recall('search')">
        <input v-model="query" maxlength="300" placeholder="今天答应了谁发资料？" aria-label="问题或关键词" autofocus/>
        <button class="primary" :disabled="pending || !query.trim()"><Search/>搜索</button>
      </form>
      <div class="line wrap"><button class="secondary" @click="recall('ask')" :disabled="pending || !query.trim()"><Sparkles/>问 MAP</button><small>默认在本机跨日期查找</small></div>
      <p v-if="error" role="alert" class="danger">{{ error }}</p>
      <p v-if="pending">正在查找…</p>
      <p v-else-if="answer" class="copy">{{ answer }}</p>
      <p v-else-if="searched && !found.length">没找到，试试名字、展品名或「待跟进」。</p>
      <button v-for="(row,index) in found" :key="row.id" class="result" @click="show(row)">
        <small>[{{ index+1 }}] · {{ row.at.slice(0,16).replace('T',' ') }}</small>
        <h3>{{ row.title }}</h3><p>{{ row.note || row.transcript }}</p>
      </button>
    </div>
  </Modal>
  <div class="toast" v-if="message" role="status">{{ message }}</div>
</template>
