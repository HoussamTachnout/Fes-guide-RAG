import React, { useState } from 'react';
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { getErrorMessage } from '../config/api';
import { useAuth } from '../context/AuthContext';
import { Button, Chip, TextField } from '../components/ui';
import { LANGUAGES, colors, spacing } from '../theme';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function RegisterScreen({ navigation }) {
  const { register } = useAuth();
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [language, setLanguage] = useState('fr');
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState(null);
  const [loading, setLoading] = useState(false);

  const validate = () => {
    const next = {};
    if (username.trim().length < 3) next.username = 'Au moins 3 caractères.';
    if (username.trim().length > 50) next.username = '50 caractères maximum.';
    if (!EMAIL_RE.test(email.trim())) next.email = 'Adresse e-mail invalide.';
    if (password.length < 6) next.password = 'Au moins 6 caractères.';
    if (password.length > 72) next.password = '72 caractères maximum.';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const onSubmit = async () => {
    if (loading || !validate()) return;
    setServerError(null);
    setLoading(true);
    try {
      await register({ username, email, password, preferred_language: language });
    } catch (e) {
      setServerError(getErrorMessage(e, "Inscription impossible."));
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior="padding">
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <Text style={styles.title}>Créer un compte</Text>
          <Text style={styles.subtitle}>Rejoignez FèsGuide AI pour explorer Fès avec votre guide intelligent.</Text>

          <TextField label="Nom d'utilisateur" value={username} onChangeText={setUsername} error={errors.username} />
          <TextField
            label="E-mail"
            value={email}
            onChangeText={setEmail}
            keyboardType="email-address"
            textContentType="emailAddress"
            error={errors.email}
          />
          <TextField
            label="Mot de passe"
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            textContentType="newPassword"
            error={errors.password}
          />

          <Text style={styles.label}>Langue préférée du guide</Text>
          <View style={styles.langRow}>
            {LANGUAGES.map((l) => (
              <Chip key={l.key} label={l.label} selected={language === l.key} onPress={() => setLanguage(l.key)} />
            ))}
          </View>

          {serverError ? <Text style={styles.error}>{serverError}</Text> : null}

          <Button title="S'inscrire" onPress={onSubmit} loading={loading} />
          <Button
            title="J'ai déjà un compte"
            variant="outline"
            onPress={() => navigation.goBack()}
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
  title: { fontSize: 26, fontWeight: '800', color: colors.primary },
  subtitle: { fontSize: 14, color: colors.textMuted, marginTop: 4, marginBottom: spacing.xl },
  label: { fontSize: 13, fontWeight: '600', color: colors.textMuted, marginBottom: 6 },
  langRow: { flexDirection: 'row', marginBottom: spacing.xl },
  error: { color: colors.danger, marginBottom: spacing.md, textAlign: 'center' },
});
