import { ref, computed, watchEffect } from 'vue'

const theme = ref(localStorage.getItem('theme') || 'dark') // Default to dark-first design as specified in UI_UX

// Apply the theme to documentElement
const applyTheme = (val) => {
  if (val === 'dark') {
    document.documentElement.classList.add('dark')
  } else {
    document.documentElement.classList.remove('dark')
  }
}

// Watch theme changes to automatically update class and localStorage
watchEffect(() => {
  applyTheme(theme.value)
  localStorage.setItem('theme', theme.value)
})

const isDark = computed(() => theme.value === 'dark')

export function useTheme() {
  const toggleTheme = () => {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
  }

  const setTheme = (newTheme) => {
    if (newTheme === 'dark' || newTheme === 'light') {
      theme.value = newTheme
    }
  }

  return {
    theme,
    isDark,
    toggleTheme,
    setTheme
  }
}
