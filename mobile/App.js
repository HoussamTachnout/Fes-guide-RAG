// Point d'entrée de l'app mobile (gère la navigation entre les écrans selon que l'utilisateur est connecté ou non).

import React from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { DefaultTheme, NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { Ionicons } from '@expo/vector-icons';

import { AuthProvider, useAuth } from './src/context/AuthContext';
import LoginScreen from './src/screens/LoginScreen';
import RegisterScreen from './src/screens/RegisterScreen';
import ChatScreen from './src/screens/ChatScreen';
import PlacesScreen from './src/screens/PlacesScreen';
import PlaceDetailScreen from './src/screens/PlaceDetailScreen';
import HistoryScreen from './src/screens/HistoryScreen';
import { colors } from './src/theme';

const AuthStack = createNativeStackNavigator();
const AppStack = createNativeStackNavigator();
const Tabs = createBottomTabNavigator();

const navTheme = {
  ...DefaultTheme,
  colors: { ...DefaultTheme.colors, primary: colors.primary, background: colors.bg, card: colors.primary, text: '#fff' },
};

const headerStyle = {
  headerStyle: { backgroundColor: colors.primary },
  headerTintColor: '#fff',
  headerTitleStyle: { fontWeight: '700' },
};

function UserMenu() {
  const { user, logout } = useAuth();
  const initial = (user?.username || '?').charAt(0).toUpperCase();

  const confirmLogout = () =>
    Alert.alert(user?.username ?? 'Compte', 'Voulez-vous vous déconnecter ?', [
      { text: 'Annuler', style: 'cancel' },
      { text: 'Se déconnecter', style: 'destructive', onPress: logout },
    ]);

  return (
    <Pressable onPress={confirmLogout} style={styles.avatar} hitSlop={8} accessibilityLabel="Compte">
      <Text style={styles.avatarText}>{initial}</Text>
    </Pressable>
  );
}

const TAB_ICONS = {
  Chat: ['chatbubbles-outline', 'chatbubbles'],
  Places: ['compass-outline', 'compass'],
  History: ['time-outline', 'time'],
};

function MainTabs() {
  return (
    <Tabs.Navigator
      screenOptions={({ route }) => ({
        ...headerStyle,
        headerRight: () => <UserMenu />,
        headerRightContainerStyle: { paddingRight: 12 },
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarHideOnKeyboard: true,
        tabBarIcon: ({ focused, color, size }) => (
          <Ionicons name={TAB_ICONS[route.name][focused ? 1 : 0]} size={size} color={color} />
        ),
      })}
    >
      <Tabs.Screen name="Chat" component={ChatScreen} options={{ title: 'Guide IA', tabBarLabel: 'Guide' }} />
      <Tabs.Screen name="Places" component={PlacesScreen} options={{ title: 'Explorer Fès', tabBarLabel: 'Explorer' }} />
      <Tabs.Screen name="History" component={HistoryScreen} options={{ title: 'Historique', tabBarLabel: 'Historique' }} />
    </Tabs.Navigator>
  );
}

function AuthNavigator() {
  return (
    <AuthStack.Navigator screenOptions={{ headerShown: false }}>
      <AuthStack.Screen name="Login" component={LoginScreen} />
      <AuthStack.Screen name="Register" component={RegisterScreen} />
    </AuthStack.Navigator>
  );
}

function AppNavigator() {
  return (
    <AppStack.Navigator screenOptions={headerStyle}>
      <AppStack.Screen name="Main" component={MainTabs} options={{ headerShown: false }} />
      <AppStack.Screen name="PlaceDetail" component={PlaceDetailScreen} options={{ title: 'Détails du lieu' }} />
    </AppStack.Navigator>
  );
}

function RootNavigator() {
  const { token, initializing } = useAuth();
  if (initializing) {
    return (
      <View style={styles.splash}>
        <Text style={styles.splashEmoji}>🕌</Text>
        <ActivityIndicator color="#fff" style={{ marginTop: 16 }} />
      </View>
    );
  }
  return token ? <AppNavigator /> : <AuthNavigator />;
}

export default function App() {
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <NavigationContainer theme={navTheme}>
          <StatusBar style="light" />
          <RootNavigator />
        </NavigationContainer>
      </AuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  splash: { flex: 1, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  splashEmoji: { fontSize: 64 },
  avatar: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.accent,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { color: '#fff', fontWeight: '800' },
});
