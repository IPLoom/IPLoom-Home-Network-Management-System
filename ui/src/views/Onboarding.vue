<template>
  <div class="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans selection:bg-slate-200 dark:selection:bg-slate-800">
    <!-- Header -->
    <header class="max-w-3xl mx-auto px-6 py-6 flex items-center justify-between">
      <div class="flex items-center gap-2.5">
        <div class="w-8 h-8 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-1">
          <img src="/brand/icon.png" alt="IPLoom" class="w-full h-full object-contain" />
        </div>
        <h1 class="text-base font-semibold tracking-tight text-slate-900 dark:text-white">IPLoom <span class="text-slate-400 font-normal">Setup</span></h1>
      </div>
      <div class="flex items-center gap-3">
        <div class="px-2.5 py-1 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-[11px] font-semibold text-slate-600 dark:text-slate-300 tabular-nums">
          Step {{ currentStep }} of {{ totalSteps }}
        </div>
      </div>
    </header>

    <main class="max-w-3xl mx-auto px-6 pb-16">

      <!-- Step Content -->
      <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-6 shadow-sm relative overflow-hidden">

        <!-- Step 1: Subnet (Required) -->
        <div v-if="currentStep === 1" class="animate-in">
          <div class="flex items-center gap-4 mb-8">
            <div class="w-11 h-11 rounded-lg bg-blue-50 dark:bg-blue-900/30 flex items-center justify-center overflow-hidden p-2">
              <img src="/brand/icon.png" alt="Discovery" class="w-full h-full object-contain" />
            </div>
            <div>
              <h2 class="text-xl font-bold text-slate-900 dark:text-white">Network Discovery</h2>
              <p class="text-slate-500 dark:text-slate-400 text-[13px]">Define your local network range.</p>
            </div>
          </div>

          <div class="space-y-6">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <div class="flex items-center justify-between mb-1.5 px-1">
                    <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest">Network Subnet</label>
                    <span v-if="isAutoDetected.subnet" class="text-[10px] text-blue-600 dark:text-blue-400 font-bold uppercase tracking-widest bg-blue-50 dark:bg-blue-900/30 px-1.5 rounded">Auto-detected</span>
                  </div>
                  <div class="flex gap-2">
                    <input v-model="network.subnet" type="text" class="flex-1 box-input" placeholder="192.168.1.0/24">
                    <button @click="detectSubnet" class="px-3.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:border-slate-300 dark:hover:border-slate-600 transition-colors text-xs font-semibold shadow-sm">Refresh</button>
                  </div>
                </div>
                <div>
                  <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Scan Interval</label>
                  <Select v-model="network.interval"
                    :options="scanIntervalOptions"
                    optionLabel="label"
                    optionValue="value"
                    class="w-full text-sm"
                    :pt="{
                      root: { class: 'h-9 px-3 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-lg flex items-center justify-between text-sm outline-none focus:ring-2 focus:ring-slate-900/15 dark:focus:ring-white/20 focus:border-slate-900 dark:focus:border-slate-300' }
                    }"
                  />
                </div>
              </div>
            
          </div>
        </div>

        <!-- Step 2: OpenWRT -->
        <div v-if="currentStep === 2" class="animate-in">
          <div class="flex items-center justify-between mb-8">
            <div class="flex items-center gap-4">
              <div class="w-11 h-11 rounded-lg bg-teal-50 dark:bg-teal-900/30 flex items-center justify-center overflow-hidden p-2">
                <img src="/brand/openwrt.png" alt="OpenWrt" class="w-full h-full object-contain" />
              </div>
              <div>
                <h2 class="text-xl font-bold text-slate-900 dark:text-white">Router Integration</h2>
                <p class="text-slate-500 dark:text-slate-400 text-[13px]">OpenWRT traffic monitoring.</p>
              </div>
            </div>
            <button @click="toggleSkip('openwrt')" :class="skippedSteps['openwrt'] ? 'bg-teal-50 dark:bg-teal-900/30 text-teal-600 dark:text-teal-400 border-teal-200 dark:border-teal-800' : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'" class="px-3 py-1 rounded-lg border text-[10px] font-bold uppercase tracking-widest transition-all shadow-sm">
              {{ skippedSteps['openwrt'] ? 'Skipped' : 'Skip Step' }}
            </button>
          </div>

          <div :class="{ 'opacity-40 grayscale pointer-events-none transition-all': skippedSteps['openwrt'] }" class="space-y-6">
            <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
               <div>
                  <div class="flex items-center justify-between mb-1.5 px-1">
                    <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest">Router Host</label>
                    <span v-if="isAutoDetected.openwrt" class="text-[10px] text-blue-600 dark:text-blue-400 font-bold uppercase tracking-widest bg-blue-50 dark:bg-blue-900/30 px-1.5 rounded">Auto-detected</span>
                  </div>
                  <input v-model="openwrt.host" type="text" class="box-input" placeholder="192.168.1.1">
              </div>
              <div>
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Username</label>
                <input v-model="openwrt.user" type="text" class="box-input" placeholder="root">
              </div>
            </div>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div>
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Password</label>
                <div class="relative">
                  <input v-model="openwrt.pass" :type="showPasswords.openwrt ? 'text' : 'password'" class="box-input pr-9" placeholder="••••••••">
                  <button type="button" @click="showPasswords.openwrt = !showPasswords.openwrt" :aria-label="showPasswords.openwrt ? 'Hide password' : 'Show password'" class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                    <Eye v-if="!showPasswords.openwrt" class="w-4 h-4" />
                    <EyeOff v-else class="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>

            <!-- Access Point Toggle -->
            <div class="flex items-center justify-between p-3.5 bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 rounded-lg mt-4">
              <div>
                <div class="text-xs font-bold text-slate-800 dark:text-slate-200">Use as Wireless Access Point</div>
                <div class="text-[11px] text-slate-500 dark:text-slate-400 font-medium">Query OpenWRT's radios for Wi-Fi clients, RSSI, and bands</div>
              </div>
              <ToggleSwitch v-model="openwrt.is_access_point" />
            </div>
          </div>
        </div>

        <!-- Step 3: AdGuard -->
        <div v-if="currentStep === 3" class="animate-in">
          <div class="flex items-center justify-between mb-8">
            <div class="flex items-center gap-4">
              <div class="w-11 h-11 rounded-lg bg-emerald-50 dark:bg-emerald-900/30 flex items-center justify-center overflow-hidden p-2">
                <img src="/brand/adguard.png" alt="AdGuard" class="w-full h-full object-contain" />
              </div>
              <div>
                <h2 class="text-xl font-bold text-slate-900 dark:text-white">AdGuard Home</h2>
                <p class="text-slate-500 dark:text-slate-400 text-[13px]">DNS filtering & protection.</p>
              </div>
            </div>
            <button @click="toggleSkip('adguard')" :class="skippedSteps['adguard'] ? 'bg-emerald-50 dark:bg-emerald-900/30 text-emerald-600 dark:text-emerald-400 border-emerald-200 dark:border-emerald-800' : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'" class="px-3 py-1 rounded-lg border text-[10px] font-bold uppercase tracking-widest transition-all shadow-sm">
              {{ skippedSteps['adguard'] ? 'Skipped' : 'Skip Step' }}
            </button>
          </div>

          <div :class="{ 'opacity-40 grayscale pointer-events-none transition-all': skippedSteps['adguard'] }" class="space-y-5">
            <div>
              <div class="flex items-center justify-between mb-1.5 px-1">
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest">AdGuard URL</label>
                <span v-if="isAutoDetected.adguard" class="text-[10px] text-blue-600 dark:text-blue-400 font-bold uppercase tracking-widest bg-blue-50 dark:bg-blue-900/30 px-1.5 rounded">Auto-detected</span>
              </div>
              <input v-model="adguard.url" type="text" class="box-input" placeholder="http://192.168.1.5:8080">
            </div>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div>
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Username</label>
                <input v-model="adguard.user" type="text" class="box-input" placeholder="admin">
              </div>
              <div>
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Password</label>
                <div class="relative">
                  <input v-model="adguard.pass" :type="showPasswords.adguard ? 'text' : 'password'" class="box-input pr-9" placeholder="••••••••">
                  <button type="button" @click="showPasswords.adguard = !showPasswords.adguard" :aria-label="showPasswords.adguard ? 'Hide password' : 'Show password'" class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                    <Eye v-if="!showPasswords.adguard" class="w-4 h-4" />
                    <EyeOff v-else class="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Step 4: TP-Link Deco Mesh -->
        <div v-if="currentStep === 4" class="animate-in">
          <div class="flex items-center justify-between mb-8">
            <div class="flex items-center gap-4">
              <div class="w-11 h-11 rounded-lg bg-teal-50 dark:bg-teal-900/30 flex items-center justify-center overflow-hidden p-2">
                <svg viewBox="0 0 24 24" class="w-full h-full text-teal-600 dark:text-teal-400 shrink-0" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M12 20a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z" />
                  <path d="M12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12Z" />
                  <path d="M12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z" />
                </svg>
              </div>
              <div>
                <h2 class="text-xl font-bold text-slate-900 dark:text-white">TP-Link Deco Mesh</h2>
                <p class="text-slate-500 dark:text-slate-400 text-[13px]">Sync signal strength (RSSI), client nodes & bands</p>
              </div>
            </div>
            <button @click="toggleSkip('deco')" :class="skippedSteps['deco'] ? 'bg-teal-50 dark:bg-teal-900/30 text-teal-600 dark:text-teal-400 border-teal-200 dark:border-teal-800' : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'" class="px-3 py-1 rounded-lg border text-[10px] font-bold uppercase tracking-widest transition-all shadow-sm">
              {{ skippedSteps['deco'] ? 'Skipped' : 'Skip Step' }}
            </button>
          </div>

          <div :class="{ 'opacity-40 grayscale pointer-events-none transition-all': skippedSteps['deco'] }" class="space-y-4">
            <!-- Warning Alert -->
            <div class="p-3.5 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800/50 rounded-lg flex items-start gap-2.5">
              <svg viewBox="0 0 24 24" class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" fill="none" stroke="currentColor" stroke-width="2">
                <path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z" />
                <line x1="12" y1="9" x2="12" y2="13" />
                <line x1="12" y1="17" x2="12.01" y2="17" />
              </svg>
              <div class="text-[11px] text-amber-800 dark:text-amber-300 leading-normal font-medium">
                <strong>Admin Session Restriction:</strong> TP-Link Deco only supports a single active administrator session. Running background syncs may temporarily sign you out of the official Deco mobile app.
              </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div>
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Deco Host / IP</label>
                <input v-model="deco.host" type="text" class="box-input" placeholder="192.168.1.1">
              </div>
              <div>
                <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Password</label>
                <div class="relative">
                  <input v-model="deco.pass" :type="showPasswords.deco ? 'text' : 'password'" class="box-input pr-9" placeholder="••••••••">
                  <button type="button" @click="showPasswords.deco = !showPasswords.deco" :aria-label="showPasswords.deco ? 'Hide password' : 'Show password'" class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                    <Eye v-if="!showPasswords.deco" class="w-4 h-4" />
                    <EyeOff v-else class="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Step 5: MQTT -->
        <div v-if="currentStep === 5" class="animate-in">
          <div class="flex items-center justify-between mb-8">
            <div class="flex items-center gap-4">
              <div class="w-11 h-11 rounded-lg bg-orange-50 dark:bg-orange-900/30 flex items-center justify-center overflow-hidden p-2">
                <img src="/brand/mqtt.png" alt="MQTT" class="w-full h-full object-contain" />
              </div>
              <div>
                <h2 class="text-xl font-bold text-slate-900 dark:text-white">MQTT Broker</h2>
                <p class="text-slate-500 dark:text-slate-400 text-[13px]">Real-time device communication.</p>
              </div>
            </div>
            <button @click="toggleSkip('mqtt')" :class="skippedSteps['mqtt'] ? 'bg-orange-50 dark:bg-orange-900/30 text-orange-600 dark:text-orange-400 border-orange-200 dark:border-orange-800' : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'" class="px-3 py-1 rounded-lg border text-[10px] font-bold uppercase tracking-widest transition-all shadow-sm">
              {{ skippedSteps['mqtt'] ? 'Skipped' : 'Skip Step' }}
            </button>
          </div>

          <div :class="{ 'opacity-40 grayscale pointer-events-none transition-all': skippedSteps['mqtt'] }">
            <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div class="space-y-4">
                <div>
                  <div class="flex items-center justify-between mb-1.5 px-1">
                    <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest">Broker Host</label>
                    <span v-if="isAutoDetected.mqtt" class="text-[10px] text-blue-600 dark:text-blue-400 font-bold uppercase tracking-widest bg-blue-50 dark:bg-blue-900/30 px-1.5 rounded">Auto-detected</span>
                  </div>
                  <input v-model="mqtt.host" type="text" class="box-input" placeholder="192.168.1.10">
                </div>
                <div>
                  <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Port</label>
                  <input v-model="mqtt.port" type="number" class="box-input" placeholder="1883">
                </div>
              </div>
              <div class="space-y-4">
                <div>
                  <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Username</label>
                  <input v-model="mqtt.user" type="text" class="box-input" placeholder="Optional">
                </div>
                <div>
                  <label class="block text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-widest mb-1.5 px-1">Password</label>
                  <div class="relative">
                    <input v-model="mqtt.pass" :type="showPasswords.mqtt ? 'text' : 'password'" class="box-input pr-9" placeholder="••••••••">
                    <button type="button" @click="showPasswords.mqtt = !showPasswords.mqtt" :aria-label="showPasswords.mqtt ? 'Hide password' : 'Show password'" class="absolute inset-y-0 right-0 px-2.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                      <Eye v-if="!showPasswords.mqtt" class="w-4 h-4" />
                      <EyeOff v-else class="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Step 6: Welcome / Summary -->
        <div v-if="currentStep === 6" class="animate-in text-center py-4">
          <div class="w-20 h-20 rounded-full bg-blue-50 dark:bg-blue-900/30 flex items-center justify-center mx-auto mb-6 overflow-hidden p-4 shadow-inner">
            <img src="/brand/icon.png" alt="Ready" class="w-full h-full object-contain" />
          </div>
          <h2 class="text-2xl font-bold text-slate-900 dark:text-white mb-2">Ready to Launch!</h2>
          <p class="text-slate-500 dark:text-slate-400 text-[14px] mb-10">Review your configuration before we finalize everything.</p>

          <div class="grid grid-cols-2 gap-3 text-left max-w-md mx-auto">
            <div class="p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700">
              <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-widest mb-1">Network</label>
              <div class="text-[13px] font-bold text-slate-900 dark:text-white">{{ network.subnet }}</div>
              <div class="text-[10px] text-slate-500 dark:text-slate-400 font-medium mt-1">Automatic discovery enabled</div>
            </div>
            <div class="p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700">
              <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-widest mb-1">Router</label>
              <div v-if="!skippedSteps['openwrt']" class="text-[13px] font-bold text-slate-900 dark:text-white truncate">{{ openwrt.host }}</div>
              <div v-else class="text-[13px] font-bold text-slate-400 dark:text-slate-500 italic">Skipped</div>
            </div>
            <div class="p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700">
              <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-widest mb-1">AdGuard</label>
              <div v-if="!skippedSteps['adguard']" class="text-[13px] font-bold text-slate-900 dark:text-white truncate">{{ adguard.url }}</div>
              <div v-else class="text-[13px] font-bold text-slate-400 dark:text-slate-500 italic">Skipped</div>
            </div>
            <div class="p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700">
              <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-widest mb-1">Deco Mesh</label>
              <div v-if="!skippedSteps['deco']" class="text-[13px] font-bold text-slate-900 dark:text-white truncate">{{ deco.host }}</div>
              <div v-else class="text-[13px] font-bold text-slate-400 dark:text-slate-500 italic">Skipped</div>
            </div>
            <div class="p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 col-span-2">
              <label class="block text-[10px] font-bold text-slate-400 uppercase tracking-widest mb-1">MQTT</label>
              <div v-if="!skippedSteps['mqtt']" class="text-[13px] font-bold text-slate-900 dark:text-white truncate">{{ mqtt.host }}</div>
              <div v-else class="text-[13px] font-bold text-slate-400 dark:text-slate-500 italic">Skipped</div>
            </div>
          </div>

          <div v-if="saveError" class="mt-6 max-w-md mx-auto p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-xs font-medium text-red-600 dark:text-red-400">
            {{ saveError }}
          </div>
        </div>

        <!-- Navigation Buttons -->
        <div class="flex items-center justify-between mt-8 pt-5 border-t border-slate-200 dark:border-slate-800">
          <button
            @click="prevStep"
            class="h-9 px-4 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 font-medium text-xs hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors flex items-center gap-1.5"
          >
            <svg xmlns="http://www.w3.org/2000/svg" class="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clip-rule="evenodd" /></svg>
            {{ currentStep === 1 ? 'Back to Login' : 'Back' }}
          </button>

          <button
            @click="nextStep"
            :disabled="saving || !canContinue"
            class="h-9 px-5 bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-900 font-semibold rounded-lg transition-colors flex items-center gap-1.5 disabled:opacity-30 disabled:cursor-not-allowed text-xs"
          >
            <span v-if="saving" class="animate-spin h-3.5 w-3.5 border-2 border-current border-t-transparent rounded-full"></span>
            {{ currentStep === totalSteps ? 'Launch Dashboard' : 'Continue' }}
            <svg v-if="currentStep < totalSteps" xmlns="http://www.w3.org/2000/svg" class="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clip-rule="evenodd" /></svg>
          </button>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { Eye, EyeOff } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/authStore'
import { useTheme } from '@/composables/useTheme'
import api from '@/utils/api'

useTheme()

import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'

const scanIntervalOptions = [
  { value: 5, label: 'Every 5 minutes' },
  { value: 10, label: 'Every 10 minutes' },
  { value: 30, label: 'Every 30 minutes' },
  { value: 60, label: 'Every hour' },
  { value: 1440, label: 'Once per day' }
]

const router = useRouter()
const showPasswords = ref({ openwrt: false, adguard: false, deco: false, mqtt: false })
const authStore = useAuthStore()

const currentStep = ref(1)
const totalSteps = 6
const saving = ref(false)
const saveError = ref('')
const skippedSteps = ref({})

const mqtt = ref({ host: '', port: 1883, user: '', pass: '' })
const openwrt = ref({ host: '', port: 22, user: 'root', pass: '', is_access_point: true })
const adguard = ref({ url: '', user: 'admin', pass: '' })
const deco = ref({ host: '', pass: '' })
const network = ref({ subnet: '', interval: 5, autoScan: true })

const isAutoDetected = ref({
  mqtt: false,
  openwrt: false,
  adguard: false,
  subnet: false
})

const canContinue = computed(() => {
  if (currentStep.value === 1) return network.value.subnet
  if (currentStep.value === 2) return skippedSteps.value['openwrt'] || (openwrt.value.host && openwrt.value.port && openwrt.value.user && openwrt.value.pass)
  if (currentStep.value === 3) return skippedSteps.value['adguard'] || (adguard.value.url && adguard.value.user && adguard.value.pass)
  if (currentStep.value === 4) return skippedSteps.value['deco'] || (deco.value.host && deco.value.pass)
  if (currentStep.value === 5) return skippedSteps.value['mqtt'] || (mqtt.value.host && mqtt.value.port)
  return true
})

onMounted(async () => {
  await detectSubnet()
})

const toggleSkip = (step) => {
  skippedSteps.value[step] = !skippedSteps.value[step]
}

const detectSubnet = async () => {
  try {
    const res = await api.get('/config/discover')
    const d = res.data
    
    if (d.subnet) {
      network.value.subnet = d.subnet
      isAutoDetected.value.subnet = true
    }
    
    if (d.mqtt_host && !mqtt.value.host) {
      mqtt.value.host = d.mqtt_host
      isAutoDetected.value.mqtt = true
    }
    
    if (d.openwrt_host && !openwrt.value.host) {
      openwrt.value.host = d.openwrt_host
      isAutoDetected.value.openwrt = true
    }
    
    if (d.adguard_url && !adguard.value.url) {
      adguard.value.url = d.adguard_url
      isAutoDetected.value.adguard = true
    }

    // Auto-detect Deco from gateway ip if OpenWrt detected it
    if (d.openwrt_host && !deco.value.host) {
      deco.value.host = d.openwrt_host
    }
  } catch (err) {
    console.error('Auto-discovery failed', err)
  }
}

const nextStep = async () => {
  if (currentStep.value < totalSteps) {
    currentStep.value++
  } else {
    await finishOnboarding()
  }
}

const prevStep = () => {
  if (currentStep.value > 1) {
    currentStep.value--
  } else {
    authStore.logout()
    router.push('/login')
  }
}

const finishOnboarding = async () => {
  saving.value = true
  saveError.value = ''
  try {
    // Save Subnet (Required for UI)
    await api.put('/config/default_subnet', { value: network.value.subnet })
    
    // Save Background Scan Config
    await api.put('/config/scan_subnets', { value: JSON.stringify([network.value.subnet]) })
    await api.put('/config/scan_interval', { value: String(network.value.interval * 60) })

    // Save OpenWRT Config if not skipped
    if (!skippedSteps.value['openwrt']) {
      const openwrtHost = (openwrt.value.host || '').trim()
      const openwrtUrl = /^https?:\/\//i.test(openwrtHost) ? openwrtHost : `http://${openwrtHost}`
      await api.post('/integrations/openwrt/config', {
        url: openwrtUrl,
        username: openwrt.value.user,
        password: openwrt.value.pass,
        interval: 15,
        is_access_point: openwrt.value.is_access_point
      })
    }

    // Save AdGuard Config if not skipped
    if (!skippedSteps.value['adguard']) {
      await api.post('/integrations/adguard/config', {
        url: adguard.value.url,
        username: adguard.value.user,
        password: adguard.value.pass,
        interval: 5
      })
    }

    // Save Deco Config if not skipped
    if (!skippedSteps.value['deco']) {
      await api.post('/integrations/deco/config', {
        host: deco.value.host,
        password: deco.value.pass,
        interval: 15,
        enabled: true
      })
    }

    // Save MQTT Config if not skipped
    if (!skippedSteps.value['mqtt']) {
      await api.post('/config/', {
        mqtt_broker: mqtt.value.host,
        mqtt_port: String(mqtt.value.port),
        mqtt_username: mqtt.value.user,
        mqtt_password: mqtt.value.pass
      })
    }

    // MANDATORY initial scan
    await api.post('/scans/', {
      target: network.value.subnet,
      scan_type: 'arp'
    })

    // Mark onboarding as complete
    await authStore.completeOnboarding()
    
    // Redirect to home
    router.push('/')
  } catch (err) {
    console.error('Failed to complete onboarding', err)
    saveError.value = err.response?.data?.detail || 'Failed to save settings. Please try again.'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.animate-in {
  animation: fadeInZoom 0.4s ease-out forwards;
}
@keyframes fadeInZoom {
  from { opacity: 0; transform: scale(0.98) translateY(10px); }
  to { opacity: 1; transform: scale(1) translateY(0); }
}
</style>
