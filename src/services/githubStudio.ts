import nacl from 'tweetnacl';
// @ts-ignore
import { seal } from 'tweetnacl-sealedbox-js';
import { StudioOutput, StudioVault, ViralMeta } from '../types/studio';

function b64ToUint8(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function uint8ToB64(arr: Uint8Array): string {
  let s = '';
  for (let i = 0; i < arr.length; i++) s += String.fromCharCode(arr[i]);
  return btoa(s);
}

async function putSecret(repo: string, pat: string, pubKeyId: string, pubKeyB64: string, name: string, value: string) {
  if (!value.trim()) return;
  const msgBytes = new TextEncoder().encode(value.trim());
  const sealed = seal(msgBytes, b64ToUint8(pubKeyB64));
  const res = await fetch(`https://api.github.com/repos/${repo}/actions/secrets/${name}`, {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${pat}`,
      Accept: 'application/vnd.github+json',
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ encrypted_value: uint8ToB64(sealed), key_id: pubKeyId })
  });
  if (!res.ok) throw new Error(`Secret ${name} sync failed (${res.status})`);
}

export async function syncVaultToGitHub(v: StudioVault): Promise<string> {
  if (!v.githubPat.trim() || !v.githubRepo.includes('/')) {
    throw new Error('GitHub PAT aur Repo (owner/repo) zaroori hai.');
  }
  const keyRes = await fetch(`https://api.github.com/repos/${v.githubRepo}/actions/secrets/public-key`, {
    headers: { Authorization: `Bearer ${v.githubPat}`, Accept: 'application/vnd.github+json' }
  });
  if (!keyRes.ok) throw new Error(`GitHub Public Key error (${keyRes.status})`);
  const { key_id, key } = await keyRes.json();

  const pairs: [string, string][] = [
    ['GH_AUTO_PAT', v.githubPat],
    ['GEMINI_API_KEY', v.geminiKey],
    ['NVIDIA_API_KEY', v.nvidiaKey],
    ['GROQ_API_KEY', v.groqKey],
    ['CLOUDFLARE_ACCOUNT_ID', v.cloudflareAccountId],
    ['CLOUDFLARE_API_TOKEN', v.cloudflareApiToken]
  ];
  let count = 0;
  for (const [k, val] of pairs) {
    if (val.trim()) {
      await putSecret(v.githubRepo, v.githubPat, key_id, key, k, val);
      count++;
    }
  }
  return `${count} चाबियाँ GitHub Secrets में सेव हो गईं!`;
}

function arrayBufferToBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let binary = '';
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

async function putRepoFile(repo: string, pat: string, path: string, contentB64: string, message: string) {
  let sha: string | undefined;
  const check = await fetch(`https://api.github.com/repos/${repo}/contents/${path}`, {
    headers: { Authorization: `Bearer ${pat}`, Accept: 'application/vnd.github+json' }
  });
  if (check.ok) {
    const j = await check.json();
    sha = j.sha;
  }
  const res = await fetch(`https://api.github.com/repos/${repo}/contents/${path}`, {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${pat}`,
      Accept: 'application/vnd.github+json',
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ message, content: contentB64, ...(sha ? { sha } : {}) })
  });
  if (!res.ok) throw new Error(`Upload ${path} failed (${res.status})`);
}

export async function uploadClipsAndStartEdit(
  v: StudioVault,
  files: File[],
  editPrompt: string,
  onProgress: (msg: string) => void
): Promise<void> {
  if (!v.githubPat.trim() || !v.githubRepo.includes('/')) {
    throw new Error('पहले Vault टैब में GitHub PAT और Repo सेव करें।');
  }
  if (files.length === 0) {
    throw new Error('कम से कम 1 वीडियो क्लिप चुनें।');
  }

  for (let i = 0; i < files.length; i++) {
    onProgress(`वीडियो पार्ट ${i + 1}/${files.length} अपलोड हो रहा है...`);
    const buf = await files[i].arrayBuffer();
    const b64 = arrayBufferToBase64(buf);
    await putRepoFile(v.githubRepo, v.githubPat, `input_clips/clip_${i + 1}.mp4`, b64, `upload clip ${i + 1}`);
  }

  onProgress('Edit Prompt भेजा जा रहा है...');
  const promptBytes = new TextEncoder().encode(editPrompt.trim() || 'Make it engaging with sound effects and background music.');
  const promptB64 = uint8ToB64(promptBytes);
  await putRepoFile(v.githubRepo, v.githubPat, 'input_clips/edit_prompt.txt', promptB64, 'upload edit prompt');

  onProgress('AI प्रो एडिटर चालू किया जा रहा है...');
  const res = await fetch(
    `https://api.github.com/repos/${v.githubRepo}/actions/workflows/edit_video.yml/dispatches`,
    {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${v.githubPat}`,
        Accept: 'application/vnd.github+json',
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({ ref: 'main' })
    }
  );
  if (!res.ok) throw new Error(`Workflow dispatch failed (${res.status})`);
}

export async function pullStudioOutput(v: StudioVault): Promise<StudioOutput> {
  if (!v.githubRepo.includes('/')) {
    throw new Error('पहले Vault में GitHub Repo डालें।');
  }
  const ts = Date.now();
  let meta: ViralMeta | null = null;
  try {
    const res = await fetch(`https://api.github.com/repos/${v.githubRepo}/contents/output/viral_meta.json?t=${ts}`, {
      headers: v.githubPat ? { Authorization: `Bearer ${v.githubPat}`, Accept: 'application/vnd.github.raw' } : { Accept: 'application/vnd.github.raw' }
    });
    if (res.ok) {
      meta = (await res.json()) as ViralMeta;
    }
  } catch {
    meta = null;
  }

  return {
    videoUrl: `https://raw.githubusercontent.com/${v.githubRepo}/main/output/final_reel.mp4?t=${ts}`,
    thumbnailUrl: `https://raw.githubusercontent.com/${v.githubRepo}/main/output/thumbnail.png?t=${ts}`,
    viralMeta: meta,
    syncedAt: new Date().toLocaleTimeString('hi-IN')
  };
}

void nacl;
