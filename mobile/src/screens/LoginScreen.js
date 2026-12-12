import React, { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { getErrorMessage } from '../config/api';
import { useAuth } from '../context/AuthContext';
import { Button, TextField } from '../components/ui';
import { colors, spacing } from '../theme';

export default function LoginScreen({ navigation }) {
  const { login } = useAuth();
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const canSubmit = identifier.trim().length >= 3 && password.length > 0;

  const onSubmit = async () => {
    if (!canSubmit || loading) return;
    setError(null);
    setLoading(true);
    try {
      await login(identifier, password);
      // La navigation bascule automatiquement vers l'app quand le token est enregistré
    } catch (e) {
      setError(getErrorMessage(e, 'Connexion impossible.'));
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior="padding">
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <View style={styles.hero}>
            <Text style={styles.logo}>🕌</Text>
            <Text style={styles.title}>FèsGuide AI</Text>
            <Text style={styles.subtitle}>Votre guide intelligent de la médina de Fès</Text>
          </View>

          <TextField
            label="Nom d'utilisateur ou e-mail"
            value={identifier}
            onChangeText={setIdentifier}
            placeholder="houssam"
            textContentType="username"
            autoComplete="username"
          />
          <TextField
            label="Mot de passe"
            value={password}
            onChangeText={setPassword}
            placeholder="••••••••"
            secureTextEntry
            textContentType="password"
            autoComplete="password"
            onSubmitEditing={onSubmit}
          />

          {error ? <Text style={styles.error}>{error}</Text> : null}

          <Button title="Se connecter" onPress={onSubmit} loading={loading} disabled={!canSubmit} />
          <Button
            title="Créer un compte"
            variant="outline"
            onPress={() => navigation.navigate('Register')}
            style={{ marginTop: spacing.md }}
          />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  container: { flexGrow: 1, justifyContent: 'center', padding: spacing.xl },
  hero: { alignItems: 'center', marginBottom: spacing.xl },
  logo: { fontSize: 56 },
  title: { fontSize: 28, fontWeight: '800', color: colors.primary, marginTop: spacing.sm },
  subtitle: { fontSize: 14, color: colors.textMuted, marginTop: 4, textAlign: 'center' },
  error: { color: colors.danger, marginBottom: spacing.md, textAlign: 'center' },
});
