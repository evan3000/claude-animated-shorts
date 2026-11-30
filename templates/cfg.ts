// Configuration for the animated shorts

export interface VoiceConfig {
  language: "en-US" | "pt-BR";
  voice: string; // Will support: AndrewMultilingualNeural (en-US), pt-BR-FranciscaNeural, pt-BR-AntonioNeural
}

// Default configuration
export const DEFAULT_CONFIG: VoiceConfig = {
  language: "pt-BR",
  voice: "pt-BR-FranciscaNeural",
};

// Resolution options
export type Resolution = "preview" | "full";

export interface RenderConfig {
  resolution: Resolution;
  fps: number;
}

export const RESOLUTION_OPTIONS: Record<Resolution, RenderConfig> = {
  preview: {
    resolution: "preview",
    width: 1280,
    height: 720,
    fps: 15
  },
  full: {
    resolution: "full",
    width: 1920,
    height: 1080,
    fps: 30
  }
};