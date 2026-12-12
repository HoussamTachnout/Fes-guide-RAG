import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, radius, shadow, spacing } from '../theme';

export default function MessageBubble({ message, speaking, onSpeak, onSourcePress, onRetry }) {
  if (message.sender === 'USER') {
    return (
      <View style={[styles.row, styles.rowUser]}>
        <View style={[styles.bubble, styles.userBubble]}>
          <Text style={styles.userText} selectable>
            {message.content}
          </Text>
        </View>
      </View>
    );
  }

  if (message.error) {
    return (
      <View style={styles.row}>
        <View style={[styles.bubble, styles.errorBubble]}>
          <Text style={styles.errorText}>⚠️ {message.content}</Text>
          <Pressable onPress={onRetry} style={styles.retry} hitSlop={8}>
            <Text style={styles.retryText}>Réessayer</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  const sources = message.sources || [];
  return (
    <View style={styles.row}>
      <View style={[styles.bubble, styles.botBubble]}>
        <Text style={styles.botText} selectable>
          {message.content}
        </Text>

        {sources.length > 0 ? (
          <View style={styles.sourcesBlock}>
            <Text style={styles.sourcesLabel}>Sources</Text>
            <View style={styles.sourcesRow}>
              {sources.map((s) => (
                <Pressable key={s.place_id} onPress={() => onSourcePress(s)} style={styles.badge} hitSlop={4}>
                  <Text style={styles.badgeText} numberOfLines={1}>
                    📍 {s.place_name}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>
        ) : null}

        <Pressable onPress={onSpeak} style={styles.speakBtn} hitSlop={8} accessibilityRole="button">
          <Text style={styles.speakText}>{speaking ? '⏹ Arrêter' : '🔊 Écouter'}</Text>
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { marginBottom: spacing.md, flexDirection: 'row' },
  rowUser: { justifyContent: 'flex-end' },
  bubble: { maxWidth: '86%', borderRadius: radius.lg, paddingHorizontal: 14, paddingVertical: 10 },
  userBubble: { backgroundColor: colors.primary, borderBottomRightRadius: 4 },
  userText: { color: '#fff', fontSize: 15, lineHeight: 21 },
  botBubble: { backgroundColor: colors.card, borderBottomLeftRadius: 4, ...shadow },
  botText: { color: colors.text, fontSize: 15, lineHeight: 22 },
  sourcesBlock: { marginTop: spacing.md, paddingTop: spacing.sm, borderTopWidth: 1, borderTopColor: colors.border },
  sourcesLabel: { fontSize: 11, fontWeight: '700', color: colors.textMuted, textTransform: 'uppercase', marginBottom: 6 },
  sourcesRow: { flexDirection: 'row', flexWrap: 'wrap' },
  badge: {
    backgroundColor: '#E8EEF7',
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 5,
    marginRight: 6,
    marginBottom: 6,
    maxWidth: '100%',
  },
  badgeText: { color: colors.primary, fontSize: 12, fontWeight: '600' },
  speakBtn: { alignSelf: 'flex-start', marginTop: spacing.xs, paddingVertical: 4 },
  speakText: { color: colors.primary, fontSize: 13, fontWeight: '600' },
  errorBubble: { backgroundColor: colors.dangerBg, borderBottomLeftRadius: 4 },
  errorText: { color: colors.danger, fontSize: 14, lineHeight: 20 },
  retry: { alignSelf: 'flex-start', marginTop: spacing.sm },
  retryText: { color: colors.danger, fontWeight: '700' },
});
