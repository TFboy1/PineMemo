<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { Camera, Check, ImagePlus, Mic, Plus, Sparkles, Square, Trash2, X } from 'lucide-vue-next'
import Modal from './Modal.vue'
import { api, clock, endpoint, fields, kinds, photoUrl, type Card, type Memo, type Kind } from './memo'

const props = defineProps<{ row?: Memo; kind: Kind; day: string; token: string; cloud: boolean }>()
const emit = defineEmits<{ close: []; changed: []; settings: [] }>()
const entry = reactive(props.row ? fields(props.row) : {kind: props.kind, title: '', note: '', tasks: [], revision: 0} as Card & {revision: number})
const image = ref('')
const photo = computed(() => image.value || (props.row?.photo && !removePhoto.value ? photoUrl(props.row) : ''))
const removePhoto = ref(false)
const removeAudio = ref(false)
const player = ref<HTMLAudioElement>()
const error = ref('')
const busy = ref(false)
const includePhoto = ref(false)
const recording = ref(false)
const duration = ref(0)
const audioData = ref('')
const preview = ref('')
const action = ref('')
let recorder: MediaRecorder | undefined
let timer = 0
let discarded = false

function choosePhoto(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  input.value = ''
  if (file.size > 10 * 1024 * 1024) {
    error.value = '请选择小于 10 MB 的照片'
    return
  }
  const reader = new FileReader()
  reader.onload = () => { image.value = String(reader.result); removePhoto.value = false; error.value = '' }
  reader.onerror = () => { error.value = '读取照片失败' }
  reader.readAsDataURL(file)
}
function addTask() {
  if (!action.value.trim()) return
  entry.tasks.push({text: action.value.trim(), done: false})
  action.value = ''
}
function jump(seconds: number) {
  if (!player.value) return
  player.value.currentTime = Math.max(0, seconds)
  player.value.play().catch(() => { error.value = '请先点击播放录音' })
}
async function record() {
  if (recording.value) { recorder?.stop(); return }
  error.value = ''
  busy.value = true
  let stream: MediaStream | undefined
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: true})
    if (discarded) { stream.getTracks().forEach(track => track.stop()); return }
    const capture = new MediaRecorder(stream)
    recorder = capture
    const chunks: Blob[] = []
    capture.ondataavailable = event => chunks.push(event.data)
    capture.onstop = async () => {
      clearInterval(timer)
      capture.stream.getTracks().forEach(track => track.stop())
      recording.value = false
      if (discarded) return
      busy.value = true
      try {
        const blob = new Blob(chunks, { type: capture.mimeType })
        const context = new OfflineAudioContext(1, 1, 16000)
        const decoded = await context.decodeAudioData(await blob.arrayBuffer())
        const samples = decoded.getChannelData(0)
        if (samples.length < 4000) throw new Error()
        const pcm = Int16Array.from(samples, sample => Math.round(Math.min(1, Math.max(-1, sample)) * 32767))
        const bytes = new Uint8Array(pcm.buffer)
        const parts = []
        for (let offset = 0; offset < bytes.length; offset += 16384) parts.push(String.fromCharCode(...bytes.subarray(offset, offset + 16384)))
        audioData.value = btoa(parts.join(''))
        preview.value = URL.createObjectURL(blob)
      } catch { error.value = '录音过短或无法解码，请重新录制' }
      finally { busy.value = false }
    }
    capture.start()
    recording.value = true
    duration.value = 0
    timer = window.setInterval(() => { if (++duration.value >= 300 && capture.state === 'recording') capture.stop() }, 1000)
  } catch {
    stream?.getTracks().forEach(track => track.stop())
    error.value = '无法录音，请确认已授权浏览器使用麦克风'
  } finally { busy.value = false }
}
onBeforeUnmount(() => {
  discarded = true
  clearInterval(timer)
  if (recorder?.state === 'recording') recorder.stop()
  if (preview.value) URL.revokeObjectURL(preview.value)
})

async function perform(job: () => Promise<unknown>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await job() }
  catch (reason) { error.value = reason instanceof Error ? reason.message : '未能完成操作' }
  finally { busy.value = false }
}
function save() {
  if (recording.value || busy.value) return
  addTask()
  if ((removeAudio.value || removePhoto.value) && !confirm('保存后将删除已移除的原始素材，继续吗？')) return
  perform(async () => {
    await api(props.row ? endpoint(props.row) : '/api/memories', props.row ? 'PUT' : 'POST', {
      ...entry, photo_data: image.value.split(',')[1] || '', audio_data: audioData.value,
      remove_photo: removePhoto.value, remove_audio: removeAudio.value, day: props.day
    })
    emit('changed')
  })
}
function remove() {
  const row = props.row
  if (!row || !confirm('确定删除这条记忆、照片和录音？此操作无法撤销。')) return
  perform(async () => { await api(endpoint(row) + '?revision=' + row.revision, 'DELETE'); emit('changed') })
}
function organize() {
  if (!props.token && !props.cloud) { error.value = '请先在「设备与设置」配置个人 MAP Key'; return }
  if (!confirm('将已保存的文字' + (includePhoto.value ? '及原照片' : '') + '发送给 MAP 整理？不会发送录音。结果会替换当前标题和摘要，保存后才生效。')) return
  perform(async () => {
    const {suggestion} = await api<{suggestion?: Card}>('/api/recall', 'POST',
      {mode: 'organize', key: props.row?.id, include_photo: includePhoto.value}, props.token)
    if (!suggestion) throw new Error('记录已变更，请重新打开')
    entry.title = suggestion.title || entry.title
    entry.note = suggestion.note || entry.note
    for (const task of suggestion.tasks) if (!entry.tasks.some(item => item.text === task.text)) entry.tasks.push(task)
  })
}
function close() {
  if (recording.value && !confirm('关闭将丢弃这段录音，继续吗？')) return
  if (!busy.value) emit('close')
}
</script>

<template>
  <Modal :title="row ? '记忆详情' : '记一笔 · ' + day" @close="close">
    <form @submit.prevent="save">
      <div class="modal-body stack">
        <div class="switch">
          <button v-for="(item, key) in kinds" :key="key" type="button" :class="{active: entry.kind === key}" @click="entry.kind = key">
            <component :is="item.icon" />{{ item.name }}
          </button>
        </div>
        <div v-if="photo" class="picture">
          <img :src="photo" alt="记录照片" />
          <button type="button" class="icon" aria-label="移除照片" @click="image = ''; removePhoto = !!row?.photo; includePhoto = false"><X/></button>
        </div>
        <div class="line wrap">
          <label class="secondary file"><ImagePlus />{{ photo ? '替换照片' : '添加照片' }}
            <input type="file" accept="image/png,image/jpeg,image/webp" @change="choosePhoto"/>
          </label>
          <button v-if="!row && !preview" type="button" class="secondary" :class="{danger: recording}" :disabled="busy" @click="record">
            <template v-if="recording"><Square/>停止 {{ clock(duration) }}</template>
            <template v-else><Mic/>录语音</template>
          </button>
          <small v-if="row">{{ row.at.slice(0,16).replace('T',' ') }} · {{ row.source }}</small>
        </div>
        <small v-if="!row">拍照或录音前请征得对方同意。电脑单段最长 5 分钟。{{ entry.kind === 'idea' ? '灵感保留完整录音。' : '保存后自动筛选，只保留重点原声与文字。' }}</small>
        <small v-if="row?.highlights && row.status === 'ready'">
          原录音 {{ clock(row.highlights.original) }} · {{ row.duration ? '保留 ' + row.highlights.clips.length + ' 段重点，共 ' + clock(row.duration) : '未保留音频' }}
        </small>
        <div v-if="preview || (row?.duration && row.status !== 'pending')" class="stack tight">
          <audio ref="player" controls preload="metadata" :src="preview || (row && endpoint(row) + '/audio')"></audio>
          <div v-if="row?.highlights?.clips.length" class="line wrap">
            <button v-for="clip in row.highlights.clips" :key="clip.offset" type="button" class="tag person" @click="jump(clip.offset)">
              原 {{ clock(clip.start) }}–{{ clock(clip.end) }}
            </button>
          </div>
          <div v-if="row?.marks.length" class="line wrap">
            <button v-for="mark in row.marks" :key="mark" type="button" class="tag idea" @click="jump(mark - 4)">标记 {{ clock(mark) }}</button>
          </div>
          <label v-if="row" class="line caption"><input type="checkbox" v-model="removeAudio"/>保留文字，删除录音</label>
          <button v-else type="button" class="text-button" @click="audioData = ''; preview = ''">移除录音</button>
        </div>
        <label class="field">{{ kinds[entry.kind].hint }}
          <input v-model.trim="entry.title" :required="!!row" maxlength="120" placeholder="写个方便找回的名字"/>
        </label>
        <label class="field">关键内容
          <textarea v-model="entry.note" maxlength="12000" rows="4" :placeholder="kinds[entry.kind].prompt"></textarea>
        </label>
        <details v-if="row?.transcript"><summary>{{ row.highlights ? '查看重点原话' : '查看本地转写原文' }}</summary><p class="copy">{{ row.transcript }}</p></details>
        <small v-if="row?.status === 'pending'">正在本地处理，完成后请重新打开查看。</small>
        <div v-if="row && ['failed','silent','filter_failed'].includes(row.status)" class="line wrap">
          <small>{{ row.status === 'silent' ? '未识别到清晰语音' : row.status === 'filter_failed' ? '重点筛选失败' : '转写失败' }}，原录音已暂存。</small>
          <button type="button" class="text-button" :disabled="busy" @click="perform(async () => { await api(endpoint(row!) + '/retry','POST'); emit('changed') })">重新处理</button>
        </div>
        <div class="field">跟进事项
          <div v-for="(item, index) in entry.tasks" :key="index" class="line">
            <input v-model="item.done" type="checkbox" :aria-label="'完成' + item.text" />
            <input v-model="item.text" maxlength="300" required aria-label="跟进事项" />
            <button type="button" class="icon" aria-label="删除事项" @click="entry.tasks.splice(index, 1)"><X/></button>
          </div>
          <div class="line">
            <input v-model="action" maxlength="300" placeholder="例如：明晚把仓库地址发给对方" @keydown.enter.prevent="addTask"/>
            <button type="button" aria-label="添加一项" class="icon" @click="addTask"><Plus/></button>
          </div>
        </div>
        <div v-if="row" class="line wrap">
          <button class="secondary" type="button" :disabled="busy" @click="organize"><Sparkles />MAP 整理</button>
          <label v-if="row.photo && !removePhoto && !image" class="line caption"><input v-model="includePhoto" type="checkbox"/>同时发送原照片</label>
        </div>
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <footer class="modal-foot">
        <button v-if="row" type="button" class="text-button danger" :disabled="busy" @click="remove"><Trash2 />删除</button>
        <span class="spacer"></span>
        <button class="secondary" type="button" @click="close">取消</button>
        <button class="primary" :disabled="busy || recording"><Check/>{{ busy ? '处理中…' : '保存记忆' }}</button>
      </footer>
    </form>
  </Modal>
</template>
