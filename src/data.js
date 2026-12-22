export const topics = [
  'Technology',
  'Artificial Intelligence',
  'Cybersecurity',
  'Science',
  'Sports',
  'Politics',
  'Business',
  'Entertainment',
  'Food',
  'Travel',
  'Environment',
]

export const locations = ['Karnataka', 'India', 'Asia', 'Europe', 'United States', 'Global']
export const languages = ['English', 'Hindi', 'Kannada']
export const exclusions = ['Cryptocurrency', 'Celebrity news', 'Sports', 'Politics']
export const sources = [
  'The Hindu',
  'Reuters',
  'BBC News',
  'Deccan Herald',
  'The Economic Times',
  'Associated Press',
  'Nature News',
  'The Guardian',
  'Mint',
  'Wired',
  'ESPN',
  'Prajavani',
  'Dainik Bhaskar',
]

export const initialPreferences = {
  name: '',
  topics: [],
  locations: [],
  language: 'en',
  exclusions: [],
  sources: [],
  additional: '',
}

export const initialEdition = {
  date: new Date().toISOString().slice(0, 10),
  range: '24h',
  storyCount: 6,
  language: 'en',
}

export const initialDelivery = {
  emailEnabled: false,
  email: '',
  time: '07:00',
  frequency: 'daily',
}