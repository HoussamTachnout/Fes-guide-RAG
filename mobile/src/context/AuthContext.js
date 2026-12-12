//Stocke l'état de connexion de l'utilisateur (et son token) pour que tous les écrans y aient accès.

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';

import { TOKEN_KEY, USER_KEY, authApi, setUnauthorizedHandler } from '../config/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [initializing, setInitializing] = useState(true);

  const persistSession = useCallback(async (session) => {
    await AsyncStorage.multiSet([
      [TOKEN_KEY, session.access_token],
      [USER_KEY, JSON.stringify(session.user)],
    ]);
    setToken(session.access_token);
    setUser(session.user);
  }, []);

  const logout = useCallback(async () => {
    await AsyncStorage.multiRemove([TOKEN_KEY, USER_KEY]);
    setToken(null);
    setUser(null);
  }, []);

  // Token expiré/refusé par le serveur -> retour à l'écran de connexion
  useEffect(() => {
    setUnauthorizedHandler(() => {
      logout();
    });
    return () => setUnauthorizedHandler(null);
  }, [logout]);

  // Restauration de la session au démarrage
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [[, storedToken], [, storedUser]] = await AsyncStorage.multiGet([TOKEN_KEY, USER_KEY]);
        if (storedToken && storedUser) {
          const parsedUser = JSON.parse(storedUser);
          if (!cancelled) {
            setToken(storedToken);
            setUser(parsedUser);
          }
          try {
            const fresh = await authApi.me();
            if (!cancelled) {
              setUser(fresh);
              AsyncStorage.setItem(USER_KEY, JSON.stringify(fresh));
            }
          } catch {
            // 401 : géré par l'intercepteur ; hors-ligne : on conserve la session locale
          }
        }
      } catch {
        // stockage illisible : on repart d'une session vide
      } finally {
        if (!cancelled) setInitializing(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(
    async (username, password) => {
      const session = await authApi.login({ username: username.trim(), password });
      await persistSession(session);
    },
    [persistSession]
  );

  const register = useCallback(
    async ({ username, email, password, preferred_language }) => {
      const session = await authApi.register({
        username: username.trim(),
        email: email.trim(),
        password,
        preferred_language,
      });
      await persistSession(session);
    },
    [persistSession]
  );

  const value = useMemo(
    () => ({ user, token, initializing, login, register, logout }),
    [user, token, initializing, login, register, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth doit être utilisé dans un AuthProvider');
  return ctx;
}
