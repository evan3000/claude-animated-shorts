// Timeline of the bridge short: shots timed to the the voice words (~bridge-short/voice/words.json),
// story physics (column position, march phase, deck bounce, collapse) and the camera grammar measured in the

// -------------------------
// Resolution Configuration Settings
// -------------------------
const RES_FOUND: boolean = (process.env.SCALE && process.env.REND_MODE);
const DEFINE_MODE = process.env.REND_MODE;

// Desired FPS based on mode
const FPS: number = 
    (DEFINE_MODE === 'preview' ? 15 : 30);
export default FPS as const;

// Helper - used in whole video duration calcs
const MAIN_FULL_LENGTH = 67.5;
export const TOTAL: number =  
    (DEFINE_MODE === 'preview' ? 1 : 30/15) * MAIN_FULL_LENGTH * FPS;


// ------------ Story specific Values ------------
export const D0 = 6.0; // bank top + deck height (m)