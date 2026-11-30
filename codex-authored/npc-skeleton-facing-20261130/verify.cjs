'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const root=path.resolve(process.argv[2]),folder=path.join(root,'images/sprites/npc');
const record=JSON.parse(fs.readFileSync(path.join(__dirname,'review.json')));
const bytes=fs.readFileSync(path.join(folder,'npc.json'));
assert.equal(sha(bytes),sha(fs.readFileSync(path.join(__dirname,'npc.json'))),'game/library metadata identical');
const manifest=JSON.parse(bytes);
for(const key of record.auditedSprites)assert.equal(manifest.chars[key].facing,-1,key);
for(const change of record.changes){assert.deepEqual(manifest.chars[change.key],change.after);assert.equal(change.before.facing,1);assert.equal(change.after.facing,-1);}
const other=JSON.parse(bytes);for(const change of record.changes)delete other.chars[change.key].facing;
assert.equal(sha(JSON.stringify(other)),record.metadataWithoutCorrectedFacingSHA256,'only two facing fields changed');
const hashes=Object.fromEntries(fs.readdirSync(folder).filter(f=>f.endsWith('.png')).sort().map(f=>[f,sha(fs.readFileSync(path.join(folder,f)))]));
assert.equal(Object.keys(hashes).length,record.pngCount);assert.equal(sha(JSON.stringify(hashes)),record.pngTreeSHA256,'all NPC PNG bytes unchanged');
const builder=fs.readFileSync(path.join(root,'tools/npc-sprites/build_npc_sprites.py'),'utf8');
for(const change of record.changes)assert.match(builder,new RegExp("'"+change.key+"': g\\([^\\n]+facing=-1\\)"));
console.log('Skeleton metadata synchronized; only two facing fields changed; all '+record.pngCount+' NPC PNGs unchanged.');
