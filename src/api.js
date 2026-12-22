const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')

function profileId() {
  let id = localStorage.getItem('inkwell-profile-id')
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem('inkwell-profile-id', id)
  }
  return id
}

async function request(path, { timeout = 20000, ...options } = {}) {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(path === '/health' ? {} : { 'X-Profile-ID': profileId() }),
        ...options.headers,
      },
    })
    if (!response.ok) {
      const payload = await response.json().catch(() => null)
      const message = payload?.detail || (response.status >= 500
        ? 'Cannot reach the Inkwell API. Start FastAPI and check INKWELL_BACKEND_URL.'
        : `The Inkwell service returned HTTP ${response.status}.`)
      const error = new Error(message)
      error.status = response.status
      throw error
    }
    return response
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('The request took too long. Please try again.')
    if (error instanceof TypeError) throw new Error('Cannot reach Inkwell API. Start the FastAPI backend and check the API URL.')
    throw error
  } finally {
    window.clearTimeout(timer)
  }
}

async function json(path, options) {
  const response = await request(path, options)
  return response.json()
}

const languageToCode = { English: 'en', Hindi: 'hi', Kannada: 'kn' }
const codeToLanguage = { en: 'English', hi: 'Hindi', kn: 'Kannada' }

export const api = {
  async health() {
    return json('/health')
  },
  async getPreferences() {
    const value = await json('/preferences')
    return {
      name: value.name,
      topics: value.topics,
      locations: value.locations,
      language: value.language,
      exclusions: value.excluded_topics,
      sources: value.preferred_sources,
      additional: value.additional_interests,
    }
  },
  savePreferences(value) {
    return json('/preferences', {
      method: 'PUT',
      body: JSON.stringify({
        name: value.name,
        topics: value.topics,
        locations: value.locations,
        language: value.language,
        preferred_sources: value.sources,
        excluded_topics: value.exclusions,
        additional_interests: value.additional,
      }),
    })
  },
  getNews() {
    return json('/news')
  },
  collectNews() {
    return json('/news/collect', { method: 'POST', timeout: 90000 })
  },
  generateEdition(value) {
    return json('/edition/generate', {
      method: 'POST',
      timeout: 180000,
      body: JSON.stringify({
        language: value.language,
        story_count: value.storyCount,
        time_range: value.range,
        publication_date: new Date(`${value.date}T12:00:00`).toISOString(),
      }),
    })
  },
  getArticle(id, language) {
    const query = language ? `?language=${encodeURIComponent(language)}` : ''
    return json(`/articles/${id}${query}`)
  },
  getEdition(id) {
    return json(`/editions/${id}`)
  },
  getLatestEdition() {
    return json('/edition/latest')
  },
  async downloadPdf(id) {
    const response = await request(`/editions/${id}/pdf`, { timeout: 60000 })
    return response.blob()
  },
  async getDelivery() {
    const value = await json('/delivery')
    return {
      emailEnabled: value.email_enabled,
      email: value.email,
      time: value.delivery_time,
      frequency: value.frequency,
    }
  },
  saveDelivery(value) {
    return json('/delivery', {
      method: 'PUT',
      body: JSON.stringify({
        email_enabled: value.emailEnabled,
        email: value.email,
        delivery_time: value.time,
        frequency: value.frequency,
      }),
    })
  },
  languageToCode,
  codeToLanguage,
}