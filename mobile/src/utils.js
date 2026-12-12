// Le backend (SQLite) renvoie des dates UTC parfois sans suffixe de fuseau : on force l'UTC.
export function parseServerDate(value) {
  if (!value) return null;
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(value);
  const date = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDateTime(value) {
  const d = parseServerDate(value);
  if (!d) return '';
  const day = d.toLocaleDateString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' });
  const time = d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  return `${day} · ${time}`;
}

// Nettoie le texte avant lecture vocale (retire la mise en forme Markdown éventuelle)
export function cleanForSpeech(text) {
  return text.replace(/[*_#`>~]/g, '').replace(/\s*\n+\s*/g, ' ').trim();
}

// Choix approximatif de la voix : écriture arabe -> arabe, sinon anglais/français
export function guessSpeechLanguage(text, preferred) {
  if (/[\u0600-\u06FF]/.test(text)) return 'ar';
  const englishHits = (text.match(/\b(the|and|is|are|of|to|you|for|with|in|it)\b/gi) || []).length;
  if (englishHits >= 3) return 'en-US';
  return preferred === 'en' ? 'en-US' : 'fr-FR';
}
