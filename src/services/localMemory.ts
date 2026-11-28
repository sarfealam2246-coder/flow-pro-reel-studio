import { StudioOutput, StudioVault } from '../types/studio';

const DB_NAME = 'flow_pro_reel_db';
const STORE = 'kv';

export const DEFAULT_VAULT: StudioVault = {
  githubPat: '',
  githubRepo: '',
  geminiKey: '',
  nvidiaKey: '',
  groqKey: '',
  cloudflareAccountId: '',
  cloudflareApiToken: ''
};

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE)) {
        req.result.createObjectStore(STORE);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function getItem<T>(key: string, fallback: T): Promise<T> {
  try {
    const db = await openDb();
    return await new Promise((resolve) => {
      const tx = db.transaction(STORE, 'readonly');
      const req = tx.objectStore(STORE).get(key);
      req.onsuccess = () => resolve(req.result !== undefined ? (req.result as T) : fallback);
      req.onerror = () => resolve(fallback);
    });
  } catch {
    return fallback;
  }
}

async function setItem<T>(key: string, val: T): Promise<void> {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, 'readwrite');
    tx.objectStore(STORE).put(val, key);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export const loadVault = () => getItem<StudioVault>('vault', DEFAULT_VAULT);
export const saveVault = (v: StudioVault) => setItem('vault', v);
export const loadOutput = () => getItem<StudioOutput | null>('output', null);
export const saveOutput = (o: StudioOutput) => setItem('output', o);
