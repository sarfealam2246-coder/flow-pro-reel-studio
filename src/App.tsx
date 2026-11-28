import React, { useEffect, useState } from 'react';
import {
  Copy,
  Download,
  Film,
  Hash,
  Image as ImageIcon,
  KeyRound,
  RefreshCw,
  Upload,
  Wand2
} from 'lucide-react';
import { DEFAULT_VAULT, loadOutput, loadVault, saveOutput, saveVault } from './services/localMemory';
import { pullStudioOutput, syncVaultToGitHub, uploadClipsAndStartEdit } from './services/githubStudio';
import { StudioOutput, StudioVault } from './types/studio';

type Tab = 'studio' | 'vault';

export default function App() {
  const [tab, setTab] = useState<Tab>('studio');
  const [vault, setVault] = useState<StudioVault>(DEFAULT_VAULT);
  const [files, setFiles] = useState<File[]>([]);
  const [editPrompt, setEditPrompt] = useState<string>('');
  const [output, setOutput] = useState<StudioOutput | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>('');
  const [busy, setBusy] = useState<boolean>(false);

  useEffect(() => {
    (async () => {
      const [v, o] = await Promise.all([loadVault(), loadOutput()]);
      setVault(v);
      setOutput(o);
    })();
  }, []);

  const handleFilePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(e.target.files || []).slice(0, 6);
    if (picked.length === 0) {
      setFiles([]);
      return;
    }
    setStatusMsg('वीडियो लोड हो रहे हैं...');
    try {
      const cached = await Promise.all(
        picked.map(async (f) => {
          const buf = await f.arrayBuffer();
          return new File([buf], f.name, { type: f.type || 'video/mp4' });
        })
      );
      setFiles(cached);
      setStatusMsg(`${cached.length} वीडियो तैयार हैं! अब हरा बटन दबाएँ।`);
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : 'फ़ाइल पढ़ने में दिक्कत आई — कृपया Download/Files से चुनें।');
    }
  };

  const handleSaveKey = async (field: keyof StudioVault, val: string, label: string) => {
    const next = { ...vault, [field]: val.trim() };
    setVault(next);
    await saveVault(next);
    setStatusMsg(`${label} सेव हो गया!`);
  };

  const handleSyncSecrets = async () => {
    setBusy(true);
    try {
      await saveVault(vault);
      const msg = await syncVaultToGitHub(vault);
      setStatusMsg(msg);
    } catch (e: unknown) {
      setStatusMsg(e instanceof Error ? e.message : 'Secrets sync error');
    } finally {
      setBusy(false);
    }
  };

  const handleStartEdit = async () => {
    setBusy(true);
    try {
      await uploadClipsAndStartEdit(vault, files, editPrompt, setStatusMsg);
      setStatusMsg('वीडियो व Prompt भेज दिए गए! 2–3 मिनट बाद ऊपर Sync दबाएँ।');
    } catch (e: unknown) {
      setStatusMsg(e instanceof Error ? e.message : 'Upload failed');
    } finally {
      setBusy(false);
    }
  };

  const handleSyncResult = async () => {
    setBusy(true);
    try {
      const res = await pullStudioOutput(vault);
      setOutput(res);
      await saveOutput(res);
      setStatusMsg('ताज़ा वीडियो, थंबनेल और हैशटैग सिंक हो गए!');
    } catch (e: unknown) {
      setStatusMsg(e instanceof Error ? e.message : 'Sync failed');
    } finally {
      setBusy(false);
    }
  };

  const handleCopyMeta = async () => {
    if (!output?.viralMeta?.copyAllText) return;
    await navigator.clipboard.writeText(output.viralMeta.copyAllText);
    setStatusMsg('टाइटल और हैशटैग कॉपी हो गए!');
  };

  return (
    <div className="min-h-screen bg-[#F0F2F5] text-[#1C1E21] pb-12">
      <header className="sticky top-0 z-20 bg-white border-b border-gray-300 px-4 py-3 flex items-center justify-between">
        <div>
          <h1 className="text-lg font-extrabold text-[#1877F2]">Flow Pro Reel Studio</h1>
          <p className="text-xs text-gray-600">5s–90s AI Director • SFX • Music • Story Thumbnail</p>
        </div>
        <button
          onClick={handleSyncResult}
          disabled={busy}
          className="bg-[#1877F2] text-white text-xs font-bold px-3 py-2 rounded-lg flex items-center gap-1"
        >
          <RefreshCw className={`w-4 h-4 ${busy ? 'animate-spin' : ''}`} /> Sync
        </button>
      </header>

      {statusMsg && (
        <div className="mx-4 mt-3 bg-white border-l-4 border-[#1877F2] border border-gray-300 rounded-lg px-3 py-2 text-xs font-semibold">
          {statusMsg}
        </div>
      )}

      <nav className="bg-white border-b border-gray-300 px-3 py-2 flex gap-2">
        <button
          onClick={() => setTab('studio')}
          className={`flex-1 py-2 text-xs font-bold rounded-lg border ${
            tab === 'studio' ? 'bg-[#1877F2] text-white border-[#1877F2]' : 'bg-[#F0F2F5] text-[#1C1E21] border-gray-300'
          }`}
        >
          🎬 वीडियो स्टूडियो
        </button>
        <button
          onClick={() => setTab('vault')}
          className={`flex-1 py-2 text-xs font-bold rounded-lg border ${
            tab === 'vault' ? 'bg-[#1877F2] text-white border-[#1877F2]' : 'bg-[#F0F2F5] text-[#1C1E21] border-gray-300'
          }`}
        >
          🔑 Vault (API Keys)
        </button>
      </nav>

      <main className="p-4 max-w-xl mx-auto space-y-4">
        {tab === 'studio' && (
          <>
            {/* INPUT CARD: CLIPS + EDIT PROMPT ONLY */}
            <section className="bg-white border border-gray-300 rounded-xl p-4 space-y-3">
              <div className="font-bold text-sm text-[#1877F2] flex items-center gap-1.5">
                <Upload className="w-4 h-4" /> 1. वीडियो पार्ट्स चुनें (5 सेकंड से 90 सेकंड तक)
              </div>
              <input
                type="file"
                accept="video/mp4,video/*"
                multiple
                onChange={handleFilePick}
                className="w-full text-xs bg-[#F0F2F5] border border-gray-300 rounded-lg p-2.5"
              />
              {files.length > 0 && (
                <div className="text-xs text-[#42B72A] font-bold">
                  चुने गए पार्ट्स ({files.length}): {files.map((f) => f.name).join(', ')}
                </div>
              )}

              <div className="font-bold text-sm text-[#1877F2] flex items-center gap-1.5 pt-1">
                <Wand2 className="w-4 h-4" /> 2. Edit Prompt लिखें (कोई भी कहानी या निर्देश)
              </div>
              <textarea
                rows={4}
                value={editPrompt}
                onChange={(e) => setEditPrompt(e.target.value)}
                placeholder="जैसे: यह गाँव की सस्पेंस कहानी है, खाली गैप काटकर तेज़ बनाओ, सस्पेंस म्यूज़िक और डरावने साउंड इफ़ेक्ट्स लगाओ, कैरेक्टर की असली आवाज़ साफ रखना, और थंबनेल पर 'असली सच खुला!' लिखना।"
                className="w-full bg-[#F0F2F5] border border-gray-300 rounded-lg p-3 text-xs text-[#1C1E21]"
              />

              <button
                onClick={handleStartEdit}
                disabled={busy}
                className="w-full bg-[#42B72A] text-white font-extrabold py-3 rounded-xl text-sm"
              >
                {busy ? 'अपलोड हो रहा है...' : '🚀 वीडियो भेजें व प्रो एडिट शुरू करें'}
              </button>
            </section>

            {/* BOX 1: FINAL EDITED VIDEO */}
            <section className="bg-white border border-gray-300 rounded-xl p-4 space-y-2.5">
              <div className="font-bold text-sm text-[#1C1E21] flex items-center gap-1.5">
                <Film className="w-4 h-4 text-[#1877F2]" /> साँचा 1: तैयार एडिटेड वीडियो (5s–90s)
              </div>
              {output?.videoUrl ? (
                <>
                  <video src={output.videoUrl} controls className="w-full rounded-lg border border-gray-300 bg-black max-h-96" />
                  <a
                    href={output.videoUrl}
                    download="final_reel.mp4"
                    target="_blank"
                    rel="noreferrer"
                    className="w-full bg-[#1877F2] text-white font-bold py-2.5 rounded-lg text-xs flex items-center justify-center gap-1.5"
                  >
                    <Download className="w-4 h-4" /> फाइनल वीडियो डाउनलोड करें
                  </a>
                </>
              ) : (
                <p className="text-xs text-gray-500">एडिट पूरा होने के बाद Sync दबाने पर यहाँ वीडियो दिखेगा।</p>
              )}
            </section>

            {/* BOX 2: STORY THUMBNAIL */}
            <section className="bg-white border border-gray-300 rounded-xl p-4 space-y-2.5">
              <div className="font-bold text-sm text-[#1C1E21] flex items-center gap-1.5">
                <ImageIcon className="w-4 h-4 text-[#42B72A]" /> साँचा 2: कहानी वाला थंबनेल
              </div>
              {output?.thumbnailUrl ? (
                <>
                  <img src={output.thumbnailUrl} alt="Story Thumbnail" className="w-full rounded-lg border border-gray-300 max-h-96 object-contain bg-[#F0F2F5]" />
                  <a
                    href={output.thumbnailUrl}
                    download="thumbnail.png"
                    target="_blank"
                    rel="noreferrer"
                    className="w-full bg-[#42B72A] text-white font-bold py-2.5 rounded-lg text-xs flex items-center justify-center gap-1.5"
                  >
                    <Download className="w-4 h-4" /> थंबनेल डाउनलोड करें
                  </a>
                </>
              ) : (
                <p className="text-xs text-gray-500">यहाँ कहानी के टेक्स्ट के साथ बना थंबनेल दिखेगा।</p>
              )}
            </section>

            {/* BOX 3: VIRAL TITLE & HASHTAGS */}
            <section className="bg-white border border-gray-300 rounded-xl p-4 space-y-2.5">
              <div className="font-bold text-sm text-[#1C1E21] flex items-center gap-1.5">
                <Hash className="w-4 h-4 text-[#1877F2]" /> साँचा 3: वायरल टाइटल व हैशटैग
              </div>
              {output?.viralMeta ? (
                <>
                  <div className="bg-[#F0F2F5] border border-gray-300 rounded-lg p-3 text-xs whitespace-pre-wrap leading-relaxed">
                    {output.viralMeta.copyAllText}
                  </div>
                  <button
                    onClick={handleCopyMeta}
                    className="w-full bg-[#1877F2] text-white font-bold py-2.5 rounded-lg text-xs flex items-center justify-center gap-1.5"
                  >
                    <Copy className="w-4 h-4" /> पूरा टाइटल व हैशटैग कॉपी करें
                  </button>
                </>
              ) : (
                <p className="text-xs text-gray-500">यहाँ वीडियो को वायरल करने वाले टाइटल व हैशटैग आएँगे।</p>
              )}
            </section>
          </>
        )}

        {tab === 'vault' && (
          <div className="space-y-3">
            <button
              onClick={handleSyncSecrets}
              disabled={busy}
              className="w-full bg-[#42B72A] text-white font-extrabold py-3 rounded-xl text-sm flex items-center justify-center gap-1.5"
            >
              <KeyRound className="w-4 h-4" /> {busy ? 'Sync हो रहा है...' : '🔄 Sync All Keys to GitHub Secrets'}
            </button>

            <KeyCard label="GitHub PAT Token" value={vault.githubPat} onChange={(v) => setVault({ ...vault, githubPat: v })} onSave={(v) => handleSaveKey('githubPat', v, 'GitHub PAT')} secret />
            <KeyCard label="GitHub Repo (owner/repo)" value={vault.githubRepo} onChange={(v) => setVault({ ...vault, githubRepo: v })} onSave={(v) => handleSaveKey('githubRepo', v, 'GitHub Repo')} />
            <KeyCard label="Gemini API Key (Video Director)" value={vault.geminiKey} onChange={(v) => setVault({ ...vault, geminiKey: v })} onSave={(v) => handleSaveKey('geminiKey', v, 'Gemini Key')} secret />
            <KeyCard label="NVIDIA Master API Key (Viral Writer)" value={vault.nvidiaKey} onChange={(v) => setVault({ ...vault, nvidiaKey: v })} onSave={(v) => handleSaveKey('nvidiaKey', v, 'NVIDIA Key')} secret />
            <KeyCard label="Groq API Key (Fast Failover)" value={vault.groqKey} onChange={(v) => setVault({ ...vault, groqKey: v })} onSave={(v) => handleSaveKey('groqKey', v, 'Groq Key')} secret />
            <KeyCard label="Cloudflare Account ID (Thumbnail)" value={vault.cloudflareAccountId} onChange={(v) => setVault({ ...vault, cloudflareAccountId: v })} onSave={(v) => handleSaveKey('cloudflareAccountId', v, 'Cloudflare ID')} />
            <KeyCard label="Cloudflare API Token (Thumbnail)" value={vault.cloudflareApiToken} onChange={(v) => setVault({ ...vault, cloudflareApiToken: v })} onSave={(v) => handleSaveKey('cloudflareApiToken', v, 'Cloudflare Token')} secret />
          </div>
        )}
      </main>
    </div>
  );
}

function KeyCard({ label, value, onChange, onSave, secret }: { label: string; value: string; onChange: (v: string) => void; onSave: (v: string) => void; secret?: boolean }) {
  return (
    <div className="bg-white border border-gray-300 rounded-xl p-3 space-y-1.5">
      <label className="block text-xs font-bold text-[#1C1E21]">{label}</label>
      <div className="flex gap-2">
        <input
          type={secret ? 'password' : 'text'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="यहाँ पेस्ट करें..."
          className="flex-1 bg-[#F0F2F5] border border-gray-300 rounded-lg px-2.5 py-2 text-xs text-[#1C1E21]"
        />
        <button onClick={() => onSave(value)} className="bg-[#1877F2] text-white text-xs font-bold px-3 py-2 rounded-lg">
          Save
        </button>
      </div>
    </div>
  );
}
