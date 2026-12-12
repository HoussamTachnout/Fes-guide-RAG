import React, { useCallback, useState } from 'react';
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';

import { CenterLoader, EmptyState } from '../components/ui';
import { chatApi, getErrorMessage } from '../config/api';
import { colors, radius, shadow, spacing } from '../theme';
import { formatDateTime } from '../utils';

export default function HistoryScreen({ navigation }) {
  const [items, setItems] = useState(null); // null = premier chargement
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      setItems(await chatApi.conversations());
    } catch (e) {
      setError(getErrorMessage(e, "Impossible de charger l'historique."));
      setItems((prev) => prev ?? []);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  const openConversation = (conversation) =>
    navigation.navigate('Chat', { conversationId: conversation.id, nonce: Date.now() });

  if (items === null) return <CenterLoader />;

  return (
    <View style={styles.container}>
      <FlatList
        data={items}
        keyExtractor={(c) => String(c.id)}
        contentContainerStyle={styles.list}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              setRefreshing(true);
              load();
            }}
            tintColor={colors.primary}
          />
        }
        renderItem={({ item }) => (
          <Pressable onPress={() => openConversation(item)} style={({ pressed }) => [styles.card, pressed && { opacity: 0.85 }]}>
            <View style={styles.iconWrap}>
              <Ionicons name="chatbubble-ellipses-outline" size={22} color={colors.primary} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.title} numberOfLines={2}>
                {item.title}
              </Text>
              <Text style={styles.date}>{formatDateTime(item.created_at)}</Text>
            </View>
            <Ionicons name="chevron-forward" size={20} color={colors.textMuted} />
          </Pressable>
        )}
        ListEmptyComponent={
          error ? (
            <EmptyState emoji="📡" title="Oups" subtitle={error} actionLabel="Réessayer" onAction={load} />
          ) : (
            <EmptyState
              emoji="🕘"
              title="Aucune conversation"
              subtitle="Vos échanges avec le guide apparaîtront ici et pourront être rouverts à tout moment."
              actionLabel="Poser une question"
              onAction={() => navigation.navigate('Chat', { reset: true, nonce: Date.now() })}
            />
          )
        }
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  list: { padding: spacing.lg, flexGrow: 1 },
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: spacing.md,
    marginBottom: spacing.md,
    ...shadow,
  },
  iconWrap: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: '#E8EEF7',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: spacing.md,
  },
  title: { fontSize: 15, fontWeight: '600', color: colors.text },
  date: { fontSize: 12, color: colors.textMuted, marginTop: 3 },
});
