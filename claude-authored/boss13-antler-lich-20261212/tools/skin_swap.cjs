'use strict';
/* 第 2／3 套貼圖套回已綁好的成品：
   node skin_swap.cjs <成品.glb> <貼圖來源.glb> <輸出.glb>
   依材質用途（底色／金屬粗糙／法線）把來源的三張貼圖換進成品；網格、權重、骨架與動畫的資料區塊逐位元不動。
   使用前先確認兩個來源的網格與 UV 相同（見 SOURCE.md）。 */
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

function roles(json) {
  if (json.materials.length !== 1) throw new Error('Expected one material');
  const m = json.materials[0], pbr = m.pbrMetallicRoughness || {};
  const image = ref => { if (!ref) throw new Error('Missing texture role'); return json.textures[ref.index].source; };
  return { base: image(pbr.baseColorTexture), mr: image(pbr.metallicRoughnessTexture), normal: image(m.normalTexture) };
}

const [builtFile, skinFile, outFile] = process.argv.slice(2);
if (!outFile) throw new Error('Usage: node skin_swap.cjs <built.glb> <skin.glb> <out.glb>');
const built = read(builtFile), skin = read(skinFile);
const target = roles(built.json), source = roles(skin.json);
const replace = new Map();          // built image index -> source image index
for (const role of ['base', 'mr', 'normal']) replace.set(target[role], source[role]);
if (replace.size !== 3) throw new Error('Texture roles share an image');

const json = JSON.parse(JSON.stringify(built.json));
const imageView = new Map(json.images.map((image, index) => [image.bufferView, index]));
const chunks = [];
let offset = 0;
json.bufferViews.forEach((v, index) => {
  let data = built.view(index);
  if (imageView.has(index)) {
    const from = skin.json.images[replace.get(imageView.get(index))];
    data = skin.view(from.bufferView);
    json.images[imageView.get(index)].mimeType = from.mimeType;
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
console.log('SKIN_SWAP', outFile, [...replace].map(([to, from]) => to + '<-' + from + ':' + skin.json.images[from].mimeType).join(' '));
