import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  KeyboardAvoidingView,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useHeaderHeight } from '@react-navigation/elements';
import { Ionicons } from '@expo/vector-icons';
import * as Speech from 'expo-speech';

import MessageBubble from '../components/MessageBubble';
import { CenterLoader, Chip } from '../components/ui';
import { chatApi, getErrorMessage, placesApi } from '../config/api';
import { useAuth } from '../context/AuthContext';
import { CATEGORIES, colors, radius, shadow, spacing } from '../theme';
import { cleanForSpeech, guessSpeechLanguage } from '../utils';

const SUGGESTIONS = {
  fr: [
    'Quels sont les horaires et le tarif du musée Batha ?',
    'Comment visiter les tanneries Chouara ?',
    'Que goûter à Fès ?',
    'Quels conseils pour visiter la médina ?',
  ],
  en: [
    'What are the opening hours and fee of the Batha Museum?',
    'How can I visit the Chouara tanneries?',
    'What food should I try in Fès?',
    'Any tips for visiting the medina?',
  ],
  darija: ['شنو هي أحسن الأماكن لزيارة فاس؟', 'شحال ثمن الدخول لمتحف البطحة؟', 'فين نقدر ناكل الماكلة الفاسية؟'],
};

export default function ChatScreen({ navigation, route }) {
  const { user } = useAuth();
  const headerHeight = useHeaderHeight();
  const listRef = useRef(null);
  const speakingRef = useRef(null);

  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [speakingId, setSpeakingId] = useState(null);

  const [filters, setFilters] = useState({ quartier: null, category: null });
  const [showFilters, setShowFilters] = useState(false);
  const [quartiers, setQuartiers] = useState([]);

  const activeFilters = (filters.quartier ? 1 : 0) + (filters.category ? 1 : 0);

  // --- Liste des quartiers pour les filtres rapides ---
  useEffect(() => {
    placesApi
      .list()
      .then((places) => setQuartiers([...new Set(places.map((p) => p.quartier))].sort()))
      .catch(() => {});
  }, []);

  // --- Voix : état partagé via ref pour éviter les courses entre callbacks ---
  const clearSpeaking = useCallback((id) => {
    if (speakingRef.current === id) {
      speakingRef.current = null;
      setSpeakingId(null);
    }
  }, []);

  const stopSpeech = useCallback(() => {
    Speech.stop();
    speakingRef.current = null;
    setSpeakingId(null);
  }, []);

  useFocusEffect(useCallback(() => stopSpeech, [stopSpeech])); // coupe la voix en quittant l'écran

  const handleSpeak = (message) => {
    if (speakingRef.current === message.id) {
      stopSpeech();
      return;
    }
    Speech.stop();
    speakingRef.current = message.id;
    setSpeakingId(message.id);
    Speech.speak(cleanForSpeech(message.content), {
      language: guessSpeechLanguage(message.content, user?.preferred_language),
      rate: 0.95,
      onDone: () => clearSpeaking(message.id),
      onStopped: () => clearSpeaking(message.id),
      onError: () => clearSpeaking(message.id),
    });
  };

  // --- Nouvelle conversation ---
  const startNew = useCallback(() => {
    stopSpeech();
    setMessages([]);
    setConversationId(null);
    setInput('');
  }, [stopSpeech]);

  useLayoutEffect(() => {
    navigation.setOptions({
      headerLeft: () => (
        <Pressable onPress={startNew} hitSlop={8} style={{ paddingLeft: 12 }} accessibilityLabel="Nouvelle conversation">
          <Ionicons name="create-outline" size={24} color="#fff" />
        </Pressable>
      ),
    });
  }, [navigation, startNew]);

  // --- Rechargement d'une conversation (depuis l'historique) ---
  const loadConversation = useCallback(
    async (id) => {
      stopSpeech();
      setLoadingHistory(true);
      try {
        const data = await chatApi.history(id);
        setMessages(
          data.messages.map((m) => ({
            id: `srv-${m.id}`,
            sender: m.sender,
            content: m.content,
            sources: m.sources,
          }))
        );
        setConversationId(data.conversation_id);
      } catch (e) {
        Alert.alert('Conversation', getErrorMessage(e));
      } finally {
        setLoadingHistory(false);
      }
    },
    [stopSpeech]
  );

  // Paramètres de navigation : conversationId (historique) ou prefill (fiche d'un lieu)
  useEffect(() => {
    const p = route.params;
    if (!p) return;
    if (p.conversationId) {
      loadConversation(p.conversationId);
    } else if (p.reset) {
      startNew();
    }
    if (p.prefill) setInput(p.prefill);
  }, [route.params?.nonce]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- Envoi d'une question ---
  const submit = useCallback(
    async (rawText, { addUser = true } = {}) => {
      const question = rawText.trim();
      if (question.length < 2 || sending) return;

      if (addUser) {
        setMessages((prev) => [...prev, { id: `local-u-${Date.now()}`, sender: 'USER', content: question }]);
      }
      setInput('');
      setSending(true);
      try {
        const data = await chatApi.ask({
          question,
          conversation_id: conversationId ?? undefined,
          quartier: filters.quartier ?? undefined,
          category: filters.category ?? undefined,
        });
        setConversationId(data.conversation_id);
        setMessages((prev) => [
          ...prev,
          { id: `local-b-${Date.now()}`, sender: 'BOT', content: data.answer, sources: data.sources },
        ]);
      } catch (e) {
        setMessages((prev) => [
          ...prev,
          {
            id: `local-e-${Date.now()}`,
            sender: 'BOT',
            error: true,
            content: getErrorMessage(e, "Le guide n'a pas pu répondre."),
            retryText: question,
          },
        ]);
      } finally {
        setSending(false);
      }
    },
    [conversationId, filters, sending]
  );

  const handleRetry = (message) => {
    setMessages((prev) => prev.filter((m) => m.id !== message.id));
    submit(message.retryText, { addUser: false });
  };

  const toggleFilter = (key, value) =>
    setFilters((prev) => ({ ...prev, [key]: prev[key] === value ? null : value }));

  const suggestions = SUGGESTIONS[user?.preferred_language] ?? SUGGESTIONS.fr;
  const canSend = !sending && input.trim().length >= 2;

  const welcome = (
    <View style={styles.welcome}>
      <Text style={styles.welcomeEmoji}>🕌</Text>
      <Text style={styles.welcomeTitle}>Marhba{user ? `, ${user.username}` : ''} !</Text>
      <Text style={styles.welcomeText}>
        Posez-moi vos questions sur Fès : monuments, artisanat, gastronomie, conseils pratiques.
        Je réponds uniquement à partir de ma base de fiches.
      </Text>
      {suggestions.map((s) => (
        <Pressable key={s} onPress={() => submit(s)} style={styles.suggestion}>
          <Text style={styles.suggestionText}>{s}</Text>
        </Pressable>
      ))}
    </View>
  );

  return (
    <KeyboardAvoidingView style={styles.flex} behavior="padding" keyboardVerticalOffset={headerHeight}>
      {/* --- Filtres rapides --- */}
      <View style={styles.filterWrap}>
        <View style={styles.filterHeader}>
          <Pressable onPress={() => setShowFilters((v) => !v)} style={styles.filterToggle} hitSlop={6}>
            <Ionicons name="options-outline" size={18} color={colors.primary} />
            <Text style={styles.filterToggleText}>
              Filtres{activeFilters ? ` (${activeFilters})` : ''}
            </Text>
            <Ionicons name={showFilters ? 'chevron-up' : 'chevron-down'} size={16} color={colors.primary} />
          </Pressable>
          {activeFilters > 0 ? (
            <Pressable onPress={() => setFilters({ quartier: null, category: null })} hitSlop={8}>
              <Text style={styles.clearText}>Effacer</Text>
            </Pressable>
          ) : null}
        </View>

        {showFilters ? (
          <View>
            <Text style={styles.filterLabel}>Catégorie</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled">
              {CATEGORIES.map((c) => (
                <Chip
                  key={c.key}
                  label={c.label}
                  emoji={c.emoji}
                  selected={filters.category === c.key}
                  onPress={() => toggleFilter('category', c.key)}
                />
              ))}
            </ScrollView>
            {quartiers.length > 0 ? (
              <>
                <Text style={styles.filterLabel}>Quartier</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled">
                  {quartiers.map((q) => (
                    <Chip
                      key={q}
                      label={q}
                      selected={filters.quartier === q}
                      onPress={() => toggleFilter('quartier', q)}
                    />
                  ))}
                </ScrollView>
              </>
            ) : null}
          </View>
        ) : null}
      </View>

      {/* --- Messages --- */}
      {loadingHistory ? (
        <CenterLoader />
      ) : (
        <FlatList
          ref={listRef}
          data={messages}
          keyExtractor={(m) => m.id}
          renderItem={({ item }) => (
            <MessageBubble
              message={item}
              speaking={speakingId === item.id}
              onSpeak={() => handleSpeak(item)}
              onSourcePress={(s) => navigation.navigate('PlaceDetail', { placeId: s.place_id })}
              onRetry={() => handleRetry(item)}
            />
          )}
          contentContainerStyle={styles.listContent}
          ListEmptyComponent={welcome}
          ListFooterComponent={
            sending ? (
              <View style={styles.typing}>
                <ActivityIndicator size="small" color={colors.primary} />
                <Text style={styles.typingText}>Le guide consulte ses fiches…</Text>
              </View>
            ) : null
          }
          onContentSizeChange={() => {
            if (messages.length > 0) listRef.current?.scrollToEnd({ animated: true });
          }}
          keyboardShouldPersistTaps="handled"
        />
      )}

      {/* --- Zone de saisie --- */}
      <View style={styles.inputBar}>
        <TextInput
          style={styles.input}
          value={input}
          onChangeText={setInput}
          placeholder="Posez votre question sur Fès…"
          placeholderTextColor={colors.textMuted}
          multiline
          maxLength={1000}
        />
        <Pressable
          onPress={() => submit(input)}
          disabled={!canSend}
          style={[styles.sendBtn, !canSend && { opacity: 0.4 }]}
          accessibilityLabel="Envoyer"
        >
          <Ionicons name="send" size={20} color="#fff" />
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.bg },
  filterWrap: {
    backgroundColor: colors.card,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  filterHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  filterToggle: { flexDirection: 'row', alignItems: 'center' },
  filterToggleText: { color: colors.primary, fontWeight: '600', marginHorizontal: 6 },
  clearText: { color: colors.danger, fontWeight: '600', fontSize: 13 },
  filterLabel: { fontSize: 11, fontWeight: '700', color: colors.textMuted, textTransform: 'uppercase', marginTop: spacing.sm, marginBottom: 6 },
  listContent: { padding: spacing.md, flexGrow: 1 },
  welcome: { flex: 1, justifyContent: 'center', paddingVertical: spacing.xl },
  welcomeEmoji: { fontSize: 44, textAlign: 'center' },
  welcomeTitle: { fontSize: 22, fontWeight: '800', color: colors.primary, textAlign: 'center', marginTop: spacing.sm },
  welcomeText: { color: colors.textMuted, textAlign: 'center', marginVertical: spacing.md, lineHeight: 20 },
  suggestion: {
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: spacing.md,
    marginTop: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  suggestionText: { color: colors.primary, fontWeight: '500' },
  typing: { flexDirection: 'row', alignItems: 'center', paddingVertical: spacing.sm },
  typingText: { color: colors.textMuted, marginLeft: spacing.sm, fontStyle: 'italic' },
  inputBar: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    padding: spacing.sm,
    backgroundColor: colors.card,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  input: {
    flex: 1,
    maxHeight: 120,
    minHeight: 44,
    backgroundColor: colors.bg,
    borderRadius: radius.lg,
    paddingHorizontal: 14,
    paddingTop: 11,
    paddingBottom: 11,
    fontSize: 15,
    color: colors.text,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: spacing.sm,
    ...shadow,
  },
});
