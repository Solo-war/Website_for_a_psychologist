import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App.vue'
import AdminPatientsView from '@/components/AdminPatientsView.vue'
import AdminResultsView from '@/components/AdminResultsView.vue'
import * as apiClient from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getMe: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    setUnauthorizedHandler: vi.fn(),
    listAdminPatients: vi.fn(),
    createAdminPatient: vi.fn(),
    updateAdminPatient: vi.fn(),
    resetAdminPatientPassword: vi.fn(),
    setAdminPatientArchived: vi.fn(),
    getAdminPatientProtocols: vi.fn(),
    getAdminProtocol: vi.fn(),
    getAdminProtocolsSummary: vi.fn(),
    getProtocolReport: vi.fn(),
  }
})

const ADMIN_AUTH = {
  user: {
    id: 1,
    username: 'admin',
    role: 'admin',
    display_name: 'Психолог (Администратор)',
  },
  subject: null,
}

const SAMPLE_PATIENT = {
  id: 2,
  subject_code: 'SUBJ-ivanov1',
  display_name: 'Иванов И.И.',
  username: 'ivanov',
  is_archived: false,
  created_at: '2026-12-06T10:00:00Z',
  saved_protocols_count: 1,
}

const SAMPLE_PROTOCOL = {
  protocol_code: 'PRT-abc123',
  session_code: 'SCH-abc123',
  subject: {
    id: 2,
    subject_code: 'SUBJ-ivanov1',
    display_name: 'Иванов И.И.',
    is_demo: false,
    is_archived: false,
  },
  status: 'completed',
  status_label: 'Завершён',
  conditions: {
    mode: 'standard_5x5',
    table_count: 5,
    grid_size: 5,
    font_size: 'medium',
    contrast: 'standard',
    show_timer: true,
    sound_on_error: false,
  },
  measurements: [
    { table_number: 1, duration_ms: 12000, errors_count: 0 },
    { table_number: 2, duration_ms: 13000, errors_count: 1 },
    { table_number: 3, duration_ms: 11000, errors_count: 0 },
    { table_number: 4, duration_ms: 12500, errors_count: 0 },
    { table_number: 5, duration_ms: 11500, errors_count: 0 },
  ],
  total_duration_ms: 60000,
  total_errors: 1,
  indices: {
    available: true,
    er: 12.0,
    vr: 1.0,
    pu: 1.04,
    reason: null,
  },
  tested_at: '2026-12-06T10:05:00Z',
  saved_at: '2026-12-06T10:06:00Z',
}

describe('Admin UI views', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.getMe.mockResolvedValue(ADMIN_AUTH)
    apiClient.listAdminPatients.mockResolvedValue({
      total: 1,
      items: [SAMPLE_PATIENT],
    })
    apiClient.createAdminPatient.mockResolvedValue({
      ...SAMPLE_PATIENT,
      id: 3,
      subject_code: 'SUBJ-new1',
      display_name: 'Петрова М.А.',
      username: 'petrova',
      saved_protocols_count: 0,
    })
    apiClient.updateAdminPatient.mockResolvedValue({
      ...SAMPLE_PATIENT,
      display_name: 'Иванов И.П.',
    })
    apiClient.resetAdminPatientPassword.mockResolvedValue({ status: 'ok' })
    apiClient.setAdminPatientArchived.mockResolvedValue({
      ...SAMPLE_PATIENT,
      is_archived: true,
    })
    apiClient.getAdminPatientProtocols.mockResolvedValue({
      subject: SAMPLE_PROTOCOL.subject,
      total: 1,
      limit: 50,
      offset: 0,
      items: [
        {
          protocol_code: SAMPLE_PROTOCOL.protocol_code,
          session_code: SAMPLE_PROTOCOL.session_code,
          status: 'completed',
          status_label: 'Завершён',
          total_duration_ms: 60000,
          total_errors: 1,
          tables_completed: 5,
          tested_at: SAMPLE_PROTOCOL.tested_at,
          saved_at: SAMPLE_PROTOCOL.saved_at,
        },
      ],
    })
    apiClient.getAdminProtocol.mockResolvedValue(SAMPLE_PROTOCOL)
    apiClient.getAdminProtocolsSummary.mockResolvedValue({
      total: 0,
      limit: 50,
      offset: 0,
      averages: {
        protocols_count: 0,
        avg_t1_ms: null,
        avg_t2_ms: null,
        avg_t3_ms: null,
        avg_t4_ms: null,
        avg_t5_ms: null,
        avg_total_duration_ms: null,
        avg_total_errors: null,
        avg_er: null,
        avg_vr: null,
        avg_pu: null,
      },
      items: [],
    })
  })

  it('keeps issued credentials when account creation completes on another admin tab', async () => {
    let resolveCreate
    apiClient.createAdminPatient.mockReturnValueOnce(new Promise((resolve) => {
      resolveCreate = resolve
    }))
    const wrapper = mount(App)
    await flushPromises()
    await wrapper.get('[data-testid="create-patient-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="create-display-name"]').setValue('Новый пациент')
    await wrapper.get('[data-testid="create-username"]').setValue('new_patient')
    await wrapper.get('[data-testid="create-password"]').setValue('Secret123')
    await wrapper.get('[data-testid="create-patient-form"]').trigger('submit')
    await wrapper.get('[data-testid="admin-nav-all-results"]').trigger('click')
    await flushPromises()
    resolveCreate({ ...SAMPLE_PATIENT, subject_code: 'SUBJ-new', username: 'new_patient' })
    await flushPromises()
    await wrapper.get('[data-testid="admin-nav-patients"]').trigger('click')
    await flushPromises()
    const card = wrapper.get('[data-testid="created-credentials-card"]')
    expect(card.isVisible()).toBe(true)
    expect(card.text()).toContain('new_patient')
    expect(card.text()).toContain('Secret123')
    wrapper.unmount()
  })

  it('prevents a second patient mutation from overwriting pending issued credentials', async () => {
    let resolveReset
    apiClient.resetAdminPatientPassword.mockReturnValueOnce(new Promise((resolve) => {
      resolveReset = resolve
    }))
    const wrapper = mount(AdminPatientsView)
    await flushPromises()
    await wrapper.get('[data-testid="reset-password-btn-SUBJ-ivanov1"]').trigger('click')
    await wrapper.get('[data-testid="reset-password-input"]').setValue('Secret123')
    await wrapper.get('[data-testid="reset-password-form"]').trigger('submit')
    expect(wrapper.get('[data-testid="edit-patient-btn-SUBJ-ivanov1"]').element.disabled).toBe(true)
    expect(wrapper.get('[data-testid="create-patient-toggle-btn"]').element.disabled).toBe(true)
    expect(wrapper.get('[data-testid="archive-patient-btn-SUBJ-ivanov1"]').element.disabled).toBe(true)
    resolveReset({ status: 'ok' })
    await flushPromises()
    expect(wrapper.get('[data-testid="created-credentials-card"]').text()).toContain('Secret123')
    expect(wrapper.get('[data-testid="edit-patient-btn-SUBJ-ivanov1"]').element.disabled).toBe(false)
    wrapper.unmount()
  })

  it('creates a patient with generated password and shows copyable credentials card', async () => {
    const wrapper = mount(AdminPatientsView)
    await flushPromises()

    await wrapper.get('[data-testid="create-patient-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="create-display-name"]').setValue('Петрова М.А.')
    await wrapper.get('[data-testid="create-username"]').setValue('petrova')
    await wrapper.get('[data-testid="generate-password-btn"]').trigger('click')

    const generatedPassword = wrapper.get('[data-testid="create-password"]').element.value
    expect(generatedPassword.length).toBeGreaterThanOrEqual(8)

    apiClient.listAdminPatients.mockResolvedValueOnce({
      total: 2,
      items: [
        { ...SAMPLE_PATIENT, subject_code: 'SUBJ-new1', username: 'petrova' },
        SAMPLE_PATIENT,
      ],
    })
    await wrapper.get('[data-testid="create-patient-form"]').trigger('submit')
    await flushPromises()

    expect(apiClient.createAdminPatient).toHaveBeenCalledWith({
      display_name: 'Петрова М.А.',
      username: 'petrova',
      password: generatedPassword,
    })
    const card = wrapper.get('[data-testid="created-credentials-card"]')
    expect(card.text()).toContain('petrova')
    expect(card.text()).toContain(generatedPassword)
    expect(wrapper.find('[data-testid="copy-credentials-btn"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="patient-row-SUBJ-new1"]').exists()).toBe(true)

    wrapper.unmount()
  })

  it('edits patient, resets password, and archives patient', async () => {
    const wrapper = mount(AdminPatientsView)
    await flushPromises()

    await wrapper.get('[data-testid="edit-patient-btn-SUBJ-ivanov1"]').trigger('click')
    await wrapper.get('[data-testid="edit-display-name-input"]').setValue('Иванов И.П.')
    await wrapper.get('[data-testid="edit-patient-form"]').trigger('submit')
    await flushPromises()
    expect(apiClient.updateAdminPatient).toHaveBeenCalledWith('SUBJ-ivanov1', {
      display_name: 'Иванов И.П.',
      username: 'ivanov',
    })

    await wrapper.get('[data-testid="reset-password-btn-SUBJ-ivanov1"]').trigger('click')
    await wrapper.get('[data-testid="reset-password-input"]').setValue('NewPass123')
    await wrapper.get('[data-testid="reset-password-form"]').trigger('submit')
    await flushPromises()
    expect(apiClient.resetAdminPatientPassword).toHaveBeenCalledWith('SUBJ-ivanov1', 'NewPass123')

    await wrapper.get('[data-testid="archive-patient-btn-SUBJ-ivanov1"]').trigger('click')
    await flushPromises()
    expect(apiClient.setAdminPatientArchived).toHaveBeenCalledWith('SUBJ-ivanov1', true)

    wrapper.unmount()
  })

  it('renders admin navigation in App including all-results tab without patient tabs', async () => {
    const wrapper = mount(App)
    await flushPromises()

    expect(wrapper.find('[data-testid="admin-nav-patients"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="admin-nav-results"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="admin-nav-all-results"]').exists()).toBe(true)
    expect(wrapper.find('.header-controls [data-testid="logout-btn"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="nav-test"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="nav-history"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="admin-patients-view"]').exists()).toBe(true)

    await wrapper.get('[data-testid="admin-nav-all-results"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="admin-all-results-view"]').exists()).toBe(true)

    wrapper.unmount()
  })

  it('loads patient protocols and opens detailed ProtocolSummary with ER/VR/PU in AdminResultsView', async () => {
    const wrapper = mount(AdminResultsView, {
      props: { initialSubjectCode: 'SUBJ-ivanov1' },
    })
    await flushPromises()

    expect(apiClient.getAdminPatientProtocols).toHaveBeenCalledWith('SUBJ-ivanov1', { limit: 50, offset: 0 })
    expect(wrapper.find('[data-testid="admin-protocols-list"]').exists()).toBe(true)

    await wrapper.get('[data-testid="admin-protocol-item-SCH-abc123"]').trigger('click')
    await flushPromises()

    expect(apiClient.getAdminProtocol).toHaveBeenCalledWith('SCH-abc123')
    const detail = wrapper.get('[data-testid="admin-protocol-detail"]')
    expect(detail.text()).toContain('SCH-abc123')
    expect(detail.find('[data-testid="measurements-table"]').exists()).toBe(true)

    const indicesBlock = detail.get('[data-testid="indices-block"]')
    expect(indicesBlock.text()).not.toContain('Доступны')
    expect(indicesBlock.find('[data-testid="indices-unavailable-badge"]').exists()).toBe(false)
    expect(indicesBlock.text()).toContain('12.00 с')
    expect(indicesBlock.text()).toContain('1.00')
    expect(indicesBlock.text()).toContain('1.04')
    expect(detail.find('[data-testid="indices-reason"]').exists()).toBe(false)

    await wrapper.get('[data-testid="admin-back-to-list-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="admin-protocol-detail"]').exists()).toBe(false)

    wrapper.unmount()
  })

  it('loads the next page of a patient’s protocols', async () => {
    const first = await apiClient.getAdminPatientProtocols()
    apiClient.getAdminPatientProtocols
      .mockResolvedValueOnce({ ...first, total: 51 })
      .mockResolvedValueOnce({
        ...first, total: 51, offset: 50,
        items: [{ ...first.items[0], session_code: 'SCH-older' }],
      })
    const wrapper = mount(AdminResultsView)
    await flushPromises()
    await wrapper.get('[data-testid="pagination-next"]').trigger('click')
    await flushPromises()
    expect(apiClient.getAdminPatientProtocols).toHaveBeenLastCalledWith('SUBJ-ivanov1', { limit: 50, offset: 50 })
    expect(wrapper.find('[data-testid="admin-protocol-item-SCH-older"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="pagination-next"]').element.disabled).toBe(true)
    wrapper.unmount()
  })

  it('does not replace a selected patient’s protocols with a late response for another patient', async () => {
    const first = await apiClient.getAdminPatientProtocols()
    apiClient.listAdminPatients.mockResolvedValueOnce({
      total: 2,
      items: [SAMPLE_PATIENT, { ...SAMPLE_PATIENT, subject_code: 'SUBJ-second', display_name: 'Другой пациент' }],
    })
    let resolveOld
    apiClient.getAdminPatientProtocols.mockReturnValueOnce(new Promise((resolve) => {
      resolveOld = resolve
    }))
    const wrapper = mount(AdminResultsView)
    // The patient selector must be available as soon as the patient list loads.
    await flushPromises()
    apiClient.getAdminPatientProtocols.mockResolvedValueOnce({ ...first, total: 0, items: [] })
    await wrapper.get('[data-testid="admin-patient-select"]').setValue('SUBJ-second')
    await flushPromises()
    resolveOld(first)
    await flushPromises()
    expect(wrapper.get('[data-testid="admin-protocols-empty"]').text()).toContain('Другой пациент')
    expect(wrapper.find('[data-testid="admin-protocol-item-SCH-abc123"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps patient search results from the latest filter request', async () => {
    vi.useFakeTimers()
    try {
      const wrapper = mount(AdminPatientsView)
      await flushPromises()
      let resolveOld
      apiClient.listAdminPatients.mockReturnValueOnce(new Promise((resolve) => { resolveOld = resolve }))
      await wrapper.get('[data-testid="patients-search-input"]').setValue('И')
      await vi.advanceTimersByTimeAsync(250)
      apiClient.listAdminPatients.mockResolvedValueOnce({ total: 0, items: [] })
      await wrapper.get('[data-testid="patients-search-input"]').setValue('Несуществующий')
      await vi.advanceTimersByTimeAsync(250)
      await flushPromises()
      resolveOld({ total: 1, items: [SAMPLE_PATIENT] })
      await flushPromises()
      expect(wrapper.find('[data-testid="patients-empty"]').exists()).toBe(true)
      wrapper.unmount()
    } finally {
      vi.useRealTimers()
    }
  })
})
