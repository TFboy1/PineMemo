<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'

defineProps<{title: string}>()
const emit = defineEmits<{close: []}>()
const dialog = ref<HTMLDialogElement>()
onMounted(() => dialog.value?.showModal())
</script>

<template>
  <dialog ref="dialog" :aria-label="title" @cancel.prevent="emit('close')">
    <header class="modal-head">
      <h2>{{ title }}</h2>
      <button type="button" class="icon" aria-label="关闭" @click="emit('close')"><X /></button>
    </header>
    <slot />
  </dialog>
</template>
