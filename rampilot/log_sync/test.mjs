// Node 24, no network or cloud credentials.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
const src = stripTypeScriptTypes(readFileSync(new URL('./index.ts', import.meta.url),'utf8'))
  .replace(/^import .*$/m,'').replaceAll('export async function','async function').replaceAll('export function','function');
const run = new (Object.getPrototypeOf(async function(){}).constructor)(
  'Bun','fetch','S3Client','ListObjectsV2Command','GetObjectCommand','PutObjectCommand','console',src);
const env = {S3_BUCKET:'mock', S3_ENDPOINT:'mock', S3_ACCESS_KEY_ID:'dummy', S3_SECRET_ACCESS_KEY:'dummy',
  COMMA_JWT:'mock', RUN_UPLOAD_REQUESTS:'true'};
class List {constructor(x){this.x=x}}
class Get extends List {}
class Put extends List {}
for (const mode of ['parked','driving','unknown','restart','full','badReply','offline']) {
  const saved = new Map();
  let checks=0, requests=0, cancelled=0;
  class S3 {
    async send(cmd) {
      if (cmd instanceof Put) saved.set(cmd.x.Key,cmd.x.Body);
      else if (cmd instanceof Get) return {};
      else return {Contents:[]};
    }
  }
  const routes = Array.from({length:6},(_,i)=>({fullname:'d|trip'+i,segment_numbers:[0,1,2],end_time_utc_millis:10-i}));
  const fake = async (url,opts) => {
    const b = JSON.parse(opts?.body || '{}');
    const ok = data => ({ok:true,json:async()=>data});
    if (url.includes('me/devices')) return ok([{dongle_id:'d'}]);
    if (url.includes('routes_segments')) return ok(routes);
    if (url.endsWith('/files')) return ok({qlogs:[0,1,2].map(n=>'https://test.blob.core.windows.net/r/'+n+'/qlog.zst'),
      logs:['https://test.blob.core.windows.net/r/2/rlog.zst','https://test.blob.core.windows.net/r/2/fcamera.hevc']});
    if (url.includes('blob.core')) {
      assert.match(url,/\/[rq]log.zst$/);
      return {ok:true,headers:new Headers(),arrayBuffer:async()=>new Uint8Array([1]).buffer};
    }
    if (url.endsWith('upload_urls/')) return ok(b.paths.map(fn=>({url:'https://mock/'+fn})));
    if (b.method==='getMessage') {
      checks++;
      return ok({result:{deviceState:{started:mode==='unknown'?null:mode==='driving'||(mode==='restart'&&checks>1)}}});
    }
    if (b.method==='listDataDirectory') {
      if (mode==='offline') throw Error('offline');
      return ok({result:routes.map((_,i)=>'trip'+i+'--0/rlog.zst')});
    }
    if (b.method==='listUploadQueue') return ok({result:Array.from({length:mode==='full'?8:1},()=>({id:'old'}))});
    if (b.method==='cancelUpload') {cancelled++;return ok({result:true})}
    if (b.method==='uploadFilesToUrls') {
      requests++;
      const files=b.params.files_data;
      assert.equal(files.length,6);
      assert.ok(files.every(f=>!f.allow_cellular && f.fn.endsWith('--0/rlog.zst')));
      return ok({result:mode==='badReply'?{}:{enqueued:4,items:files.slice(0,4).map(f=>({url:f.url,id:f.fn})),failed:[files[4].fn]}});
    }
    throw Error(url);
  };
  await run({env},fake,S3,List,Get,Put,{log(){},error(){}});
  const status = JSON.parse(saved.get('status/latest.json'));
  assert.equal(status.checkedRoutes,6);
  assert.equal(status.uploaded,12);
  assert.equal(status.rlogsStored,6);
  assert.equal(requests,Number(['parked','badReply'].includes(mode)));
  assert.equal(cancelled,Number(['driving','restart'].includes(mode)));
  assert.equal(status.requested,mode==='parked'?4:0);
  assert.equal(status.phase,['offline','badReply'].includes(mode)?'partial':'completed');
  if (mode==='parked') {
    assert.equal(status.unavailable,6);
    assert.equal(status.rejected,1);
    assert.equal(status.unconfirmed,1);
    assert.ok(saved.has('requests/d|trip3.json'));
    assert.ok(!saved.has('requests/d|trip4.json'));
  }
  console.log(mode,'passed');
}
