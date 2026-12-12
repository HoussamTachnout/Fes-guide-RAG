//Centralise les appels HTTP (fetch) vers FastAPI et ajoute automatiquement le token JWT dans chaque requête.

import axios from 'axios';
import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';

export const TOKEN_KEY = 'fesguide.token';
export const USER_KEY = 'fesguide.user';

const API_PORT = 8000;
// Si la détection automatique échoue, mettez ici l'IP locale de votre PC, ex. 'http://192.168.1.10:8000'
const MANUAL_API_URL = '';

function resolveBaseUrl() {
  if (process.env.EXPO_PUBLIC_API_URL) return process.env.EXPO_PUBLIC_API_URL;
  if (MANUAL_API_URL) return MANUAL_API_URL;
  // En dev, Metro tourne sur le PC : "192.168.1.20:8081" -> on réutilise cette IP pour le backend
  const hostUri = Constants.expoConfig?.hostUri;
  const host = hostUri ? hostUri.split(':')[0] : null;
  if (host && /^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return `http://${host}:${API_PORT}`;
  return `http://localhost:${API_PORT}`;
}

export const API_BASE_URL = resolveBaseUrl();

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000, // la génération Gemini peut prendre quelques secondes
  headers: { 'Content-Type': 'application/json' },
});

// --- Intercepteur de requête : injecte le JWT stocké ---
client.interceptors.request.use(async (config) => {
  const token = await AsyncStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// --- Intercepteur de réponse : session expirée -> déconnexion ---
let unauthorizedHandler = null;
export const setUnauthorizedHandler = (fn) => {
  unauthorizedHandler = fn;
};

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url || '';
    const hadToken = !!error.config?.headers?.Authorization;
    const isAuthCall = url.includes('/api/auth/login') || url.includes('/api/auth/register');
    if (error.response?.status === 401 && hadToken && !isAuthCall && unauthorizedHandler) {
      unauthorizedHandler();
    }
    return Promise.reject(error);
  }
);

export function getErrorMessage(error, fallback = 'Une erreur est survenue.') {
  if (error?.response) {
    const detail = error.response.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail.length) return detail.map((d) => d.msg).join('\n');
    return `${fallback} (code ${error.response.status})`;
  }
  if (error?.code === 'ECONNABORTED') return 'Le serveur met trop de temps à répondre. Réessayez.';
  if (error?.request) {
    return `Impossible de joindre le serveur (${API_BASE_URL}). Vérifiez le Wi-Fi et que le backend est lancé.`;
  }
  return fallback;
}

const data = (response) => response.data;

export const authApi = {
  register: (payload) => client.post('/api/auth/register', payload).then(data),
  login: (payload) => client.post('/api/auth/login', payload).then(data),
  me: () => client.get('/api/auth/me').then(data),
};

export const placesApi = {
  list: (params) => client.get('/api/places', { params }).then(data),
  get: (id) => client.get(`/api/places/${id}`).then(data),
};

export const chatApi = {
  ask: (payload) => client.post('/api/chat/ask', payload).then(data),
  conversations: () => client.get('/api/chat/conversations').then(data),
  history: (id) => client.get(`/api/chat/history/${id}`).then(data),
};

export const favoritesApi = {
  list: () => client.get('/api/favorites').then(data),
  toggle: (placeId) => client.post(`/api/favorites/${placeId}`).then(data),
};

export default client;
