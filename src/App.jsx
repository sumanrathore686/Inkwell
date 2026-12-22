import { useEffect, useMemo, useState } from 'react'
import { api } from './api.js'
import {
  exclusions,
  initialDelivery,
  initialEdition,
  initialPreferences,
  languages,
  locations,
  sources,
  topics,
} from './data.js'

const pages = [
  { id: 'today', label: "Today's Edition" },
  { id: 'preferences', label: 'Preferences' },
  { id: 'print', label: 'Print Edition' },
  { id: 'delivery', label: 'Delivery' },
]

const editionCopy = {
  en: {
    tagline: 'Your interests. Your stories. Your edition.',
    dayDispatches: "The day's dispatches",
    today: "Today's Edition",
    print: "Download today's PDF",
    edition: 'Edition',
    empty: 'No collected articles are available yet. Collect current RSS stories to prepare your edition.',
    collect: 'Collect latest RSS stories',
    noBody: 'The publisher did not make full article text available. The description shown is not the full article.',
    fullText: 'Full article text',
    feedDescription: 'Publisher feed description (not full text)',
    partialNote: 'Publisher description · full text unavailable',
    end: 'End of this edition',
    prepared: 'Prepared for',
    status: 'News service',
    rank: 'Relevance',
  },
  hi: {
    tagline: 'आपकी रुचियाँ। आपकी खबरें। आपका संस्करण।',
    dayDispatches: 'आज की खबरें',
    today: 'आज का संस्करण',
    print: 'आज की PDF डाउनलोड करें',
    edition: 'संस्करण',
    empty: 'अभी कोई समाचार लेख उपलब्ध नहीं है। अपना संस्करण तैयार करने के लिए नवीनतम RSS समाचार प्राप्त करें।',
    collect: 'नवीनतम RSS समाचार प्राप्त करें',
    noBody: 'प्रकाशक ने पूरा लेख उपलब्ध नहीं कराया। दिखाई गई जानकारी पूरा लेख नहीं है।',
    fullText: 'पूरा लेख',
    feedDescription: 'प्रकाशक का फ़ीड विवरण (पूरा लेख नहीं)',
    partialNote: 'प्रकाशक का विवरण · पूरा लेख उपलब्ध नहीं',
    end: 'इस संस्करण का अंत',
    prepared: 'के लिए तैयार',
    status: 'समाचार सेवा',
    rank: 'प्रासंगिकता',
  },
  kn: {
    tagline: 'ನಿಮ್ಮ ಆಸಕ್ತಿಗಳು. ನಿಮ್ಮ ಸುದ್ದಿಗಳು. ನಿಮ್ಮ ಆವೃತ್ತಿ.',
    dayDispatches: 'ಇಂದಿನ ಸುದ್ದಿಗಳು',
    today: 'ಇಂದಿನ ಆವೃತ್ತಿ',
    print: 'ಇಂದಿನ PDF ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ',
    edition: 'ಆವೃತ್ತಿ',
    empty: 'ಇನ್ನೂ ಸಂಗ್ರಹಿಸಿದ ಲೇಖನಗಳಿಲ್ಲ. ನಿಮ್ಮ ಆವೃತ್ತಿಗಾಗಿ ಇತ್ತೀಚಿನ RSS ಸುದ್ದಿಗಳನ್ನು ಸಂಗ್ರಹಿಸಿ.',
    collect: 'ಇತ್ತೀಚಿನ RSS ಸುದ್ದಿಗಳನ್ನು ಸಂಗ್ರಹಿಸಿ',
    noBody: 'ಪ್ರಕಾಶಕರು ಪೂರ್ಣ ಲೇಖನವನ್ನು ಒದಗಿಸಿಲ್ಲ. ತೋರಿಸಿರುವ ವಿವರಣೆ ಪೂರ್ಣ ಲೇಖನವಲ್ಲ.',
    fullText: 'ಪೂರ್ಣ ಲೇಖನ',
    feedDescription: 'ಪ್ರಕಾಶಕರ ಫೀಡ್ ವಿವರಣೆ (ಪೂರ್ಣ ಲೇಖನವಲ್ಲ)',
    partialNote: 'ಪ್ರಕಾಶಕರ ವಿವರಣೆ · ಪೂರ್ಣ ಲೇಖನ ಲಭ್ಯವಿಲ್ಲ',
    end: 'ಈ ಆವೃತ್ತಿಯ ಅಂತ್ಯ',
    prepared: 'ಇವರಿಗಾಗಿ ಸಿದ್ಧಪಡಿಸಲಾಗಿದೆ',
    status: 'ಸುದ್ದಿ ಸೇವೆ',
    rank: 'ಪ್ರಸ್ತುತತೆ',
  },
}

const navCopy = {
  en: ["Today's Edition", 'Preferences', 'Print Edition', 'Delivery'],
  hi: ['आज का संस्करण', 'प्राथमिकताएँ', 'प्रिंट संस्करण', 'वितरण'],
  kn: ['ಇಂದಿನ ಆವೃತ್ತಿ', 'ಆದ್ಯತೆಗಳು', 'ಮುದ್ರಣ ಆವೃತ್ತಿ', 'ವಿತರಣೆ'],
}

const todayLabel = new Intl.DateTimeFormat('en', {
  weekday: 'long', month: 'long', day: 'numeric', year: 'numeric',
}).format(new Date())

function readSaved(key, fallback) {
  try {
    const saved = window.localStorage.getItem(key)
    return saved ? { ...fallback, ...JSON.parse(saved) } : fallback
  } catch {
    return fallback
  }
}

function localizedDate(date, language) {
  if (!date) return ''
  const locale = { en: 'en', hi: 'hi-IN', kn: 'kn-IN' }[language] || 'en'
  return new Intl.DateTimeFormat(locale, { month: 'long', day: 'numeric', year: 'numeric' }).format(new Date(date))
}

function Masthead({ page, onNavigate, connection, language }) {
  const isHome = page === 'home'
  const navLabels = navCopy[language] || navCopy.en
  const connectionLabel = connection === 'connected' ? 'API CONNECTED' : connection === 'offline' ? 'BACKEND OFFLINE' : 'CONNECTING'
  return (
    <header className={`site-header ${isHome ? 'site-header-home' : ''}`}>
      <div className="metadata-row">
        <span>VOL. I <i>/</i> NO. 01</span>
        <span className="metadata-date">{todayLabel}</span>
        <span className="preview-stamp">{connectionLabel}</span>
      </div>
      <button className={`wordmark ${isHome ? '' : 'wordmark-small'}`} onClick={() => onNavigate('home')} aria-label="Inkwell home">Inkwell</button>
      <p className="tagline">{isHome ? (editionCopy[language] || editionCopy.en).tagline : "The Editor's Desk"}</p>
      <div className="masthead-rule" />
      <nav className="editorial-nav" aria-label="Main navigation">
        {pages.map((item, index) => (
          <button key={item.id} className={page === item.id ? 'nav-link active' : 'nav-link'} onClick={() => onNavigate(item.id)} aria-current={page === item.id ? 'page' : undefined}>
            {navLabels[index]}{index < pages.length - 1 && <span className="nav-separator" aria-hidden="true">/</span>}
          </button>
        ))}
      </nav>
      <div className="nav-rule" />
    </header>
  )
}

function SectionLabel({ children }) {
  return <p className="section-label">{children}</p>
}

function ActionButton({ children, onClick, secondary = false, type = 'button', disabled = false }) {
  return <button type={type} disabled={disabled} className={`action-button ${secondary ? 'action-secondary' : ''}`} onClick={onClick}>{children}</button>
}

function ChipGroup({ label, options, selected, onToggle, tone = 'ink', single = false }) {
  return (
    <fieldset className="form-section">
      <legend className="form-label">{label}</legend>
      <div className="chip-list">
        {options.map((option) => {
          const pressed = single ? selected === option : selected.includes(option)
          return <button key={option} type="button" className={`choice-chip ${pressed ? `is-selected ${tone}` : ''}`} aria-pressed={pressed} onClick={() => onToggle(option)}>{option}</button>
        })}
      </div>
    </fieldset>
  )
}

function ErrorMessage({ children }) {
  if (!children) return null
  return <p className="service-error" role="alert">{children}</p>
}

function HomePage({ navigate, headlines, onCollect, busy, error, connection }) {
  return (
    <main className="page-shell home-page">
      <section className="home-editorial">
        <div className="home-lead">
          <SectionLabel>Extra! A newspaper printed for one reader</SectionLabel>
          <h1>The morning paper, rebuilt around what you actually care about.</h1>
          <p className="home-deck">A quieter way to keep up. Choose the subjects, places and voices that matter to you; Inkwell brings them together in a paper of your own.</p>
          <div className="home-actions">
            <ActionButton onClick={() => navigate('preferences')}>Create my edition</ActionButton>
            <ActionButton secondary onClick={() => navigate('today')}>Explore today's news</ActionButton>
          </div>
          {connection === 'offline' && <ErrorMessage>{error || 'The news backend is unavailable. Start FastAPI to collect and read live RSS articles.'}</ErrorMessage>}
        </div>
        <aside className="wire-column">
          <SectionLabel>From the wires this hour</SectionLabel>
          <p className="wire-intro">Recent articles collected from configured publishers</p>
          <div className="wire-list">
            {headlines.slice(0, 4).map((story) => (
              <article className="wire-story" key={story.id}>
                <span className="eyebrow">{story.category}</span>
                <h2>{story.title}</h2>
                <span className="wire-source">{story.source}</span>
              </article>
            ))}
            {headlines.length === 0 && <p className="wire-empty">No articles have been collected yet.</p>}
          </div>
          <ActionButton secondary disabled={busy} onClick={onCollect}>{busy ? 'Collecting feeds…' : 'Collect RSS headlines'}</ActionButton>
          {connection === 'connected' && error && <ErrorMessage>{error}</ErrorMessage>}
        </aside>
      </section>
      <footer className="newspaper-footer"><span>Printed for the curious</span><span>Made to be read, not scrolled</span><span>Inkwell · Vol. I</span></footer>
    </main>
  )
}

function PreferencesPage({ preferences, setPreferences, onSave, busy, error }) {
  const update = (key, value) => setPreferences((current) => ({ ...current, [key]: value }))
  const toggle = (key) => (value) => {
    const selected = preferences[key]
    update(key, selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value])
  }
  return (
    <main className="page-shell content-page">
      <SectionLabel>Correspondence to the editor</SectionLabel>
      <h1 className="page-title">What shall we print for you?</h1>
      <p className="page-intro">Your preferences are stored with your Inkwell profile.</p>
      <ErrorMessage>{error}</ErrorMessage>
      <form className="preferences-form" onSubmit={(event) => { event.preventDefault(); onSave() }}>
        <div className="form-row name-row"><label className="form-label" htmlFor="reader-name">Your name, for the masthead</label><input id="reader-name" className="editor-input" value={preferences.name} onChange={(event) => update('name', event.target.value)} placeholder="Name or preferred edition title" /></div>
        <ChipGroup label="Topics" options={topics} selected={preferences.topics} onToggle={toggle('topics')} />
        <ChipGroup label="Locations" options={locations} selected={preferences.locations} onToggle={toggle('locations')} />
        <ChipGroup label="Languages" options={languages} selected={api.codeToLanguage[preferences.language] || 'English'} onToggle={(value) => update('language', api.languageToCode[value])} single />
        <ChipGroup label="Leave out" options={exclusions} selected={preferences.exclusions} onToggle={toggle('exclusions')} tone="burgundy" />
        <ChipGroup label="Sources" options={sources} selected={preferences.sources} onToggle={toggle('sources')} />
        <div className="form-row"><label className="form-label" htmlFor="additional-interests">In your own words <span>(optional)</span></label><textarea id="additional-interests" className="editor-input editor-textarea" value={preferences.additional} onChange={(event) => update('additional', event.target.value)} placeholder="I follow Indian space missions and startup funding in Bengaluru..." rows="4" /></div>
        <div className="form-submit-row"><ActionButton type="submit" disabled={busy}>{busy ? 'Saving and preparing…' : 'Save & print my edition'}</ActionButton></div>
      </form>
    </main>
  )
}

function Story({ story, preferenceTopics, onOpen, language }) {
  const matchedTopic = preferenceTopics.find((topic) => topic.toLowerCase() === story.title.toLowerCase() || story.recommendation_explanation?.toLowerCase().includes(topic.toLowerCase()))
  return (
    <article className="edition-story">
      <div className="story-meta"><span className="eyebrow">{story.category}</span><span>{localizedDate(story.published_at, language)}</span></div>
      <button className="story-headline" onClick={() => onOpen(story)}>{story.title}</button>
      <p className="story-summary">{story.summary || story.description}</p>
      {story.summary_source === 'feed_description' && <p className="story-explanation">{(editionCopy[language] || editionCopy.en).partialNote}</p>}
      <div className="story-credit"><a href={story.url} target="_blank" rel="noreferrer">{story.source}</a>{story.relevance_score > 0 && <span className="match-note">{(editionCopy[language] || editionCopy.en).rank}: {Math.round(story.relevance_score * 100)}%</span>}</div>
      {story.recommendation_explanation && <p className="story-explanation">{story.recommendation_explanation}</p>}
      {matchedTopic && <span className="match-note">Matches: {matchedTopic}</span>}
    </article>
  )
}

function EditionPage({ preferences, editionResult, news, onGenerate, onCollect, onDownload, onOpenStory, busy, error, newsError }) {
  const contentLanguage = editionResult?.language || preferences.language
  const copy = editionCopy[contentLanguage] || editionCopy.en
  const displayArticles = editionResult?.articles || news
  const date = editionResult?.published_at || new Date().toISOString()
  return (
    <main className="page-shell edition-page">
      <div className="edition-topline"><span>VOL. I · {copy.edition} {editionResult?.edition_id || '—'}</span><span>{localizedDate(date, contentLanguage)}</span><span>{editionResult ? editionResult.ranking_method.toUpperCase() : copy.status.toUpperCase()}</span></div>
      <div className="edition-masthead"><span className="edition-kicker">{preferences.name ? `${copy.prepared} ${preferences.name}` : copy.today}</span><h1>Inkwell</h1><p>{copy.tagline}</p></div>
      <div className="edition-rule-double" />
      <div className="edition-heading-row"><div><SectionLabel>{copy.dayDispatches}</SectionLabel><h2 className="edition-title">{copy.today}</h2></div><div className="edition-actions"><ActionButton secondary disabled={busy} onClick={onGenerate}>{busy ? 'Preparing edition…' : 'Generate edition'}</ActionButton>{editionResult && <ActionButton onClick={onDownload}>Download PDF</ActionButton>}</div></div>
      <ErrorMessage>{error || newsError}</ErrorMessage>
      {displayArticles.length === 0 ? (
        <div className="empty-edition"><p>{copy.empty}</p><ActionButton secondary disabled={busy} onClick={onCollect}>{busy ? 'Collecting feeds…' : copy.collect}</ActionButton></div>
      ) : (
        <div className="edition-columns">
          {[displayArticles.filter((_, index) => index % 3 === 0), displayArticles.filter((_, index) => index % 3 === 1), displayArticles.filter((_, index) => index % 3 === 2)].map((column, index) => <section className="edition-column" key={index} aria-label={`Editorial column ${index + 1}`}>{column.map((story) => <Story key={story.id} story={story} preferenceTopics={preferences.topics} onOpen={onOpenStory} language={contentLanguage} />)}</section>)}
        </div>
      )}
      <footer className="edition-bottom"><span>{copy.end}</span><span>{copy.today}</span></footer>
    </main>
  )
}

function PrintEditionPage({ preferences, edition, setEdition, onLanguageChange, onGenerate, busy, error }) {
  const update = (key, value) => setEdition((current) => ({ ...current, [key]: value }))
  return (
    <main className="page-shell content-page print-config-page">
      <SectionLabel>At the composing desk</SectionLabel><h1 className="page-title">Create Your Edition</h1><p className="page-intro">Choose the issue date, coverage window and length of your newspaper.</p>
      <ErrorMessage>{error}</ErrorMessage>
      <form className="config-form" onSubmit={(event) => { event.preventDefault(); onGenerate() }}>
        <div className="config-row"><label className="form-label" htmlFor="edition-date">Edition date</label><input id="edition-date" className="editor-input short-input" type="date" value={edition.date} onChange={(event) => update('date', event.target.value)} /></div>
        <div className="config-row"><label className="form-label" htmlFor="edition-range">Time range</label><select id="edition-range" className="editor-input short-input" value={edition.range} onChange={(event) => update('range', event.target.value)}><option value="24h">Past 24 hours</option><option value="3d">Past 3 days</option><option value="7d">Past week</option></select></div>
        <div className="config-row slider-row"><label className="form-label" htmlFor="story-count">Stories per edition <strong>{edition.storyCount}</strong></label><input id="story-count" className="editor-slider" type="range" min="3" max="12" value={edition.storyCount} onChange={(event) => update('storyCount', Number(event.target.value))} /><div className="range-ends"><span>3 stories</span><span>12 stories</span></div></div>
        <div className="config-row"><label className="form-label" htmlFor="edition-language">Edition language</label><select id="edition-language" className="editor-input short-input" value={preferences.language} onChange={(event) => onLanguageChange(event.target.value)}>{languages.map((language) => <option key={language} value={api.languageToCode[language]}>{language}</option>)}</select></div>
        <div className="config-row selected-topics"><span className="form-label">Topics on your desk</span><div className="chip-list">{(preferences.topics.length ? preferences.topics : ['All available topics']).map((topic) => <span className="choice-chip is-selected ink" key={topic}>{topic}</span>)}</div></div>
        <div className="form-submit-row config-submit"><ActionButton type="submit" disabled={busy}>{busy ? 'Preparing edition…' : 'Generate edition'}</ActionButton></div>
      </form>
    </main>
  )
}

function DeliveryPage({ delivery, setDelivery, onSaveDelivery, onPreview, busy, error }) {
  const update = (key, value) => setDelivery((current) => ({ ...current, [key]: value }))
  return (
    <main className="page-shell content-page delivery-page">
      <SectionLabel>By post, or by first light</SectionLabel><h1 className="page-title">Delivery</h1><p className="page-intro">Delivery preferences are saved to your profile. Email sending requires a separately configured delivery provider.</p>
      <ErrorMessage>{error}</ErrorMessage>
      <div className="delivery-form">
        <section className="delivery-section"><div><h2>Print or save a copy</h2><p>Download the PDF generated from your saved Inkwell edition.</p></div><ActionButton secondary onClick={onPreview}>Preview edition</ActionButton></section>
        <section className="delivery-section delivery-email-section"><div><h2>Email delivery preferences</h2><p>Save an address and preferred schedule. No email will be sent until a delivery service is configured.</p></div><label className="switch-label"><input type="checkbox" checked={delivery.emailEnabled} onChange={(event) => update('emailEnabled', event.target.checked)} /><span>Save these preferences</span></label></section>
        <div className={`delivery-fields ${delivery.emailEnabled ? '' : 'is-muted'}`}>
          <div className="config-row"><label className="form-label" htmlFor="delivery-email">Email address</label><input id="delivery-email" className="editor-input short-input" type="email" value={delivery.email} onChange={(event) => update('email', event.target.value)} placeholder="reader@example.com" disabled={!delivery.emailEnabled} /></div>
          <div className="config-row"><label className="form-label" htmlFor="delivery-time">Preferred delivery time</label><input id="delivery-time" className="editor-input short-input" type="time" value={delivery.time} onChange={(event) => update('time', event.target.value)} disabled={!delivery.emailEnabled} /></div>
          <div className="config-row"><label className="form-label" htmlFor="delivery-frequency">Frequency</label><select id="delivery-frequency" className="editor-input short-input" value={delivery.frequency} onChange={(event) => update('frequency', event.target.value)} disabled={!delivery.emailEnabled}><option value="daily">Every day</option><option value="weekdays">Weekdays</option><option value="weekly">Once a week</option></select></div>
        </div>
        <div className="form-submit-row delivery-submit"><ActionButton disabled={busy} onClick={onSaveDelivery}>{busy ? 'Saving…' : 'Save delivery preferences'}</ActionButton></div>
      </div>
    </main>
  )
}

function ArticleDialog({ story, onClose, loading, error, language }) {
  useEffect(() => {
    if (!story) return undefined
    const onKeyDown = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [story, onClose])
  if (!story) return null
  const copy = editionCopy[language] || editionCopy.en
  return (
    <div className="dialog-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section className="article-dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
        <button className="dialog-close" onClick={onClose} aria-label="Close article">Close ×</button><SectionLabel>{story.category}</SectionLabel><h2 id="dialog-title">{story.title}</h2>
        {loading ? <p>Loading publisher article…</p> : <>
          <ErrorMessage>{error}</ErrorMessage>
          {story.summary && <p className="dialog-summary">{story.summary}</p>}
          {story.extraction_status === 'extracted' && story.body ? <><h3>{copy.fullText}</h3><p>{story.body}</p></> : <p className="article-unavailable">{copy.noBody}{story.description ? ` ${copy.feedDescription}: ${story.description}` : ''}</p>}
          <div className="story-credit"><a href={story.url} target="_blank" rel="noreferrer">{story.source}</a><span>{story.extraction_status}</span></div>
        </>}
      </section>
    </div>
  )
}

export default function App() {
  const [page, setPage] = useState('home')
  const [connection, setConnection] = useState('checking')
  const [preferences, setPreferences] = useState(initialPreferences)
  const [edition, setEdition] = useState(() => readSaved('inkwell-edition-config', initialEdition))
  const [delivery, setDelivery] = useState(initialDelivery)
  const [news, setNews] = useState([])
  const [newsError, setNewsError] = useState('')
  const [editionResult, setEditionResult] = useState(null)
  const [notice, setNotice] = useState('')
  const [activeStory, setActiveStory] = useState(null)
  const [articleLoading, setArticleLoading] = useState(false)
  const [articleError, setArticleError] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { window.localStorage.setItem('inkwell-edition-config', JSON.stringify(edition)) }, [edition])
  useEffect(() => {
    let mounted = true
    api.health().then(async () => {
      if (!mounted) return
      setConnection('connected')
      const [savedPreferences, savedDelivery] = await Promise.all([api.getPreferences(), api.getDelivery()])
      if (!mounted) return
      setPreferences(savedPreferences)
      setDelivery(savedDelivery)
      try {
        const savedEdition = await api.getLatestEdition()
        if (mounted) setEditionResult(savedEdition)
      } catch (requestError) {
        if (mounted && requestError.status !== 404) setError(requestError.message)
      }
      try {
        const savedNews = await api.getNews()
        if (mounted) setNews(savedNews.articles || [])
      } catch (requestError) {
        if (mounted) setNewsError(requestError.message)
      }
    }).catch((requestError) => {
      if (mounted) {
        setConnection('offline')
        setError(requestError.message)
      }
    })
    return () => { mounted = false }
  }, [])
  useEffect(() => {
    if (!notice) return undefined
    const timeout = window.setTimeout(() => setNotice(''), 4500)
    return () => window.clearTimeout(timeout)
  }, [notice])

  const navigate = (nextPage) => {
    setPage(nextPage)
    setNotice('')
    setError('')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const collectNews = async () => {
    setBusy(true)
    setError('')
    setNewsError('')
    try {
      const result = await api.collectNews()
      const current = await api.getNews()
      setNews(current.articles || [])
      if (!current.articles?.length) {
        setNewsError(result.feed_errors?.length ? `No RSS articles were collected. ${result.feed_errors.slice(0, 2).join(' ')}` : 'No articles are available from the configured RSS feeds.')
      } else {
        setNotice(`Collected ${result.collected} new article${result.collected === 1 ? '' : 's'}; ${current.articles.length} are available.`)
      }
    } catch (requestError) {
      setError(requestError.message)
      setNewsError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const generateEdition = async () => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api.savePreferences(preferences)
      const result = await api.generateEdition({ ...edition, language: preferences.language })
      setEditionResult(result)
      setNews(result.articles || [])
      setPage('today')
      setNotice(`Edition ${result.edition_id} is ready. Ranking: ${result.ranking_method}.`)
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const openArticle = async (story) => {
    setActiveStory(story)
    setArticleError('')
    if (story.body && story.extraction_status !== 'pending') return
    setArticleLoading(true)
    try {
      const detailed = await api.getArticle(story.id, editionResult?.language || preferences.language)
      setActiveStory(detailed)
    } catch (requestError) {
      setArticleError(requestError.message)
    } finally {
      setArticleLoading(false)
    }
  }

  const downloadPdf = async () => {
    if (!editionResult?.edition_id) {
      setError('Generate an edition before downloading its PDF.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const blob = await api.downloadPdf(editionResult.edition_id)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `inkwell-edition-${editionResult.edition_id}-${editionResult.language}.pdf`
      anchor.click()
      URL.revokeObjectURL(url)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const saveDelivery = async () => {
    setBusy(true)
    setError('')
    try {
      await api.saveDelivery(delivery)
      setNotice('Delivery preferences saved to your profile. No email has been sent.')
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const visibleNews = useMemo(() => news, [news])
  const language = preferences.language || 'en'

  return (
    <div className="app-shell">
      <Masthead page={page} onNavigate={navigate} connection={connection} language={language} />
      {page === 'home' && <HomePage navigate={navigate} headlines={visibleNews} onCollect={collectNews} busy={busy} error={newsError || error} connection={connection} />}
      {page === 'preferences' && <PreferencesPage preferences={preferences} setPreferences={setPreferences} onSave={generateEdition} busy={busy} error={error} />}
      {page === 'today' && <EditionPage preferences={preferences} editionResult={editionResult} articles={editionResult?.articles || []} news={visibleNews} onGenerate={generateEdition} onCollect={collectNews} onDownload={downloadPdf} onOpenStory={openArticle} busy={busy} error={error} newsError={newsError} />}
      {page === 'print' && <PrintEditionPage preferences={preferences} edition={edition} setEdition={setEdition} onLanguageChange={(value) => setPreferences((current) => ({ ...current, language: value }))} onGenerate={generateEdition} busy={busy} error={error} />}
      {page === 'delivery' && <DeliveryPage delivery={delivery} setDelivery={setDelivery} onSaveDelivery={saveDelivery} onPreview={() => navigate('today')} busy={busy} error={error} />}
      {notice && <div className="notice" role="status">{notice}</div>}
      <ArticleDialog story={activeStory} onClose={() => setActiveStory(null)} loading={articleLoading} error={articleError} language={editionResult?.language || language} />
    </div>
  )
}
