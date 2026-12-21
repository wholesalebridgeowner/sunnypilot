import { S3Client, PutObjectCommand, ListObjectsV2Command, GetObjectCommand } from "@aws-sdk/client-s3@3";

const env = Bun.env;
const MAX_LOG_BYTES = 65 * 1024 * 1024;
const MAX_FILES_PER_RUN = 12;
const LOOKBACK_HOURS = 7 * 24;
const BUCKET = env.S3_BUCKET || "";
const jwt = (env.COMMA_JWT || "").trim();
const bucketReady = !!(BUCKET && env.S3_ENDPOINT && env.S3_ACCESS_KEY_ID && env.S3_SECRET_ACCESS_KEY);
const s3 = bucketReady ? new S3Client({
  region: env.S3_REGION || "auto",
  endpoint: env.S3_ENDPOINT,
  forcePathStyle: false,
  credentials: { accessKeyId: env.S3_ACCESS_KEY_ID!, secretAccessKey: env.S3_SECRET_ACCESS_KEY! }
}) : null;

async function put(key: string, contents: Uint8Array | string, contentType: string) {
  if (!s3) return;
  await s3.send(new PutObjectCommand({ Bucket: BUCKET, Key: key, Body: contents, ContentType: contentType }));
}
async function readJson(key: string): Promise<any | null> {
  if (!s3) return null;
  try {
    const response = await s3.send(new GetObjectCommand({ Bucket: BUCKET, Key: key }));
    if (!response.Body) return null;
    return JSON.parse(await response.Body.transformToString());
  } catch (e: any) {
    if (e?.$metadata?.httpStatusCode === 404 || e?.name === "NotFound" || e?.name === "NoSuchKey") return null;
    throw e;
  }
}
async function storedKeys(prefix: string): Promise<Set<string>> {
  if (!s3) throw Error("bucket unavailable");
  const keys = new Set<string>();
  let cursor: string | undefined;
  do {
    const page = await s3.send(new ListObjectsV2Command({Bucket: BUCKET, Prefix: prefix, ContinuationToken: cursor}));
    for (const obj of page.Contents || []) if (obj.Key && obj.Size) keys.add(obj.Key);
    cursor = page.NextContinuationToken;
  } while (cursor);
  return keys;
}
function safe(s: string): string { return s.replace(/[^A-Za-z0-9._|-]/g, "_"); }
async function comma(path: string, init: RequestInit = {}): Promise<any> {
  const response = await fetch("https://api.comma.ai" + path, {
    ...init,
    headers: { Authorization: "JWT " + jwt, Accept: "application/json", ...(init.headers || {}) },
    signal: AbortSignal.timeout(15000)
  });
  if (!response.ok) throw Error("comma HTTP " + response.status + " for " + path.split("?")[0]);
  return response.json();
}

// Parked-only uploads (Mark, 2026-11-30, after the 19:40 UTC Wi-Fi firmware crash 9 s into four rlog uploads over the
// phone hotspot while driving): ask the comma whether it is driving before requesting any upload, and cancel queued
// uploads while it drives. true = driving, false = parked, null = unknown (offline, timeout, unexpected reply).
async function athenaCall(dongleId: string, method: string, params: any): Promise<any> {
  const response = await fetch("https://athena.comma.ai/" + encodeURIComponent(dongleId), {
    method: "POST",
    headers: { Authorization: "JWT " + jwt, "Content-Type": "application/json" },
    body: JSON.stringify({ id: 0, jsonrpc: "2.0", method, params }),
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw Error("athena HTTP " + response.status);
  const body = await response.json();
  if (body?.error) throw Error("athena " + method + " error");
  return body?.result;
}
export async function deviceDriving(dongleId: string): Promise<boolean | null> {
  try {
    const result = await athenaCall(dongleId, "getMessage", { service: "deviceState", timeout: 3000 });
    const started = result?.deviceState?.started;
    return typeof started === "boolean" ? started : null;
  } catch {
    return null;
  }
}
export async function cancelQueuedUploads(dongleId: string): Promise<number> {
  const queue = await athenaCall(dongleId, "listUploadQueue", {});
  const ids = (Array.isArray(queue) ? queue : []).map((item: any) => item?.id).filter((x: any) => typeof x === "string");
  if (ids.length) await athenaCall(dongleId, "cancelUpload", { upload_id: ids });
  return ids.length;
}


type Job = {name: string, n: number, fn: string};
type Source = {key: string, link: string, full: boolean};

export function parseSource(name: string, link: string) {
  try {
    const u = new URL(link);
    if (u.protocol !== "https:" || !u.hostname.endsWith(".blob.core.windows.net")) return;
    const match = u.pathname.match(/\/(\d+)\/([rq]log(?:\.zst|\.bz2)?)$/);
    if (!match) return;
    return {key: "logs/" + safe(name) + "/" + match[1] + "/" + match[2],
            link, full: match[2].startsWith("r"), n: Number(match[1])};
  } catch { return; }
}

export function acceptedJobs(jobs: Job[], files: any[], reply: any) {
  if (!Array.isArray(reply?.items) || reply.enqueued !== reply.items.length ||
      (reply.failed !== undefined && !Array.isArray(reply.failed))) throw Error("Invalid queue reply");
  const failed = new Set(reply.failed || []);
  const urls = new Set(reply.items.filter((x: any) => x?.id && x?.url).map((x: any) => x.url));
  return jobs.filter((job,i) => !failed.has(job.fn) && urls.has(files[i].url));
}

async function dispatch(id: string, jobs: Job[], status: any) {
  if (!jobs.length) return;
  const paths = jobs.map(j => j.fn);
  const meta = await comma("/v1/" + encodeURIComponent(id) + "/upload_urls/", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({expiry_days: 2, paths}),
  });
  if (!Array.isArray(meta) || meta.length !== paths.length || meta.some(m => !m?.url)) throw Error("Invalid upload metadata");
  const files = paths.map((fn,i) => ({fn, url: meta[i].url, headers: meta[i].headers || {}, allow_cellular: false, priority: 1}));
  // Refresh after the inventory and API calls. Never submit a deferred offline RPC.
  const driving = await deviceDriving(id);
  status.deviceDriving = driving;
  if (driving !== false) {
    status.requestsSkipped = driving ? "driving" : "parked_state_unknown";
    if (driving) status.cancelledWhileDriving = await cancelQueuedUploads(id);
    return;
  }
  const result = await athenaCall(id, "uploadFilesToUrls", {files_data: files});
  const accepted = acceptedJobs(jobs, files, result);
  status.requested += accepted.length;
  status.rejected += jobs.filter(j => result.failed?.includes(j.fn)).length;
  status.unconfirmed += jobs.length - accepted.length - status.rejected;
  for (const name of new Set(accepted.map(j => j.name))) {
    const key = "requests/" + safe(name) + ".json";
    const marker = await readJson(key) || {};
    marker.lastRequested ||= {};
    marker.accepted ||= {};
    for (const j of accepted.filter(j => j.name === name)) {
      marker.lastRequested[j.n] = marker.accepted[j.n] = Date.now();
    }
    await put(key, JSON.stringify(marker), "application/json");
  }
}

async function mirror(src: Source, status: any) {
  const response = await fetch(src.link, {signal: AbortSignal.timeout(45000), redirect: "error"});
  if (!response.ok || Number(response.headers.get("content-length")) > MAX_LOG_BYTES) {
    await response.body?.cancel();
    throw Error("unavailable log");
  }
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (!bytes.length || bytes.length > MAX_LOG_BYTES) throw Error("invalid log size");
  await put(src.key, bytes, "application/octet-stream");
  status.uploaded++;
  if (src.full) status.rlogsStored++;
}

async function main() {
  const status: any = { timestamp: new Date().toISOString(), phase: "starting", uploaded: 0, existing: 0, missing: 0 };
  try {
    if (!bucketReady) { console.log("Storage bucket variables not configured"); return; }
    if (!jwt) {
      status.phase = "needs_comma_jwt";
      await put("status/latest.json", JSON.stringify(status, null, 2), "application/json");
      console.log("Comma authorization not configured. No driving data accessed.");
      return;
    }
    const devices = await comma("/v1/me/devices/");
    if (!Array.isArray(devices)) throw Error("Unexpected devices response");
    const permitted = devices.filter((d: any) => d?.dongle_id && d.is_paired !== false);
    const configuredId = env.COMMA_DONGLE_ID || "";
    const target = configuredId
      ? permitted.find((d: any) => d.dongle_id === configuredId)
      : permitted.length === 1 ? permitted[0] : null;
    if (!target) {
      status.phase = permitted.length === 0 ? "no_devices_on_account" : "select_comma_dongle_id";
      status.deviceCount = permitted.length;
      await put("status/latest.json", JSON.stringify(status, null, 2), "application/json");
      console.log("Device selection required; account-visible device count:", permitted.length);
      return;
    }
    const id = target.dongle_id as string;
    status.device = id.slice(0, 4) + "…" + id.slice(-4);
    const from = Date.now() - LOOKBACK_HOURS * 3600_000;
    const segments = await comma("/v1/devices/" + encodeURIComponent(id) + "/routes_segments?start=" + from + "&end=" + Date.now());
    if (!Array.isArray(segments)) throw Error("Unexpected segments response");
    const recent = new Map<string, number>();
    const routeSegments = new Map<string, Set<number>>();
    for (const x of segments) {
      const name = x?.fullname || x?.canonical_route_name;
      if (typeof name === "string" && name.startsWith(id + "|")) {
        recent.set(name, Math.max(recent.get(name) || 0, Date.parse(x.end_time || x.start_time || "") || Number(x.end_time_utc_millis || 0) || Number(x.create_time || 0) * 1000));
        if (!routeSegments.has(name)) routeSegments.set(name, new Set<number>());
        if (Array.isArray(x.segment_numbers)) {
          for (const n of x.segment_numbers) if (Number.isInteger(n) && n >= 0) routeSegments.get(name)!.add(n);
        } else if (Number.isInteger(x.number) && x.number >= 0) routeSegments.get(name)!.add(x.number);
      }
    }
    const routes = [...recent].sort((a, b) => b[1] - a[1]);
    status.discoveredRoutes = recent.size;
    // Upload requests only with a definite "parked" answer; while driving, also cancel anything still queued.
    const driving = env.RUN_UPLOAD_REQUESTS === "true" ? await deviceDriving(id) : null;
    status.deviceDriving = driving;
    if (driving === true) {
      try { status.cancelledWhileDriving = await cancelQueuedUploads(id); }
      catch { status.cancelErrors = (status.cancelErrors || 0) + 1; }
    }
    Object.assign(status, {requested: 0, rejected: 0, unconfirmed: 0, unavailable: 0, rlogsStored: 0,
      checkedRoutes: 0, routeErrors: 0, missingFull: 0, pendingMirror: 0});
    const jobs: Job[] = [];
    const sources: Source[] = [];
    let inventory: Set<string> | undefined;
    if (driving === false) {
      try {
        const files = await athenaCall(id, "listDataDirectory", {prefix: ""});
        if (!Array.isArray(files)) throw Error("invalid inventory");
        inventory = new Set(files.filter(f => typeof f === "string" && f.endsWith("/rlog.zst")));
        status.localRlogs = inventory.size;
      } catch { status.requestsSkipped = "inventory_unavailable"; status.requestErrors = 1; }
    } else status.requestsSkipped = driving ? "driving" : "parked_state_unknown";
    for (const [routeName] of routes) {
      try {
        const info = await comma("/v1/route/" + encodeURIComponent(routeName) + "/files");
        const logs = Array.isArray(info?.logs) ? info.logs : [];
        const qlogs = Array.isArray(info?.qlogs) ? info.qlogs : [];
        const key = safe(routeName);
        const prefix = "logs/" + key + "/";
        const stored = await storedKeys(prefix);
        const full = new Set<number>();
        for (const path of stored) {
          const match = path.slice(prefix.length).match(/^(\d+)\/rlog(?:\.zst|\.bz2)?$/);
          if (match) full.add(Number(match[1]));
        }
        for (const link of [...logs, ...qlogs]) {
          if (typeof link !== "string") continue;
          const src = parseSource(routeName, link);
          if (!src) continue;
          if (src.full) full.add(src.n);
          if (stored.has(src.key)) status.existing++;
          else sources.push(src);
        }
        const pending = [...(routeSegments.get(routeName) || [])].filter(n => !full.has(n)).sort((a,b) => a-b);
        status.missingFull += pending.length;
        const brief: any = {route: routeName, checkedAt: status.timestamp, rlogLinks: logs.length,
          qlogLinks: qlogs.length, missingFull: pending.length};
        if (inventory && pending.length) {
          const marker = await readJson("requests/" + key + ".json");
          const absent: number[] = [];
          for (const n of pending) {
            const fn = routeName.split("|")[1] + "--" + n + "/rlog.zst";
            if (!inventory.has(fn)) { absent.push(n); continue; }
            if (Date.now() - (marker?.accepted?.[n] || 0) >= 15 * 60000) jobs.push({name: routeName, n, fn});
          }
          status.unavailable += absent.length;
          brief.absentOnDevice = absent;
        }
        await put("routes/" + key + "/manifest.json", JSON.stringify(brief), "application/json");
        status.checkedRoutes++;
      } catch { status.routeErrors++; }
    }
    // First parked poll: newest trip first, oldest surviving segment first within each trip.
    // Keep the device queue bounded even if previous transfers are still pending.
    if (jobs.length) {
      try {
        const queue = await athenaCall(id, "listUploadQueue", {});
        if (!Array.isArray(queue)) throw Error("invalid queue");
        const slots = Math.max(0, 8 - queue.length);
        await dispatch(id, jobs.slice(0, slots), status);
      } catch { status.requestErrors = (status.requestErrors || 0) + 1; }
    }
    // A mirror budget never limits route discovery. Reserve capacity for live qlogs.
    const rlogs = sources.filter(s => s.full);
    const qlogs = sources.filter(s => !s.full);
    const batch = [...rlogs.slice(0,10), ...qlogs, ...rlogs.slice(10)].slice(0, MAX_FILES_PER_RUN);
    status.pendingMirror = sources.length - batch.length;
    for (const src of batch) {
      try { await mirror(src, status); }
      catch { status.missing++; }
    }
    status.phase = status.routeErrors || status.requestErrors || status.missing ? "partial" : "completed";
  } catch (e: any) {
    status.phase = "error";
    status.error = String(e?.message || e).slice(0, 180);
    console.error(status.error);
  }
  if (bucketReady) await put("status/latest.json", JSON.stringify(status, null, 2), "application/json");
  console.log(JSON.stringify({...status, device: undefined, error: undefined}));
}
if (!env.COMMA_LOG_SYNC_TEST) await main();
