// TTS Voice, Resolution and Remotion Rendering Configuration
// ----------------------------------------------------------

/** Possible Resolution levels (FPS/FRAMERATE factor)
 *  full:   Full quality, 30 FPS (height: 1080) 
 *  preview: Light draft mode, 15 FPS (height: 720)
 */
export type ResolutionType = "full" | "preview";

export type VoiceSettingsType = {
    language: "pt-BR" | "en-US";
    voice: string; // Example: AndrewMultilingual, jap-BR-Neural/GabriellaNeural
};

/** Video configuration for Remotion rendering
 */
export interface DynScaleConfig {
    scale: number; // Resolution multiplier (for height/width)
    mendScale?: string; // Optional pre-initialized value string
    demoMode?: boolean; // Changing if it's a demo or production
    Resolution: ResolutionType;
    APM?: boolean;
};

// Default output configuration and rendering settings
let gRenderConfig: DynScaleConfig = 
    {
        scale: parseFloat(process.env.SCALE) || 1.0,
        Resolution: process.env.REND_MODE as ResolutionType || 'full',
        APM: false // Faster Process Method for development
    };