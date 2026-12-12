import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { categoryMeta, colors, radius, shadow, spacing } from '../theme';

export default function PlaceCard({ place, isFavorite, onPress }) {
  const cat = categoryMeta(place.category);
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [styles.card, pressed && { opacity: 0.85 }]}>
      <View style={[styles.strip, { backgroundColor: cat.color }]} />
      <View style={styles.body}>
        <View style={styles.titleRow}>
          <Text style={styles.title} numberOfLines={1}>
            {place.name}
          </Text>
          {isFavorite ? <Text style={styles.heart}>♥</Text> : null}
        </View>
        <Text style={[styles.meta, { color: cat.color }]}>
          {cat.emoji} {cat.label} · {place.quartier}
        </Text>
        <Text style={styles.description} numberOfLines={2}>
          {place.short_description}
        </Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    backgroundColor: colors.card,
    borderRadius: radius.md,
    marginBottom: spacing.md,
    overflow: 'hidden',
    ...shadow,
  },
  strip: { width: 6 },
  body: { flex: 1, padding: spacing.md },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  title: { flex: 1, fontSize: 16, fontWeight: '700', color: colors.text },
  heart: { color: colors.danger, fontSize: 18, marginLeft: spacing.sm },
  meta: { fontSize: 12, fontWeight: '600', marginTop: 2 },
  description: { fontSize: 13, color: colors.textMuted, marginTop: 6, lineHeight: 18 },
});
