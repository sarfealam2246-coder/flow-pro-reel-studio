export interface StudioVault {
  githubPat: string;
  githubRepo: string;
  geminiKey: string;
  nvidiaKey: string;
  groqKey: string;
  cloudflareAccountId: string;
  cloudflareApiToken: string;
}

export interface ViralMeta {
  title: string;
  description: string;
  hashtags: string[];
  copyAllText: string;
}

export interface StudioOutput {
  videoUrl: string;
  thumbnailUrl: string;
  viralMeta: ViralMeta | null;
  syncedAt: string;
}
