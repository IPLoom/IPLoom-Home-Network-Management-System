import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { formatBytes } from '@/utils/format'
import AppLogo from '@/components/AppLogo.vue'
import Sparkline from '@/components/Sparkline.vue'
import AssetsTab from '@/components/settings/AssetsTab.vue'
import LookupRulesTab from '@/components/settings/LookupRulesTab.vue'

vi.mock('@/utils/api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn()
  }
}))

import api from '@/utils/api'

const globalMountOpts = {
  global: {
    directives: { tooltip: () => {} },
    stubs: {
      AssetUploadModal: true,
      ConfirmationModal: true,
      InputText: true,
      Select: true
    }
  }
}

describe('formatBytes', () => {
  it('formats zero and byte units accurately', () => {
    expect(formatBytes(0)).toBe('0 B')
    expect(formatBytes(1024)).toBe('1 KB')
    expect(formatBytes(1048576)).toBe('1 MB')
    expect(formatBytes(1536, 1)).toBe('1.5 KB')
  })
})

describe('AppLogo', () => {
  it('renders full and compact logos', () => {
    const full = mount(AppLogo, { global: { mocks: { $router: { push: vi.fn() } } } })
    expect(full.find('img').attributes('src')).toBe('/brand/logo.png')

    const compact = mount(AppLogo, { props: { compact: true }, global: { mocks: { $router: { push: vi.fn() } } } })
    expect(compact.find('img').attributes('src')).toBe('/brand/icon.png')
  })
})

describe('Sparkline', () => {
  it('renders SVG path for multi-point data and empty path for single point', () => {
    const w = mount(Sparkline, { props: { data: [10, 25, 15, 40], color: '#3b82f6' } })
    const paths = w.findAll('path')
    expect(paths.length).toBe(3)
    expect(paths[2].attributes('d')).toContain('M ')

    const empty = mount(Sparkline, { props: { data: [5] } })
    expect(empty.findAll('path')[2].attributes('d')).toBe('')
  })
})

describe('AssetsTab', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.get.mockResolvedValue({
      data: [
        { id: 1, name: 'Apple', type: 'brand', path: '/static/apple.svg' },
        { id: 2, name: 'HomePod', type: 'device', path: '/static/homepod.png' }
      ]
    })
  })

  it('loads, filters by type, and searches assets', async () => {
    const wrapper = mount(AssetsTab, globalMountOpts)
    await flushPromises()

    expect(wrapper.text()).toContain('Apple')
    expect(wrapper.text()).toContain('HomePod')

    // Filter to Brands only
    const brandBtn = wrapper.findAll('button').find(b => b.text().includes('Brands'))
    await brandBtn.trigger('click')
    expect(wrapper.text()).toContain('Apple')
    expect(wrapper.text()).not.toContain('HomePod')

    // Reset to All and search
    const allBtn = wrapper.findAll('button').find(b => b.text().includes('All'))
    await allBtn.trigger('click')
    await wrapper.find('input[placeholder="Search assets..."]').setValue('home')
    expect(wrapper.text()).toContain('HomePod')
    expect(wrapper.text()).not.toContain('Apple')
  })
})

describe('LookupRulesTab', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.get.mockResolvedValue({
      data: [
        { id: 1, name: 'SSH Server', pattern_hostname: 'ubuntu-.*', pattern_vendor: '', ports: [22], icon: 'server', priority: 50, is_builtin: true },
        { id: 2, name: 'Printer', pattern_hostname: '', pattern_vendor: 'HP', ports: [9100], icon: 'printer', priority: 80, is_builtin: false }
      ]
    })
  })

  it('renders rules and filters by port or name', async () => {
    const wrapper = mount(LookupRulesTab, globalMountOpts)
    await flushPromises()

    expect(wrapper.text()).toContain('SSH Server')
    expect(wrapper.text()).toContain('Printer')

    await wrapper.find('input[placeholder="Filter rules..."]').setValue('9100')
    expect(wrapper.text()).toContain('Printer')
    expect(wrapper.text()).not.toContain('SSH Server')
  })
})
