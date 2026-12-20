<template>
  <router-link to="/" aria-label="IPLoom Home" class="flex items-center group cursor-pointer select-none">
    <div :class="[
      'relative z-10 overflow-hidden flex items-center justify-center transition-opacity group-hover:opacity-90',
      compact ? 'w-7 h-7' : (size === 'xl' ? 'h-10 w-auto' : 'h-7 md:h-8 w-auto')
    ]">
      <img :src="compact ? '/brand/icon.png' : '/brand/logo.png'" alt="IPLoom"
        class="h-full w-auto object-contain" />
    </div>
  </router-link>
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
