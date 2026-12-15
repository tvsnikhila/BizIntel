// Categorical palette (validated reference palette, light mode) - assigned in a
// FIXED order and by entity, never by rank, so a filter never repaints a series.
export const SERIES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']

// Stable colour per known entity (regions, business units, categories, channels)
const ENTITY_ORDER = {
  region: ['North', 'South', 'East', 'West', 'Central'],
  business_unit: ['Consumer Electronics', 'Home & Living', 'Fashion & Beauty', 'Grocery & Essentials', 'Sports & Outdoors'],
  category: ['Electronics', 'Home & Kitchen', 'Furniture', 'Apparel', 'Beauty', 'Grocery', 'Sports'],
  channel: ['Retail Store', 'Online Store', 'Mobile App', 'Marketplace'],
  expense: ['Salaries', 'Rent', 'Marketing', 'Logistics', 'Utilities', 'IT & Software'],
}
export function entityColor(kind, name, fallbackIndex = 0) {
  const idx = ENTITY_ORDER[kind]?.indexOf(name)
  return SERIES[(idx >= 0 ? idx : fallbackIndex) % SERIES.length]
}

// Sequential (single hue, light -> dark) for heatmaps
export function sequential(t) {
  const v = Math.max(0, Math.min(1, t || 0))
  const from = [238, 245, 253]
  const to = [22, 83, 154]
  const c = from.map((f, i) => Math.round(f + (to[i] - f) * v))
  return `rgb(${c[0]},${c[1]},${c[2]})`
}

export const GRID = '#e5e7eb'
export const AXIS = '#666666'
export const INK = '#191919'
