// Deterministic extraction of the supplied art. Never removes enclosed whites.
import sharp from "sharp";
import { mkdir, readdir, copyFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import path from "node:path";
const input = "C:/Users/PC/Downloads";
const root = "static/assets/pastel";
for (const dir of [
  "branding",
  "characters",
  "furniture",
  "reference",
  "decorations",
  "themes",
])
  await mkdir(`${root}/${dir}`, { recursive: true });
const files = await readdir(input);
const find = (token) =>
  files.find((f) => f.includes(token) && f.endsWith(".png"));
const manifest = [];
async function extract(token, target, crop) {
  const source = find(token);
  if (!source) throw new Error(token);
  let pipeline = sharp(path.join(input, source));
  if (crop)
    pipeline = pipeline.extract({
      left: crop[0],
      top: crop[1],
      width: crop[2],
      height: crop[3],
    });
  const {
    data,
    info: { width: w, height: h },
  } = await pipeline.ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const seen = new Uint8Array(w * h),
    queue = new Int32Array(w * h);
  let head = 0,
    tail = 0;
  const visit = (p) => {
    if (seen[p]) return;
    const k = p * 4,
      lo = Math.min(data[k], data[k + 1], data[k + 2]),
      hi = Math.max(data[k], data[k + 1], data[k + 2]);
    if (lo < 238 || hi - lo > 23) return;
    seen[p] = 1;
    queue[tail++] = p;
  };
  for (let x = 0; x < w; x++) {
    visit(x);
    visit((h - 1) * w + x);
  }
  for (let y = 0; y < h; y++) {
    visit(y * w);
    visit(y * w + w - 1);
  }
  while (head < tail) {
    const p = queue[head++],
      x = p % w,
      y = Math.floor(p / w);
    if (x) visit(p - 1);
    if (x < w - 1) visit(p + 1);
    if (y) visit(p - w);
    if (y < h - 1) visit(p + w);
  }
  let l = w,
    t = h,
    r = 0,
    b = 0;
  for (let p = 0; p < w * h; p++) {
    if (seen[p]) data[p * 4 + 3] = 0;
    else {
      const x = p % w,
        y = Math.floor(p / w);
      l = Math.min(l, x);
      r = Math.max(r, x);
      t = Math.min(t, y);
      b = Math.max(b, y);
    }
  }
  l = Math.max(0, l - 4);
  t = Math.max(0, t - 4);
  r = Math.min(w - 1, r + 4);
  b = Math.min(h - 1, b + 4);
  await sharp(data, { raw: { width: w, height: h, channels: 4 } })
    .extract({ left: l, top: t, width: r - l + 1, height: b - t + 1 })
    .png()
    .toFile(`${root}/${target}`);
  manifest.push({
    source,
    target,
    crop: crop || null,
    method: "border-connected pale background only; enclosed pixels preserved",
    sha256: createHash("sha256")
      .update(await readFile(path.join(input, source)))
      .digest("hex"),
  });
}
await extract("02_38_16-1", "characters/mint.png");
await extract("02_38_22-2", "characters/purple.png");
await extract("02_38_25-3", "characters/pink.png");
await extract("03_30_55-4", "characters/user-back.png", [30, 150, 350, 430]);
await extract("03_30_55-4", "characters/user-front.png", [382, 108, 415, 485]);
await extract("02_38_32-5", "furniture/round-table.png");
await extract("02_38_36-6", "furniture/wood-chair.png");
await extract(
  "파스텔 마스코트와",
  "branding/bstom-logo.png",
  [210, 140, 1320, 680],
);
await extract("03_26_09-1", "decorations/plant.png", [25, 25, 210, 310]);
await extract("03_26_09-1", "decorations/books.png", [603, 124, 248, 213]);
await extract("03_26_09-1", "decorations/laptop.png", [565, 345, 264, 239]);
await extract("03_26_09-1", "decorations/mug.png", [326, 617, 157, 160]);
await extract("03_26_09-1", "decorations/map.png", [480, 800, 350, 214]);
const names = ["default", "forest", "lab", "space", "cafe", "library"];
const tokens = [
  "03_30_57-5",
  "03_31_02-6",
  "03_31_05-7",
  "03_31_11-8",
  "03_31_16-9",
  "03_31_20-10",
];
for (let i = 0; i < names.length; i++) {
  await sharp(path.join(input, find(tokens[i])))
    .resize(560)
    .webp({ quality: 85 })
    .toFile(`${root}/themes/${names[i]}.webp`);
}
const refs = {
  "03_14_30-1": "user-angles-a",
  "03_14_33-2": "mint-angles-a",
  "03_14_37-3": "purple-angles-a",
  "03_14_40-4": "pink-angles-a",
  "03_14_49-1": "user-angles-b",
  "03_14_52-2": "mint-angles-b",
  "03_14_55-3": "purple-angles-b",
  "03_14_57-4": "pink-angles-b",
  "03_26_09-1": "props-sheet",
  "03_26_13-2": "spot-illustrations",
  "03_30_44-1": "mint-parts",
  "03_30_47-2": "purple-parts",
  "03_30_52-3": "pink-parts",
  "03_30_55-4": "user-parts",
  "03_33_13-1": "scene-default",
  "03_33_16-2": "scene-forest",
  "03_33_20-3": "scene-lab",
  "03_33_22-4": "scene-space",
  "03_33_24-5": "scene-cafe",
  "03_33_26-6": "scene-library",
  "파스텔 BSTOM": "branding-board",
};
for (const [token, name] of Object.entries(refs))
  await copyFile(
    path.join(input, find(token)),
    `${root}/reference/${name}.png`,
  );
await copyFile(
  "image/부산 여행 브레인스토밍 UI Mockup.png",
  `${root}/reference/ui-main.png`,
);
await writeFile(
  `${root}/manifest.json`,
  JSON.stringify(
    {
      note: "Original files remain untouched in Downloads. Reference art is never used as the app background. Theme images are preview thumbnails only.",
      assets: manifest,
    },
    null,
    2,
  ),
);
console.log(
  `Prepared ${manifest.length} independent assets and reference catalog.`,
);
