<template>
  <div class="min-h-screen flex bg-slate-50 dark:bg-slate-950 font-sans overflow-hidden text-slate-900 dark:text-slate-100">
    <!-- Left Column: Branding & Visuals (Hidden on small screens) -->
    <div class="hidden lg:flex lg:w-1/2 relative flex-col justify-center items-center p-8 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
      <!-- Content Container -->
      <div class="relative z-10 max-w-sm text-center">
        <AppLogo size="xl" class="justify-center mb-8" />
        <p class="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
          Home network intelligence, device visibility, and DNS security in one place.
        </p>

        <!-- Feature Pills (Compact) -->
        <div class="flex flex-wrap justify-center gap-1.5 mt-6">
          <span v-for="tag in ['Real-time Scanning', 'Device Trust', 'DNS Protection', 'Traffic Analytics']" :key="tag"
                class="px-2.5 py-1 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded text-[11px] font-medium text-slate-600 dark:text-slate-300">
            {{ tag }}
          </span>
        </div>
      </div>

      <!-- Footer Info -->
      <div class="absolute bottom-6 left-1/2 -translate-x-1/2 text-center w-full">
        <p class="text-[11px] text-slate-400 dark:text-slate-500 font-medium tracking-wider">IPLoom • {{ appVersion }}</p>
      </div>
    </div>

    <!-- Right Column: Form (Center on mobile, right on desktop) -->
    <div class="w-full lg:w-1/2 flex items-center justify-center p-4 sm:p-8 relative">
      <div class="w-full max-w-[340px] relative z-10">
        <!-- Logo for Mobile -->
        <div class="lg:hidden flex justify-center mb-6">
           <AppLogo size="xl" />
        </div>

        <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg shadow-sm p-6 relative">
          <div class="mb-5">
            <h1 class="text-lg font-semibold text-slate-900 dark:text-white tracking-tight">
              {{ isFirstRun ? 'Create Administrator' : 'Sign in' }}
            </h1>
            <p class="text-slate-500 dark:text-slate-400 text-xs mt-0.5">
              {{ isFirstRun ? 'Set up your administrator credentials' : 'Access your network dashboard' }}
            </p>
          </div>

          <!-- Initial Loading State -->
          <div v-if="!authStore.initialized" class="py-10 flex flex-col items-center justify-center space-y-3">
            <Loader2 class="h-6 w-6 text-blue-600 animate-spin" />
            <p class="text-xs font-medium text-slate-400">Initializing system...</p>
          </div>

          <form v-else @submit.prevent="handleSubmit" class="space-y-3">
            <div v-if="authStore.error || localError" class="p-2.5 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/50 text-red-600 dark:text-red-400 text-xs flex items-center gap-2 animate-shake font-medium">
               <ShieldAlert class="h-4 w-4 shrink-0" />
               <span>{{ authStore.error || localError }}</span>
            </div>

            <div class="space-y-1">
              <label for="login-username" class="block text-xs font-medium text-slate-600 dark:text-slate-400">Username</label>
              <div class="relative group/input">
                <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-400 group-focus-within/input:text-slate-900 dark:group-focus-within/input:text-white transition-colors">
                  <UserIcon class="h-3.5 w-3.5" />
                </div>
                <input
                  id="login-username"
                  v-model="form.username"
                  type="text"
                  required
                  class="w-full bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-lg pl-9 pr-3 py-2 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300 transition-colors text-[13px]"
                  placeholder="admin"
                />
              </div>
            </div>

            <div v-if="isFirstRun" class="grid grid-cols-2 gap-2">
              <div class="space-y-1">
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Name</label>
                <input
                  v-model="form.full_name"
                  type="text"
                  class="w-full bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-lg px-3 py-2 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300 transition-colors text-[13px]"
                  placeholder="John Doe"
                />
              </div>
              <div class="space-y-1">
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Region</label>
                <Select
                  v-model="form.region"
                  :options="regions"
                  optionLabel="label"
                  optionValue="val"
                  placeholder="Select"
                  class="w-full text-[13px]"
                  :pt="{
                    root: { class: 'h-[38px] px-3 bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-lg flex items-center justify-between text-[13px] text-slate-900 dark:text-white outline-none' }
                  }"
                />
              </div>
            </div>

            <div class="space-y-1">
              <label for="login-password" class="block text-xs font-medium text-slate-600 dark:text-slate-400">Password</label>
              <div class="relative group/input">
                <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-400 group-focus-within/input:text-slate-900 dark:group-focus-within/input:text-white transition-colors">
                  <LockIcon class="h-3.5 w-3.5" />
                </div>
                <input
                  id="login-password"
                  v-model="form.password"
                  :type="showPassword ? 'text' : 'password'"
                  required
                  class="w-full bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-lg pl-9 pr-10 py-2 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300 transition-colors text-[13px]"
                  placeholder="••••••••"
                />
                <button
                  type="button"
                  :aria-label="showPassword ? 'Hide password' : 'Show password'"
                  @click="showPassword = !showPassword"
                  class="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition-colors"
                >
                  <Eye v-if="!showPassword" class="h-3.5 w-3.5" />
                  <EyeOff v-else class="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <!-- Confirm Password for Registration -->
            <div v-if="isFirstRun" class="space-y-1">
              <label for="login-confirm-password" class="block text-xs font-medium text-slate-600 dark:text-slate-400">Confirm Password</label>
              <div class="relative group/input">
                <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-400 group-focus-within/input:text-slate-900 dark:group-focus-within/input:text-white transition-colors">
                  <LockIcon class="h-3.5 w-3.5" />
                </div>
                <input
                  id="login-confirm-password"
                  v-model="form.confirm_password"
                  :type="showConfirmPassword ? 'text' : 'password'"
                  required
                  class="w-full bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-lg pl-9 pr-10 py-2 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300 transition-colors text-[13px]"
                  placeholder="••••••••"
                />
                <button
                  type="button"
                  :aria-label="showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'"
                  @click="showConfirmPassword = !showConfirmPassword"
                  class="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition-colors"
                >
                  <Eye v-if="!showConfirmPassword" class="h-3.5 w-3.5" />
                  <EyeOff v-else class="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div class="pt-1.5">
              <button
                type="submit"
                :disabled="authStore.loading"
                class="w-full py-2 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 font-semibold rounded-lg shadow-sm transition-colors disabled:opacity-70 disabled:cursor-not-allowed flex items-center justify-center gap-2 text-sm"
              >
                <Loader2 v-if="authStore.loading" class="animate-spin h-4 w-4" />
                {{ isFirstRun ? 'Create Account' : 'Sign in' }}
              </button>
            </div>
          </form>

          <!-- System Info Footer (Mobile) -->
          <div class="lg:hidden mt-5 text-center">
            <p class="text-[11px] text-slate-400 dark:text-slate-500 font-medium">IPLoom • {{ appVersion }}</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/authStore'
import AppLogo from '@/components/AppLogo.vue'
import { useTheme } from '@/composables/useTheme'
import Select from 'primevue/select'
import { User as UserIcon, Lock as LockIcon, Loader2, ShieldAlert, Eye, EyeOff } from 'lucide-vue-next'

useTheme()

const router = useRouter()
const authStore = useAuthStore()
const appVersion = import.meta.env.VITE_APP_VERSION || 'v1.0.4'

const showPassword = ref(false)
const showConfirmPassword = ref(false)
const localError = ref('')

const regions = [
  { label: 'USA', val: 'US' },
  { label: 'Europe', val: 'EU' },
  { label: 'Asia', val: 'AS' },
  { label: 'Australia', val: 'AU' },
  { label: 'India', val: 'IN' }
]

const form = ref({
  username: '',
  password: '',
  confirm_password: '',
  full_name: '',
  region: ''
})

const isFirstRun = computed(() => !authStore.setupStatus.user_exists)

// Clear local and store errors when form changes
watch(form, () => {
  localError.value = ''
  if (authStore.error) authStore.error = null
}, { deep: true })

onMounted(async () => {
  if (!authStore.initialized) {
    await authStore.checkSetupStatus()
  }
  if (authStore.isAuthenticated) {
    router.push(authStore.setupStatus.needs_setup ? '/onboarding' : '/')
  }
})

const handleSubmit = async () => {
  localError.value = ''
  
  if (isFirstRun.value) {
    if (form.value.password !== form.value.confirm_password) {
      localError.value = 'Passwords do not match'
      return
    }
  }

  let success = false
  if (isFirstRun.value) {
    const { confirm_password, ...registerData } = form.value
    success = await authStore.register(registerData)
  } else {
    success = await authStore.login(form.value.username, form.value.password)
  }

  if (success) {
    await authStore.checkSetupStatus()
    if (authStore.setupStatus.needs_setup) {
      router.push('/onboarding')
    } else {
      router.push('/')
    }
  }
}
</script>

<style scoped>
@keyframes shake {
  0%, 100% { transform: translateX(0); }
  25% { transform: translateX(-4px); }
  75% { transform: translateX(4px); }
}
@keyframes fadeInZoom {
  from { opacity: 0; transform: scale(0.95) translateY(-10px); }
  to { opacity: 1; transform: scale(1) translateY(0); }
}
.animate-shake {
  animation: shake 0.2s ease-in-out 0s 2;
}
.animate-in {
  animation: fadeInZoom 0.2s ease-out forwards;
}
.animation-delay-2000 {
  animation-delay: 2s;
}
</style>
