import { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { Screen } from "@/components/screen";
import { Palette } from "@/theme/palette";

export default function ChatScreen() {
  const [draft, setDraft] = useState("");

  return (
    <Screen>
      <View style={styles.heading}>
        <Text style={styles.eyebrow}>RAG WORKSPACE</Text>
        <Text style={styles.title}>Ask your knowledge base</Text>
        <Text style={styles.subtitle}>
          Search across your team's approved documents and get answers with citations.
        </Text>
      </View>

      <View style={styles.notice}>
        <Text style={styles.noticeTitle}>Backend connection pending</Text>
        <Text style={styles.noticeText}>
          The query API contract is documented, but native OAuth and the mobile SSE transport
          still need an approved integration contract. This screen is a UI foundation only.
        </Text>
      </View>

      <View style={styles.composer}>
        <TextInput
          accessibilityLabel="Your question"
          editable={false}
          multiline
          placeholder="Ask a question about your documents…"
          placeholderTextColor={Palette.muted}
          style={styles.input}
          value={draft}
          onChangeText={setDraft}
        />
        <Pressable accessibilityRole="button" disabled style={styles.sendButton}>
          <Text style={styles.sendText}>Send</Text>
        </Pressable>
      </View>
      <Text style={styles.caption}>Chat is not connected yet. No request is sent.</Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  heading: { gap: 8, paddingTop: 12 },
  eyebrow: { color: Palette.accent, fontSize: 11, fontWeight: "800", letterSpacing: 1.4 },
  title: { color: Palette.text, fontSize: 28, fontWeight: "800", letterSpacing: -0.7 },
  subtitle: { color: Palette.muted, fontSize: 15, lineHeight: 22 },
  notice: { backgroundColor: Palette.accentSoft, borderRadius: 16, padding: 16, gap: 6 },
  noticeTitle: { color: Palette.text, fontSize: 15, fontWeight: "700" },
  noticeText: { color: Palette.muted, fontSize: 13, lineHeight: 19 },
  composer: { backgroundColor: Palette.surface, borderColor: Palette.border, borderWidth: 1, borderRadius: 18, padding: 12, gap: 10 },
  input: { minHeight: 84, color: Palette.text, fontSize: 15, textAlignVertical: "top" },
  sendButton: { alignSelf: "flex-end", backgroundColor: Palette.accent, borderRadius: 12, paddingHorizontal: 18, paddingVertical: 10, opacity: 0.45 },
  sendText: { color: "#FFFFFF", fontWeight: "700" },
  caption: { color: Palette.muted, fontSize: 12 },
});
