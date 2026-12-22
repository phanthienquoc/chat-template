import { StyleSheet, Text, View } from "react-native";
import { Screen } from "@/components/screen";
import { Palette } from "@/theme/palette";

export default function DocumentsScreen() {
  return (
    <Screen>
      <View style={styles.header}>
        <Text style={styles.title}>Documents</Text>
        <Text style={styles.subtitle}>Manage the files available to your workspace.</Text>
      </View>
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Document API integration is pending</Text>
        <Text style={styles.body}>
          The current contract supports creating a presigned upload URL and reading ingestion
          status. Listing documents and completing uploads are not yet specified, so upload
          controls remain disabled until the backend contract is finalized.
        </Text>
      </View>
      <View style={styles.empty}>
        <Text style={styles.emptyTitle}>No documents loaded</Text>
        <Text style={styles.body}>Connect the approved document-list contract to show files here.</Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: 6, paddingTop: 12 },
  title: { color: Palette.text, fontSize: 28, fontWeight: "800" },
  subtitle: { color: Palette.muted, fontSize: 14, lineHeight: 21 },
  card: { backgroundColor: Palette.accentSoft, borderRadius: 16, padding: 16, gap: 8 },
  cardTitle: { color: Palette.text, fontWeight: "700", fontSize: 15 },
  body: { color: Palette.muted, fontSize: 13, lineHeight: 20 },
  empty: { alignItems: "center", backgroundColor: Palette.surface, borderColor: Palette.border, borderWidth: 1, borderRadius: 18, padding: 28, gap: 8 },
  emptyTitle: { color: Palette.text, fontSize: 16, fontWeight: "700" },
});
