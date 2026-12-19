import { ref } from 'vue'

const dynamicLabel = ref('')

export function useBreadcrumbs() {
  const setBreadcrumbLabel = (label) => {
    dynamicLabel.value = label || ''
  }

  const clearBreadcrumbLabel = () => {
    dynamicLabel.value = ''
  }

  return {
    dynamicLabel,
    setBreadcrumbLabel,
    clearBreadcrumbLabel
  }
}
