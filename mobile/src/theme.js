export const colors = {
  primary: '#1F4E8C',     // bleu de Fès
  primaryDark: '#163A6B',
  accent: '#C9A227',      // or
  bg: '#F6F3EC',
  card: '#FFFFFF',
  text: '#1D2433',
  textMuted: '#6B7280',
  border: '#E5E0D5',
  danger: '#C0392B',
  dangerBg: '#FDECEA',
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24 };
export const radius = { sm: 8, md: 14, lg: 20, pill: 999 };

export const shadow = {
  shadowColor: '#000',
  shadowOpacity: 0.08,
  shadowRadius: 8,
  shadowOffset: { width: 0, height: 2 },
  elevation: 2,
};

export const CATEGORIES = [
  { key: 'monument', label: 'Monuments', emoji: '🏛️', color: '#1F4E8C' },
  { key: 'artisanat', label: 'Artisanat', emoji: '🧵', color: '#B5651D' },
  { key: 'gastronomie', label: 'Gastronomie', emoji: '🍽️', color: '#2E7D5B' },
  { key: 'pratique', label: 'Pratique', emoji: '🧭', color: '#6B4E9B' },
];

export const categoryMeta = (key) =>
  CATEGORIES.find((c) => c.key === key) || { key, label: key, emoji: '📍', color: colors.primary };

export const LANGUAGES = [
  { key: 'fr', label: 'Français' },
  { key: 'en', label: 'English' },
  { key: 'darija', label: 'Darija' },
];
