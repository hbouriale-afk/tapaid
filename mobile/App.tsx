import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator, Alert, KeyboardAvoidingView, Linking, Platform, Pressable, RefreshControl,
  ScrollView, StyleSheet, Text, TextInput, Vibration, View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Api } from "./src/api";
import { deleteItem, getItem, setItem } from "./src/storage";
import {
  ESCALATIONS, Incident, LABEL_COLORS, LABELS, Label, SCENARIOS, newUrgentIds, normalizeServerUrl,
  otherLabels, shownLabel, timeAgo, verdictText,
} from "./src/logic";

const NAVY = "#1F3F73";
const DEFAULT_SERVER = process.env.EXPO_PUBLIC_API_URL ?? "";

export default function App() {
  const [api, setApi] = useState<Api | null>(null);
  const [booting, setBooting] = useState(true);

  useEffect(() => {
    (async () => {
      const server = await getItem("server");
      const token = await getItem("token");
      if (server && token) setApi(new Api(server, token));
      setBooting(false);
    })();
  }, []);

  const logout = async () => {
    await deleteItem("token");
    setApi(null);
  };

  if (booting) return <View style={styles.center}><ActivityIndicator color={NAVY} /></View>;
  return (
    <SafeAreaProvider>
    <SafeAreaView style={{ flex: 1, backgroundColor: NAVY }} edges={["top", "left", "right"]}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <Text style={styles.headerTitle}>TapAid · Caregiver</Text>
        {api && <Pressable onPress={logout}><Text style={styles.headerLink}>Log out</Text></Pressable>}
      </View>
      <View style={styles.page}>
        {api ? <Queue api={api} onLoggedOut={logout} /> : <SignIn onSignedIn={setApi} />}
      </View>
    </SafeAreaView>
    </SafeAreaProvider>
  );
}

function SignIn({ onSignedIn }: { onSignedIn: (api: Api) => void }) {
  const [server, setServer] = useState(DEFAULT_SERVER);
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const url = normalizeServerUrl(server);
    if (!url) return setError("Enter the server address, e.g. tapaid.onrender.com");
    setBusy(true); setError("");
    try {
      const api = new Api(url);
      const token = await api.login(user.trim(), password);
      await setItem("server", url);
      await setItem("token", token);
      onSignedIn(api);
    } catch (e) {
      setError((e as Error).message === "unauthorized" ? "Wrong username or password." :
        "Can't reach the server. It may be waking up: wait 30 s and try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.signIn}>
      <Text style={styles.h1}>Sign in</Text>
      <Text style={styles.muted}>Caregivers see the bracelet alerts and decide what happens next.</Text>
      <Text style={styles.label}>Server</Text>
      <TextInput style={styles.input} value={server} onChangeText={setServer} autoCapitalize="none"
        autoCorrect={false} keyboardType="url" placeholder="tapaid.onrender.com" />
      <Text style={styles.label}>Username</Text>
      <TextInput style={styles.input} value={user} onChangeText={setUser} autoCapitalize="none" autoCorrect={false} />
      <Text style={styles.label}>Password</Text>
      <TextInput style={styles.input} value={password} onChangeText={setPassword} secureTextEntry onSubmitEditing={submit} />
      {!!error && <Text style={styles.error}>{error}</Text>}
      <Pressable style={[styles.primary, busy && { opacity: 0.6 }]} onPress={submit} disabled={busy}>
        <Text style={styles.primaryText}>{busy ? "Signing in…" : "Sign in"}</Text>
      </Pressable>
    </KeyboardAvoidingView>
  );
}

function Queue({ api, onLoggedOut }: { api: Api; onLoggedOut: () => void }) {
  const [tab, setTab] = useState<"pending" | "done">("pending");
  const [data, setData] = useState<{ pending: Incident[]; done: Incident[] } | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const previous = useRef<Incident[] | null>(null);

  const load = useCallback(async () => {
    try {
      const d = await api.incidents();
      if (previous.current && newUrgentIds(previous.current, d.pending).length) Vibration.vibrate([0, 400, 200, 400]);
      previous.current = d.pending;
      setData(d);
    } catch (e) {
      if ((e as Error).message === "unauthorized") onLoggedOut();
    }
  }, [api, onLoggedOut]);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    try { await fn(); } catch (e) { Alert.alert("Not saved", (e as Error).message); }
    load();
  };
  const simulate = async (s: string) => {
    await act(() => api.simulate(s));
    setTab("pending");
    setTimeout(load, 3000); setTimeout(load, 10000);
  };

  const list = data ? data[tab] : [];
  return (
    <ScrollView contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} />}>
      <View style={styles.box}>
        <Text style={styles.boxTitle}>Try it without a bracelet</Text>
        <View style={styles.wrap}>
          {Object.entries(SCENARIOS).map(([k, v]) => (
            <Pressable key={k} style={styles.ghost} onPress={() => simulate(k)}><Text style={styles.ghostText}>{v}</Text></Pressable>
          ))}
        </View>
      </View>

      <View style={styles.tabs}>
        {(["pending", "done"] as const).map((t) => (
          <Pressable key={t} style={[styles.tab, tab === t && styles.tabOn]} onPress={() => setTab(t)}>
            <Text style={[styles.tabText, tab === t && styles.tabTextOn]}>
              {t === "pending" ? `Needs decision${data ? ` (${data.pending.length})` : ""}` : "Decided"}
            </Text>
          </Pressable>
        ))}
      </View>

      {!data && <ActivityIndicator color={NAVY} style={{ marginTop: 30 }} />}
      {data && list.length === 0 && (
        <Text style={[styles.muted, { textAlign: "center", marginTop: 24 }]}>
          {tab === "pending" ? "Nothing waiting. Send a sample alert above." : "No decisions yet."}
        </Text>
      )}
      {list.map((i) => <Card key={i.id} i={i} onApprove={() => act(() => api.approve(i.id))}
        onChange={(l) => act(() => api.changeLabel(i.id, l))} />)}

      <Pressable onPress={() => Linking.openURL(api.server + "/monitor")}>
        <Text style={[styles.link, { textAlign: "center", marginVertical: 18 }]}>Open the monitoring board</Text>
      </Pressable>
    </ScrollView>
  );
}

function Card({ i, onApprove, onChange }: { i: Incident; onApprove: () => void; onChange: (l: Label) => void }) {
  const [changing, setChanging] = useState(false);
  const label = shownLabel(i);
  const pending = i.verdict === "pending";
  return (
    <View style={[styles.card, { borderLeftColor: LABEL_COLORS[label] }]}>
      <View style={styles.row}>
        <Text style={styles.title}>{i.title}</Text>
        <View style={[styles.chip, { backgroundColor: LABEL_COLORS[label] }]}><Text style={styles.chipText}>{LABELS[label]}</Text></View>
      </View>
      <Text style={styles.muted}>{i.device_id} · {timeAgo(i.received_at)}{i.activity ? ` · ${i.activity}` : ""}</Text>
      <Text style={styles.muted}>{i.line}</Text>
      {!!i.map && <Pressable onPress={() => Linking.openURL(i.map)}><Text style={styles.link}>Open location in Maps</Text></Pressable>}
      <Text style={styles.reason}><Text style={{ fontWeight: "700" }}>{i.source === "agent" ? "Agent" : "Rules (agent unavailable)"}: </Text>{i.reason}</Text>
      <Text style={styles.muted}><Text style={{ fontWeight: "700" }}>Next step: </Text>{ESCALATIONS[i.escalation] ?? i.escalation}</Text>
      {pending && i.escalation === "emergency_handoff" && (
        <Pressable style={styles.handoff} onPress={() => Linking.openURL("tel:15")}>
          <Text style={styles.handoffText}>Call emergency services (15) · the agent cannot call them</Text>
        </Pressable>
      )}
      <View style={styles.sms}>
        <Text style={[styles.muted, { fontSize: 12 }]}>Draft follow-up SMS for the family (needs your approval)</Text>
        <Text>{i.summary_sms}</Text>
      </View>
      {pending ? (
        changing ? (
          <View style={styles.wrap}>
            {otherLabels(i.label).map((l) => (
              <Pressable key={l} style={[styles.ghost, { borderColor: LABEL_COLORS[l] }]} onPress={() => { setChanging(false); onChange(l); }}>
                <Text style={[styles.ghostText, { color: LABEL_COLORS[l] }]}>{LABELS[l]}</Text>
              </Pressable>
            ))}
            <Pressable style={styles.ghost} onPress={() => setChanging(false)}><Text style={styles.ghostText}>Cancel</Text></Pressable>
          </View>
        ) : (
          <View style={styles.wrap}>
            <Pressable style={styles.primarySmall} onPress={onApprove}><Text style={styles.primaryText}>Approve</Text></Pressable>
            <Pressable style={styles.ghost} onPress={() => setChanging(true)}><Text style={styles.ghostText}>Change label</Text></Pressable>
          </View>
        )
      ) : (
        <Text style={[styles.muted, { marginTop: 8, fontSize: 12 }]}>{verdictText(i)}</Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: "#F4F6FA" },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  header: { backgroundColor: NAVY, paddingHorizontal: 18, paddingTop: 12, paddingBottom: 14,
    flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  headerTitle: { color: "#fff", fontSize: 19, fontWeight: "700" },
  headerLink: { color: "#fff", fontSize: 15 },
  signIn: { padding: 24, gap: 6 },
  h1: { fontSize: 24, fontWeight: "700", marginBottom: 4 },
  label: { marginTop: 10, fontWeight: "600" },
  input: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#C9CFD8", borderRadius: 10, padding: 12, fontSize: 16 },
  error: { color: "#C62828", marginTop: 8 },
  primary: { backgroundColor: NAVY, borderRadius: 10, padding: 14, alignItems: "center", marginTop: 18 },
  primarySmall: { backgroundColor: NAVY, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 16 },
  primaryText: { color: "#fff", fontWeight: "700", fontSize: 16 },
  content: { padding: 14, paddingBottom: 40 },
  box: { backgroundColor: "#fff", borderRadius: 12, padding: 14 },
  boxTitle: { fontWeight: "700", marginBottom: 6 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 8 },
  ghost: { borderWidth: 1, borderColor: NAVY, borderRadius: 10, paddingVertical: 9, paddingHorizontal: 12, backgroundColor: "#fff" },
  ghostText: { color: NAVY, fontWeight: "600" },
  tabs: { flexDirection: "row", marginTop: 16, marginBottom: 6, backgroundColor: "#E3E8F0", borderRadius: 10, padding: 3 },
  tab: { flex: 1, padding: 9, borderRadius: 8, alignItems: "center" },
  tabOn: { backgroundColor: "#fff" },
  tabText: { color: "#5B6472", fontWeight: "600" },
  tabTextOn: { color: NAVY },
  card: { backgroundColor: "#fff", borderRadius: 12, padding: 14, marginTop: 10, borderLeftWidth: 6, gap: 3 },
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  title: { fontSize: 18, fontWeight: "700", flexShrink: 1 },
  chip: { borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  chipText: { color: "#fff", fontWeight: "700", fontSize: 12 },
  muted: { color: "#5B6472", fontSize: 14 },
  link: { color: NAVY, textDecorationLine: "underline", fontSize: 14 },
  reason: { marginTop: 6, fontSize: 15 },
  handoff: { backgroundColor: "#FDECEC", borderColor: "#C62828", borderWidth: 1, borderRadius: 10, padding: 10, marginTop: 8 },
  handoffText: { color: "#C62828", fontWeight: "700" },
  sms: { backgroundColor: "#F0F3F8", borderRadius: 8, padding: 10, marginTop: 8, gap: 2 },
});
