import React, { useCallback, useMemo, useState } from 'react';
import { FlatList, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';

import PlaceCard from '../components/PlaceCard';
import { CenterLoader, Chip, EmptyState } from '../components/ui';
import { favoritesApi, getErrorMessage, placesApi } from '../config/api';
import { CATEGORIES, colors, radius, spacing } from '../theme';

export default function PlacesScreen({ navigation }) {
  const [filter, setFilter] = useState('all'); // 'all' | clé de catégorie | 'favorites'
  const [query, setQuery] = useState('');
  const [places, setPlaces] = useState([]);
  const [favoriteIds, setFavoriteIds] = useState(new Set());
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const favorites = await favoritesApi.list();
      setFavoriteIds(new Set(favorites.map((f) => f.place.id)));
      if (filter === 'favorites') {
        setPlaces(favorites.map((f) => f.place));
      } else {
        setPlaces(await placesApi.list(filter === 'all' ? {} : { category: filter }));
      }
    } catch (e) {
      setError(getErrorMessage(e, 'Impossible de charger les lieux.'));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [filter]);

  // Recharge à chaque retour sur l'écran (les favoris ont pu changer dans la fiche détail)
  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  const selectFilter = (key) => {
    if (key === filter) return;
    setLoading(true);
    setFilter(key);
  };

  const visiblePlaces = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return places;
    return places.filter(
      (p) => p.name.toLowerCase().includes(q) || p.quartier.toLowerCase().includes(q)
    );
  }, [places, query]);

  return (
    <View style={styles.container}>
      <View style={styles.top}>
        <TextInput
          style={styles.search}
          value={query}
          onChangeText={setQuery}
          placeholder="Rechercher un lieu ou un quartier…"
          placeholderTextColor={colors.textMuted}
          autoCorrect={false}
          clearButtonMode="while-editing"
        />
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ paddingVertical: spacing.sm }}>
          <Chip label="Tous" selected={filter === 'all'} onPress={() => selectFilter('all')} />
          {CATEGORIES.map((c) => (
            <Chip
              key={c.key}
              label={c.label}
              emoji={c.emoji}
              selected={filter === c.key}
              onPress={() => selectFilter(c.key)}
            />
          ))}
          <Chip label="Favoris" emoji="♥" selected={filter === 'favorites'} onPress={() => selectFilter('favorites')} />
        </ScrollView>
      </View>

      {loading ? (
        <CenterLoader />
      ) : error ? (
        <EmptyState emoji="📡" title="Oups" subtitle={error} actionLabel="Réessayer" onAction={() => { setLoading(true); load(); }} />
      ) : (
        <FlatList
          data={visiblePlaces}
          keyExtractor={(p) => String(p.id)}
          renderItem={({ item }) => (
            <PlaceCard
              place={item}
              isFavorite={favoriteIds.has(item.id)}
              onPress={() => navigation.navigate('PlaceDetail', { placeId: item.id })}
            />
          )}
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
          ListEmptyComponent={
            <EmptyState
              emoji={filter === 'favorites' ? '♡' : '🔍'}
              title={filter === 'favorites' ? 'Aucun favori pour le moment' : 'Aucun lieu trouvé'}
              subtitle={
                filter === 'favorites'
                  ? 'Ouvrez la fiche d’un lieu et touchez « Ajouter aux favoris ».'
                  : 'Essayez un autre filtre ou une autre recherche.'
              }
            />
          }
          keyboardShouldPersistTaps="handled"
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  top: { paddingHorizontal: spacing.lg, paddingTop: spacing.md },
  search: {
    backgroundColor: colors.card,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    minHeight: 44,
    fontSize: 15,
    color: colors.text,
  },
  list: { padding: spacing.lg, paddingTop: spacing.sm, flexGrow: 1 },
});
