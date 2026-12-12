import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { Button, CenterLoader, EmptyState } from '../components/ui';
import { favoritesApi, getErrorMessage, placesApi } from '../config/api';
import { categoryMeta, colors, radius, shadow, spacing } from '../theme';

function InfoRow({ icon, label, value }) {
  if (!value) return null;
  return (
    <View style={styles.infoRow}>
      <Text style={styles.infoIcon}>{icon}</Text>
      <View style={{ flex: 1 }}>
        <Text style={styles.infoLabel}>{label}</Text>
        <Text style={styles.infoValue}>{value}</Text>
      </View>
    </View>
  );
}

export default function PlaceDetailScreen({ navigation, route }) {
  const { placeId } = route.params;
  const [place, setPlace] = useState(null);
  const [isFavorite, setIsFavorite] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [toggling, setToggling] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [placeData, favorites] = await Promise.all([placesApi.get(placeId), favoritesApi.list()]);
      setPlace(placeData);
      setIsFavorite(favorites.some((f) => f.place.id === placeId));
      navigation.setOptions({ title: placeData.name });
    } catch (e) {
      setError(getErrorMessage(e, 'Impossible de charger ce lieu.'));
    } finally {
      setLoading(false);
    }
  }, [placeId, navigation]);

  useEffect(() => {
    load();
  }, [load]);

  const toggleFavorite = async () => {
    if (toggling) return;
    const previous = isFavorite;
    setIsFavorite(!previous); // mise à jour optimiste
    setToggling(true);
    try {
      const result = await favoritesApi.toggle(placeId);
      setIsFavorite(result.is_favorite);
    } catch (e) {
      setIsFavorite(previous);
      Alert.alert('Favoris', getErrorMessage(e));
    } finally {
      setToggling(false);
    }
  };

  const openMaps = () => {
    const query =
      place.latitude != null && place.longitude != null
        ? `${place.latitude},${place.longitude}`
        : encodeURIComponent(`${place.name} Fès Maroc`);
    Linking.openURL(`https://www.google.com/maps/search/?api=1&query=${query}`).catch(() =>
      Alert.alert('Carte', "Impossible d'ouvrir l'application de cartes.")
    );
  };

  const askGuide = () =>
    navigation.navigate('Main', {
      screen: 'Chat',
      params: { prefill: `Parle-moi de ${place.name}`, reset: true, nonce: Date.now() },
    });

  if (loading) return <CenterLoader />;
  if (error || !place) {
    return <EmptyState emoji="📡" title="Oups" subtitle={error} actionLabel="Réessayer" onAction={load} />;
  }

  const cat = categoryMeta(place.category);

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: spacing.xl }}>
      <View style={[styles.hero, { backgroundColor: cat.color }]}>
        <Text style={styles.heroEmoji}>{cat.emoji}</Text>
        <Text style={styles.heroTitle}>{place.name}</Text>
        <View style={styles.tags}>
          <View style={styles.tag}>
            <Text style={styles.tagText}>{cat.label}</Text>
          </View>
          <View style={styles.tag}>
            <Text style={styles.tagText}>📍 {place.quartier}</Text>
          </View>
        </View>
      </View>

      <View style={styles.body}>
        <Text style={styles.description}>{place.short_description}</Text>

        <View style={styles.card}>
          <InfoRow icon="🕒" label="Horaires" value={place.opening_hours} />
          <InfoRow icon="🎟️" label="Tarif d'entrée" value={place.entry_fee} />
          <InfoRow icon="🏘️" label="Quartier" value={place.quartier} />
        </View>

        <Pressable
          onPress={toggleFavorite}
          style={[styles.favBtn, isFavorite && styles.favBtnActive]}
          accessibilityRole="button"
        >
          <Text style={[styles.favText, isFavorite && { color: '#fff' }]}>
            {isFavorite ? '♥ Dans mes favoris' : '♡ Ajouter aux favoris'}
          </Text>
        </Pressable>

        <Button title="💬 Demander au guide" onPress={askGuide} style={{ marginTop: spacing.md }} />
        <Button title="🗺️ Ouvrir dans Maps" variant="outline" onPress={openMaps} style={{ marginTop: spacing.md }} />
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  hero: { padding: spacing.xl, alignItems: 'center' },
  heroEmoji: { fontSize: 48 },
  heroTitle: { color: '#fff', fontSize: 24, fontWeight: '800', textAlign: 'center', marginTop: spacing.sm },
  tags: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', marginTop: spacing.md },
  tag: { backgroundColor: 'rgba(255,255,255,0.22)', borderRadius: radius.pill, paddingHorizontal: 12, paddingVertical: 5, margin: 3 },
  tagText: { color: '#fff', fontWeight: '600', fontSize: 13 },
  body: { padding: spacing.lg },
  description: { fontSize: 15, lineHeight: 23, color: colors.text, marginBottom: spacing.lg },
  card: { backgroundColor: colors.card, borderRadius: radius.md, padding: spacing.lg, ...shadow },
  infoRow: { flexDirection: 'row', marginBottom: spacing.md },
  infoIcon: { fontSize: 22, width: 36 },
  infoLabel: { fontSize: 12, fontWeight: '700', color: colors.textMuted, textTransform: 'uppercase' },
  infoValue: { fontSize: 15, color: colors.text, marginTop: 2, lineHeight: 21 },
  favBtn: {
    marginTop: spacing.lg,
    minHeight: 48,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.danger,
    alignItems: 'center',
    justifyContent: 'center',
  },
  favBtnActive: { backgroundColor: colors.danger },
  favText: { color: colors.danger, fontWeight: '700', fontSize: 16 },
});
