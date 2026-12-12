// Saves the server address and login token in the phone's secure storage (Keychain / Keystore).
// Falls back to memory where secure storage is not available (e.g. a browser preview).
import * as SecureStore from "expo-secure-store";

const memory = new Map<string, string>();

export async function getItem(key: string): Promise<string | null> {
  try { return await SecureStore.getItemAsync(key); } catch { return memory.get(key) ?? null; }
}

export async function setItem(key: string, value: string): Promise<void> {
  try { await SecureStore.setItemAsync(key, value); } catch { memory.set(key, value); }
}

export async function deleteItem(key: string): Promise<void> {
  try { await SecureStore.deleteItemAsync(key); } catch { memory.delete(key); }
}
