// usage: node scripts/render-short.mjs <preview|final|2k> <out.mp4> [audio.wav] [compositionId]
//   preview: 720x1280, 15 fps (renders every 2nd frame, ~4x fewer pixels+frames)  -> quick check
//   final:   1080x1920, 30 fps                                                    -> upload
//   2k:      1440x2560, 30 fps (the original --scale 1.3333 export)
// The composition stays 1080x1920 @ 30 fps; only the output scale and frame step change, so story timing is untouched.
// audio.wav (e.g. out/<name>/audio/mix.wav) is muxed in; without it the video is silent.
// BRIDGE_ENTRY=src/sandboxes/<n>/index.tsx renders a sandbox copy. REMOTION_TMP=<big drive folder> keeps bundles off C:.
import fs from "node:fs";
if (process.env.REMOTION_TMP) { fs.mkdirSync(process.env.REMOTION_TMP, { recursive: true }); process.env.TEMP = process.env.TMP = process.env.REMOTION_TMP; }
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { bundle } from "@remotion/bundler";
import { renderFrames, selectComposition } from "@remotion/renderer";

const MODES = {
  preview: { scale: 2 / 3, step: 2, crf: 26, jpegQuality: 80 },
  final: { scale: 1, step: 1, crf: 18, jpegQuality: 92 },
  "2k": { scale: 4 / 3, step: 1, crf: 16, jpegQuality: 95 },
};
const [modeName, out, audio, compId = "BridgeShort"] = process.argv.slice(2);
const mode = MODES[modeName];
if (!mode || !out) {
  console.error("usage: node scripts/render-short.mjs <preview|final|2k> <out.mp4> [audio.wav] [compositionId]");
  process.exit(1);
}
if (audio && !fs.existsSync(audio)) { console.error(`audio not found: ${audio}`); process.exit(1); }

const browserExecutable = process.env.BROWSER_EXECUTABLE || null;
const chromiumOptions = { gl: process.env.REMOTION_GL || "angle" };
const serveUrl = await bundle({ entryPoint: path.resolve(process.env.BRIDGE_ENTRY || "src/index.ts"), publicDir: path.resolve("public") });
const composition = await selectComposition({ serveUrl, id: compId, browserExecutable, chromiumOptions });
const fps = composition.fps / mode.step;
const w = Math.round((composition.width * mode.scale) / 2) * 2, h = Math.round((composition.height * mode.scale) / 2) * 2;
console.log(`${modeName}: ${w}x${h} @ ${fps} fps, ${Math.ceil(composition.durationInFrames / mode.step)} frames`);

const framesDir = fs.mkdtempSync(path.join(os.tmpdir(), `short-${modeName}-`));
const t0 = Date.now();
await renderFrames({
  composition, serveUrl, outputDir: framesDir, imageFormat: "jpeg", jpegQuality: mode.jpegQuality,
  scale: mode.scale, everyNthFrame: mode.step, browserExecutable, chromiumOptions, timeoutInMilliseconds: 180000,
  inputProps: {}, onStart: () => {}, onFrameUpdate: (done) => { if (done % 50 === 0) console.log("frames", done); },
});
console.log("frames done in", ((Date.now() - t0) / 1000).toFixed(0) + "s");

// Frame files keep their composition numbers (gaps in preview), so list them in order instead of using a %d pattern.
const files = fs.readdirSync(framesDir).filter((f) => /\.jpe?g$/i.test(f))
  .sort((a, b) => Number(a.match(/(\d+)\.\w+$/)[1]) - Number(b.match(/(\d+)\.\w+$/)[1]));
if (!files.length) throw new Error("no frames rendered");
const list = path.join(framesDir, "frames.txt");
fs.writeFileSync(list, files.map((f) => `file '${path.join(framesDir, f).replace(/\\/g, "/")}'\nduration ${1 / fps}`).join("\n")
  + `\nfile '${path.join(framesDir, files[files.length - 1]).replace(/\\/g, "/")}'\n`);

fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
const args = ["-y", "-f", "concat", "-safe", "0", "-i", list];
if (audio) args.push("-i", audio);
args.push("-map", "0:v:0");
if (audio) args.push("-map", "1:a:0", "-c:a", "aac", "-b:a", "192k");
args.push("-vf", `scale=${w}:${h}:flags=lanczos,fps=${fps}`, "-c:v", "libx264", "-preset", modeName === "preview" ? "veryfast" : "slow",
  "-crf", String(mode.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-t", String(composition.durationInFrames / composition.fps), out);
const r = spawnSync(process.env.FFMPEG || "ffmpeg", args, { stdio: "inherit" });
fs.rmSync(framesDir, { recursive: true, force: true });
if (r.status !== 0) { console.error("ffmpeg failed"); process.exit(r.status || 1); }
console.log(`wrote ${out} (${w}x${h} @ ${fps} fps)`);
