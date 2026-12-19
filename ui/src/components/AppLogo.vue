<template>
  <div class="flex items-center group cursor-pointer select-none" @click="$router.push('/')">
    <div :class="[
      'relative z-10 overflow-hidden flex items-center justify-center transition-opacity group-hover:opacity-90',
      compact ? 'w-7 h-7' : (size === 'xl' ? 'h-10 w-auto' : 'h-7 md:h-8 w-auto')
    ]">
      <img :src="compact ? '/brand/icon.png' : '/brand/logo.png'" alt="IPLoom"
        class="h-full w-auto object-contain" />
    </div>
  </div>
</template>

<script setup>
defineProps({
  compact: {
    type: Boolean,
    default: false
  },
  size: {
    type: String,
    default: 'md'
  }
})
</script>
