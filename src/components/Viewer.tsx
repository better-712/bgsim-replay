// Watch a recorded eight-player game from any seat. Engine side: engine/viewer.py (/api/viewer/*).
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useStore } from '../store';
import { saveCombatScale, savedCombatScale } from '../lib/pace';
import type { StateResponse, Minion, CardRef } from '../types';
import { MinionCard, HeroPortrait } from './Cards';

type Place = { seat: number; name?: string | null; place: number | null };
type GameRow = { file: string; title: string; mtime?: number; races?: string[]; turns?: number; note?: string; places?: Place[]; error?: string };
type VInfo = { file: string; i: number; n: number; seat: number; turn: number; over: boolean; names: Record<string, string>; races?: string[];
  placements?: number[]; alive?: boolean[]; outTurn?: (number | null)[]; note?: string };

const TRIBE_ZH: Record<string, string> = { BEAST: '野兽', DEMON: '恶魔', DRAGON: '龙', ELEMENTAL: '元素', MECHANICAL: '机械', MURLOC: '鱼人',
  PIRATE: '海盗', QUILBOAR: '野猪人', UNDEAD: '亡灵', ABERRATION: '畸变怪', NAGA: '纳迦' };
const racesZh = (l?: string[]) => (l ?? []).map((x) => TRIBE_ZH[x.toUpperCase()] || x).join(' + ');

let VINFO: VInfo | null = null;
const listeners = new Set<() => void>();
const setInfo = (v: VInfo | null) => { VINFO = v; listeners.forEach((f) => f()); };
function useInfo() {
  const [, force] = useState(0);
  useEffect(() => { const f = () => force((x) => x + 1); listeners.add(f); return () => { listeners.delete(f); }; }, []);
  return VINFO;
}

async function post(path: string, body: unknown): Promise<StateResponse & { viewer: VInfo }> {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || String(r.status));
  return j;
}

type FinalSeat = { seat: number; place: number | null; name?: string | null; hero: CardRef | null; tier?: number; health: number; outTurn: number | null;
  alive: boolean; board: Minion[] };

/** Final lineups of one game, all 8 seats by placement, without opening it. */
function FinalLineups({ file }: { file: string }) {
  const [d, setD] = useState<{ seats?: FinalSeat[]; turns?: number; error?: string } | null>(null);
  useEffect(() => {
    fetch('/api/viewer/final?file=' + encodeURIComponent(file)).then((r) => r.json()).then(setD).catch((e) => setD({ error: String(e) }));
  }, [file]);
  if (!d) return <div style={{ padding: 8 }}>读取终局阵容…（要把整局重放一遍，几秒钟）</div>;
  if (d.error) return <div style={{ color: '#e88', padding: 8 }}>{d.error}</div>;
  return (
    <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
      {(d.seats ?? []).map((s) => (
        <div key={s.seat} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '4px 8px', borderRadius: 6,
          background: s.alive ? 'rgba(80,60,20,.35)' : 'rgba(40,40,40,.45)', border: '1px solid #4a3c26' }}>
          <div style={{ width: 230, flex: '0 0 230px', display: 'flex', alignItems: 'center', gap: 8 }}>
            <HeroPortrait hero={s.hero} size={56} showNumbers={false} />
            <div style={{ lineHeight: 1.45 }}>
              <div style={{ fontWeight: 700, color: s.place === 1 ? '#f0c060' : '#e8d9b0' }}>第{s.place}名 · 座位{s.seat + 1}</div>
              {s.name && <div style={{ fontSize: 13, fontWeight: 700, color: '#9fd0ff' }}>{s.name}</div>}
              <div style={{ fontSize: 13 }}>{s.hero?.nameZh ?? s.hero?.name ?? '—'}</div>
              <div style={{ fontSize: 13 }}>{s.tier ?? '?'} 本 · 血 {s.health}</div>
              <div style={{ fontSize: 13, color: s.alive ? '#f0c060' : '#e88' }}>{s.alive ? (s.place === 1 ? '冠军' : '存活') : `第${s.outTurn ?? '?'}回合出局`}</div>
            </div>
          </div>
          <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', alignItems: 'center' }}>
            {s.board.length === 0 && <span style={{ opacity: 0.6 }}>（空场）</span>}
            {s.board.map((m, i) => <MinionCard key={(m.eid ?? i) + '-' + i} card={m} scale={0.55} interactive={false} />)}
          </div>
        </div>
      ))}
      <div style={{ fontSize: 12, opacity: 0.6 }}>每个座位显示它最后一次战斗用的阵容（出局的座位 = 出局时的阵容；冠军 = 最终阵容）。</div>
    </div>
  );
}

/** List of recordings (shown while no recording is open). */
export function ViewerPicker() {
  const [rows, setRows] = useState<GameRow[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const absorb = useStore((s) => s.viewerAbsorb);
  const [fin, setFin] = useState<Record<string, boolean>>({});
  useEffect(() => {
    fetch('/api/viewer/list').then((r) => r.json()).then((j) => setRows(j.games ?? [])).catch(() => setErr('引擎没有录像接口（需要重启引擎）'));
  }, []);
  const open = async (file: string, seat: number) => {
    try { const res = await post('/api/viewer/open', { file, seat }); setInfo(res.viewer); absorb(res); } catch (e) { setErr(String(e)); }
  };
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'auto', padding: '40px 60px', color: '#e8d9b0', background: 'rgba(10,8,6,.92)' }}>
      <div style={{ fontSize: 28, letterSpacing: 4, marginBottom: 6 }}>录像观战</div>
      <div style={{ opacity: 0.75, marginBottom: 18 }}>八个座位的完整对局，最新录制的在最上面。点一个座位，从那个座位开始看；看的过程中随时可以切换座位。</div>
      {err && <div style={{ color: '#e88' }}>{err}</div>}
      {!rows && !err && <div>读取中…</div>}
      {rows?.map((g) => (
        <div key={g.file} style={{ border: '1px solid #5a4a30', borderRadius: 8, padding: '10px 14px', marginBottom: 10 }}>
          <div style={{ marginBottom: 6 }}>
            {g.mtime ? <span style={{ opacity: 0.6, marginRight: 8 }}>{new Date(g.mtime * 1000).toLocaleString('zh-CN', { hour12: false })}</span> : null}
            <b>{g.title}</b> · {racesZh(g.races) || '—'} · {g.turns ? `${g.turns} 回合` : ''} {g.note ? `· ${g.note}` : ''}
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {(g.places ?? []).slice().sort((a, b) => (a.place ?? 9) - (b.place ?? 9)).map((p) => (
              <button key={p.seat} className="btn" onClick={() => void open(g.file, p.seat)} title={`从座位 ${p.seat + 1} 看`}>
                第{p.place ?? '?'}名 · 座位{p.seat + 1}{p.name ? ` · ${p.name}` : ''}
              </button>
            ))}
            <button className="btn btn-gold" onClick={() => setFin((x) => ({ ...x, [g.file]: !x[g.file] }))} title="不用打开录像，直接看 8 个座位的终局阵容">
              {fin[g.file] ? '收起终局阵容' : '终局阵容'}
            </button>
          </div>
          {fin[g.file] && <FinalLineups file={g.file} />}
        </div>
      ))}
    </div>
  );
}

const SPEEDS = [150, 300, 600, 1000, 1500, 2500, 4000, 6000];

/** Transport bar over the table: play / pause / step / speed / seat switch. */
export function ViewerBar() {
  const info = useInfo();
  const absorb = useStore((s) => s.viewerAbsorb);
  const combat = useStore((s) => s.combat);
  const [scale, setScale] = useState<number>(savedCombatScale);
  const [playing, setPlaying] = useState(false);
  const [ms, setMs] = useState<number>(() => Number(localStorage.getItem('bgsim.viewer.ms') || 1000));
  const [err, setErr] = useState<string | null>(null);
  const busy = useRef(false);
  const step = useCallback(async () => {
    if (busy.current || !VINFO || VINFO.over) return;
    busy.current = true;
    try { const res = await post('/api/viewer/step', {}); setInfo(res.viewer); absorb(res); setErr(null); }
    catch (e) { setErr(String(e)); setPlaying(false); }
    finally { busy.current = false; }
  }, [absorb]);
  useEffect(() => {
    if (!playing || combat || !info || info.over) return;
    const t = window.setTimeout(() => void step(), ms);
    return () => window.clearTimeout(t);
  }, [playing, combat, info, ms, step]);
  if (!info) return null;
  const seatTo = async (seat: number) => {
    if (combat) return;
    try { const res = await post('/api/viewer/seat', { seat }); setInfo(res.viewer); absorb(res); } catch (e) { setErr(String(e)); }
  };
  const close = async () => {
    setPlaying(false); setInfo(null);
    try { await post('/api/viewer/close', {}); } catch { /* ignore */ }
    useStore.getState().enterViewer();
  };
  const pl = info.placements ?? [];
  const dead = (s: number) => Boolean(info.alive && !info.alive[s]);
  const outTxt = (s: number) => `第${info.outTurn?.[s] ?? '?'}回合出局`;
  return (
    <div style={{ position: 'absolute', left: 0, right: 0, top: 0, zIndex: 50, display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center',
      padding: '6px 10px', background: 'rgba(12,9,6,.88)', color: '#e8d9b0', fontSize: 14, borderBottom: '1px solid #5a4a30' }}>
      <b>录像</b>
      <span>{racesZh(info.races)}</span>
      <span>第 {info.turn} 回合 · {info.i}/{info.n} 步{info.over ? ' · 结束' : ''}</span>
      <button className="btn" onClick={() => setPlaying((p) => !p)} disabled={info.over}>{playing ? '暂停' : '播放'}</button>
      <button className="btn" onClick={() => void step()} disabled={playing || info.over || Boolean(combat)}>单步</button>
      <label title="每一步之间的时间（只算当前座位的动作）">
        速度{' '}
        <input type="range" min={0} max={SPEEDS.length - 1} value={Math.max(0, SPEEDS.indexOf(ms))}
          onChange={(e) => { const v = SPEEDS[Number(e.target.value)]; setMs(v); localStorage.setItem('bgsim.viewer.ms', String(v)); }} />{' '}
        {(ms / 1000).toFixed(ms < 1000 ? 2 : 1)} 秒/步
      </label>
      <label title="战斗回放放慢倍数">
        战斗{' '}
        <select value={scale} onChange={(e) => { const v = Number(e.target.value); setScale(v); saveCombatScale(v); }}>
          {[1, 1.5, 2, 3, 4].map((c) => <option key={c} value={c}>{c === 1 ? '原速' : `慢${c}×`}</option>)}
        </select>
      </label>
      <span style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
        {Array.from({ length: 8 }, (_, s) => (
          <button key={s} className={'btn' + (s === info.seat ? ' btn-gold' : '')} disabled={Boolean(combat)} onClick={() => void seatTo(s)}
            title={`看座位 ${s + 1}（最终第 ${pl[s] ?? '?'} 名）`} style={{ opacity: dead(s) ? 0.4 : 1, filter: dead(s) ? 'grayscale(1)' : undefined, padding: '2px 8px' }}>
            {s + 1} {info.names[String(s)] ? ` · ${info.names[String(s)]}` : ''}{dead(s) ? ` ${outTxt(s)} · 第${pl[s]}名` : info.over ? ` 第${pl[s]}` : ''}
          </button>
        ))}
      </span>
      <button className="btn" onClick={() => void close()}>换一局</button>
      {err && <span style={{ color: '#e88' }}>{err}</span>}
      {info.note && <div style={{ flexBasis: '100%', fontSize: 13, color: '#cbb98a' }}>{info.note}</div>}
      {dead(info.seat) && (
        <span style={{ background: '#8a1c1c', color: '#fff', padding: '2px 8px', borderRadius: 4, fontWeight: 700 }}>
          座位 {info.seat + 1} 已出局（第{info.outTurn?.[info.seat] ?? '?'}回合）· 第{pl[info.seat] ?? '?'}名 · 下面是它出局时的阵容
        </span>
      )}
    </div>
  );
}
