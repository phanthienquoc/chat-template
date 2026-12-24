import { Tabs } from "expo-router";
import { Palette } from "@/theme/palette";

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        headerTitleStyle: { fontWeight: "700" },
        tabBarActiveTintColor: Palette.accent,
        tabBarInactiveTintColor: Palette.muted,
        tabBarStyle: { borderTopColor: Palette.border, backgroundColor: Palette.surface },
      }}
    >
      <Tabs.Screen name="chat" options={{ title: "Chat", tabBarLabel: "Chat" }} />
      <Tabs.Screen name="documents" options={{ title: "Documents", tabBarLabel: "Documents" }} />
      <Tabs.Screen name="settings" options={{ title: "Settings", tabBarLabel: "Settings" }} />
    </Tabs>
  );
}
