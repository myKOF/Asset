'use strict';
/* 第 2／3 套貼圖套回已綁好的成品（沿用骸骨巫妖 boss13 的工具，加上巨劍配色）：
   node skin_swap.cjs <成品.glb> <貼圖來源.glb> <輸出.glb> [--uv <首套原檔.glb>] [--sword <巨劍貼圖資料夾>]
   依材質用途（底色／金屬粗糙／法線）把來源的三張貼圖換進成品的身體材質（唯一有法線貼圖的材質）；
   --sword 再把巨劍各材質（Sword_Steel 等）的底色圖換成資料夾裡同名的 PNG（tools/sword.py --palette 產生）。
   骨架、權重、掛點與動畫的資料區塊逐位元不動。
   來源與首套的網格相同但 UV 排法不同時加 --uv：以首套原檔對照，逐個三角面的每個角換成來源的 UV
   （同一頂點在新 UV 接縫兩側時複製成兩個頂點，位置、法線、權重照抄）。
   兩種情況都要先確認來源與首套的頂點位置相同（見 SOURCE.md）。 */
const fs = require('node:fs');

function read(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.toString('latin1', 0, 4) !== 'glTF') throw new Error('Not a GLB: ' + file);
  const jsonLength = bytes.readUInt32LE(12);
  const json = JSON.parse(bytes.toString('utf8', 20, 20 + jsonLength));
  const binStart = 20 + jsonLength + 8;
  const bin = bytes.subarray(binStart, binStart + bytes.readUInt32LE(20 + jsonLength));
  const view = index => {
    const v = json.bufferViews[index];
    return bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength);
  };
  return { json, view };
}

const SIZE = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
const COUNT = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };
/* 讀一個 accessor 成數字陣列（緊密排列，不支援 byteStride／sparse；成品與原檔都是這樣） */
function values(g, index) {
  const a = g.json.accessors[index], v = g.json.bufferViews[a.bufferView];
  if (v.byteStride || a.sparse) throw new Error('Unsupported accessor layout');
  const n = COUNT[a.type], s = SIZE[a.componentType], data = g.view(a.bufferView), off = a.byteOffset || 0;
  const out = new Array(a.count * n);
  for (let k = 0; k < out.length; k++) {
    const p = off + k * s;
    out[k] = a.componentType === 5126 ? data.readFloatLE(p) : a.componentType === 5125 ? data.readUInt32LE(p)
      : a.componentType === 5123 ? data.readUInt16LE(p) : a.componentType === 5121 ? data.readUInt8(p)
      : a.componentType === 5122 ? data.readInt16LE(p) : data.readInt8(p);
  }
  return out;
}
function pack(componentType, list) {
  const s = SIZE[componentType], b = Buffer.alloc(list.length * s);
  list.forEach((x, k) => {
    const p = k * s;
    if (componentType === 5126) b.writeFloatLE(x, p); else if (componentType === 5125) b.writeUInt32LE(x, p);
    else if (componentType === 5123) b.writeUInt16LE(x, p); else if (componentType === 5121) b.writeUInt8(x, p);
    else if (componentType === 5122) b.writeInt16LE(x, p); else b.writeInt8(x, p);
  });
  return b;
}
function primitive(g) {
  const body = g.json.meshes.filter(m => m.primitives.some(p => g.json.materials[p.material] && g.json.materials[p.material].normalTexture));
  if (body.length !== 1 || body[0].primitives.length !== 1) throw new Error('Expected one body mesh primitive');
  return body[0].primitives[0];
}

function roles(json) {
  const body = json.materials.filter(m => m.normalTexture);
  if (body.length !== 1) throw new Error('Expected one body material (the one with a normal map)');
  const m = body[0], pbr = m.pbrMetallicRoughness || {};
  const image = ref => { if (!ref) throw new Error('Missing texture role'); return json.textures[ref.index].source; };
  return { base: image(pbr.baseColorTexture), mr: image(pbr.metallicRoughnessTexture), normal: image(m.normalTexture) };
}

/* 成品每個三角面角的新 UV：成品 UV＝首套 UV → 找首套原檔同 UV 的三角面 → 同位置的來源三角面 → 該角的來源 UV */
function remapUv(built, firstSource, skin) {
  const geo = g => { const p = primitive(g); return { P: values(g, p.attributes.POSITION), UV: values(g, p.attributes.TEXCOORD_0), I: values(g, p.indices) }; };
  const B = geo(built), A = geo(firstSource), S = geo(skin);
  const q = x => Math.round(x * 1e4);
  /* 首套原檔的三角面依 UV 重心分格；成品的三角面找三個角 UV 都在 1e-5 內的那一個（必須剛好一個） */
  const cuv = (M, t) => [0, 1].map(c => (M.UV[2 * M.I[t] + c] + M.UV[2 * M.I[t + 1] + c] + M.UV[2 * M.I[t + 2] + c]) / 3);
  const uvCell = x => Math.floor(x * 200);
  const byUv = new Map();
  for (let t = 0; t < A.I.length; t += 3) { const k = cuv(A, t).map(uvCell).join(','); if (!byUv.has(k)) byUv.set(k, []); byUv.get(k).push(t); }
  const cen = (M, t) => [0, 1, 2].map(c => (M.P[3 * M.I[t] + c] + M.P[3 * M.I[t + 1] + c] + M.P[3 * M.I[t + 2] + c]) / 3);
  const grid = new Map();
  for (let t = 0; t < S.I.length; t += 3) { const k = cen(S, t).map(q).join(','); if (!grid.has(k)) grid.set(k, []); grid.get(k).push(t); }
  const dist = (M, i, N, j) => Math.hypot(M.P[3 * i] - N.P[3 * j], M.P[3 * i + 1] - N.P[3 * j + 1], M.P[3 * i + 2] - N.P[3 * j + 2]);
  const uvDist = (M, i, N, j) => Math.hypot(M.UV[2 * i] - N.UV[2 * j], M.UV[2 * i + 1] - N.UV[2 * j + 1]);
  const corner = new Array(B.I.length);
  let worstPos = 0;
  for (let t = 0; t < B.I.length; t += 3) {
    const c1 = cuv(B, t).map(uvCell), hits = [];
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      for (const a of byUv.get((c1[0] + dx) + ',' + (c1[1] + dy)) || []) {
        let d = 0;
        for (let i = 0; i < 3; i++) d = Math.max(d, Math.min(...[0, 1, 2].map(j => uvDist(B, B.I[t + i], A, A.I[a + j]))));
        if (d < 1e-5) hits.push(a);
      }
    }
    if (hits.length !== 1) throw new Error('Built triangle ' + t / 3 + ' has ' + (hits ? hits.length : 0) + ' UV matches in the first source');
    const a = hits[0], c0 = cen(A, a).map(q);
    let best = null, bestD = Infinity;
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
      for (const s of grid.get([c0[0] + dx, c0[1] + dy, c0[2] + dz].join(',')) || []) {
        let d = 0;
        for (let i = 0; i < 3; i++) d = Math.max(d, Math.min(...[0, 1, 2].map(j => dist(A, A.I[a + i], S, S.I[s + j]))));
        if (d < bestD) { bestD = d; best = s; }
      }
    }
    if (best === null || bestD > 1e-5) throw new Error('No same-position source triangle for built triangle ' + t / 3);
    worstPos = Math.max(worstPos, bestD);
    for (let c = 0; c < 3; c++) {
      const bv = B.I[t + c];
      const ai = [0, 1, 2].map(j => A.I[a + j]).reduce((x, y) => uvDist(B, bv, A, y) < uvDist(B, bv, A, x) ? y : x);
      const si = [0, 1, 2].map(j => S.I[best + j]).reduce((x, y) => dist(A, ai, S, y) < dist(A, ai, S, x) ? y : x);
      corner[t + c] = [S.UV[2 * si], S.UV[2 * si + 1]];
    }
  }
  return { B, corner, worstPos };
}

const args = process.argv.slice(2);
const uvAt = args.indexOf('--uv');
const firstFile = uvAt >= 0 ? args.splice(uvAt, 2)[1] : null;
const swordAt = args.indexOf('--sword');
const swordDir = swordAt >= 0 ? args.splice(swordAt, 2)[1] : null;
const [builtFile, skinFile, outFile] = args;
if (!outFile) throw new Error('Usage: node skin_swap.cjs <built.glb> <skin.glb> <out.glb> [--uv <first source.glb>]');
const built = read(builtFile), skin = read(skinFile);
const target = roles(built.json), source = roles(skin.json);
const replace = new Map();          // built image index -> source image index
for (const role of ['base', 'mr', 'normal']) replace.set(target[role], source[role]);
if (replace.size !== 3) throw new Error('Texture roles share an image');

const json = JSON.parse(JSON.stringify(built.json));
const newData = new Map();          // bufferView index -> replacement bytes
let note = '';
if (firstFile) {
  const { corner, worstPos } = remapUv(built, read(firstFile), skin);
  const prim = json.meshes[0].primitives[0], idxAcc = json.accessors[prim.indices];
  const oldIndex = values(built, prim.indices);
  const attrs = Object.entries(prim.attributes).map(([name, index]) => ({ name, index, acc: json.accessors[index], data: values(built, index) }));
  const keyOf = new Map(), order = [], indices = [];
  oldIndex.forEach((v, k) => {
    const uv = corner[k], key = v + '/' + uv[0] + ',' + uv[1];
    if (!keyOf.has(key)) { keyOf.set(key, order.length); order.push([v, uv]); }
    indices.push(keyOf.get(key));
  });
  for (const at of attrs) {
    const n = COUNT[at.acc.type], list = [];
    for (const [v, uv] of order) {
      if (at.name === 'TEXCOORD_0') list.push(uv[0], uv[1]);
      else for (let c = 0; c < n; c++) list.push(at.data[v * n + c]);
    }
    if (at.acc.bufferView === undefined || attrs.some(o => o !== at && o.acc.bufferView === at.acc.bufferView)) throw new Error('Shared vertex view');
    newData.set(at.acc.bufferView, pack(at.acc.componentType, list));
    at.acc.count = order.length;
    if (at.name === 'TEXCOORD_0') { at.acc.min = [0, 1].map(c => Math.min(...list.filter((_, k) => k % 2 === c))); at.acc.max = [0, 1].map(c => Math.max(...list.filter((_, k) => k % 2 === c))); }
  }
  if (order.length > 65535 && idxAcc.componentType === 5123) throw new Error('Too many vertices for 16-bit indices');
  newData.set(idxAcc.bufferView, pack(idxAcc.componentType, indices));
  note = ' uv-remap verts ' + (Math.max(...oldIndex) + 1) + '->' + order.length + ' worstPos ' + worstPos.toExponential(2);
}

const imageView = new Map(json.images.map((image, index) => [image.bufferView, index]));
const swordSwapped = [];
const chunks = [];
let offset = 0;
json.bufferViews.forEach((v, index) => {
  let data = newData.get(index) || built.view(index);
  if (imageView.has(index) && replace.has(imageView.get(index))) {
    const from = skin.json.images[replace.get(imageView.get(index))];
    data = skin.view(from.bufferView);
    json.images[imageView.get(index)].mimeType = from.mimeType;
  } else if (imageView.has(index) && swordDir && /^Sword_/.test(json.images[imageView.get(index)].name || '')
             && fs.existsSync(require('node:path').join(swordDir, json.images[imageView.get(index)].name + '.png'))) {
    // Sword_Void (the flat near-black inside of the guard) has no recoloured file and stays as it is
    const file = require('node:path').join(swordDir, json.images[imageView.get(index)].name + '.png');
    data = fs.readFileSync(file);
    json.images[imageView.get(index)].mimeType = 'image/png';
    swordSwapped.push(json.images[imageView.get(index)].name);
  }
  const pad = (4 - (offset % 4)) % 4;
  if (pad) { chunks.push(Buffer.alloc(pad)); offset += pad; }
  v.byteOffset = offset;
  v.byteLength = data.length;
  chunks.push(data);
  offset += data.length;
});
const tail = (4 - (offset % 4)) % 4;
if (tail) { chunks.push(Buffer.alloc(tail)); offset += tail; }
json.buffers = [{ byteLength: offset }];
let text = Buffer.from(JSON.stringify(json), 'utf8');
text = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, 0x20)]);
const header = Buffer.alloc(12);
header.write('glTF', 0, 'latin1'); header.writeUInt32LE(2, 4); header.writeUInt32LE(12 + 8 + text.length + 8 + offset, 8);
const chunk = (type, length) => { const b = Buffer.alloc(8); b.writeUInt32LE(length, 0); b.write(type, 4, 'latin1'); return b; };
fs.writeFileSync(outFile, Buffer.concat([header, chunk('JSON', text.length), text, chunk('BIN\0', offset), ...chunks]));
if (swordDir && !swordSwapped.length) throw new Error('No Sword_* image found to recolour');
console.log('SKIN_SWAP', outFile, [...replace].map(([to, from]) => to + '<-' + from + ':' + skin.json.images[from].mimeType).join(' ') + note
  + (swordDir ? ' sword ' + swordSwapped.join(',') : ''));
