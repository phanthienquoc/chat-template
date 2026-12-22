import { StyleSheet, Text, View } from "react-native";
import { Screen } from "@/components/screen";
import { Palette } from "@/theme/palette";

export default function SettingsScreen() {
  return (
    <Screen>
      <View style={styles.header}>
        <Text style={styles.title}>Settings</Text>
        <Text style={styles.subtitle}>Application and connection status.</Text>
      </View>
      <View style={styles.card}>
        <Text style={styles.label}>Environment</Text>
        <Text style={styles.value}>Not configured</Text>
        <Text style={styles.help}>
          Set EXPO_PUBLIC_RAG_API_URL in your local environment. Do not put credentials or tokens
          in public Expo variables.
        </Text>
      </View>
      <View style={styles.card}>
        <Text style={styles.label}>Authentication</Text>
        <Text style={styles.value}>Waiting for native OAuth contract</Text>
        <Text style={styles.help}>
          Secure token storage and Authorization Code + PKCE will be added after the issuer,
          redirect URI and refresh-token behavior are approved.
        </Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: 6, paddingTop: 12 },
  title: { color: Palette.text, fontSize: 28, fontWeight: "800" },
  subtitle: { color: Palette.muted, fontSize: 14 },
  card: { backgroundColor: Palette.surface, borderColor: Palette.border, borderWidth: 1, borderRadius: 16, padding: 16, gap: 8 },
  label: { color: Palette.muted, fontSize: 12, fontWeight: "700", textTransform: "uppercase" },
  value: { color: Palette.text, fontSize: 15, fontWeight: "700" },
  help: { color: Palette.muted, fontSize: 13, lineHeight: 20 },
});
