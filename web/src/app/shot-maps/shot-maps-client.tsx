'use client';

import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { FilterBar } from '@/components/shared/FilterBar';
import { logApiCall } from '@/lib/observability';
import type { ShotMapsEventsResponse, ShotMapsShot, ShotMapsShotsResponse } from '@/lib/types';

const API = '/api/proxy';

// StatsBomb/Shot Maps pitch is 120 x 80, attacking towards x = 120.
const PITCH_W = 120;
const PITCH_H = 80;

function buildQs(params: URLSearchParams): string {
  const q = new URLSearchParams();
  for (const key of ['teams', 'tournaments', 'countries', 'date_from', 'date_to']) {
    const v = params.get(key);
    if (v) q.set(key, v);
  }
  return q.toString();
}

interface Aggregate {
  totalShots: number;
  totalXg: number;
  goals: number;
  avgXg: number;
  conversion: number;
}

export function ShotMapsClient() {
  const sp = useSearchParams();
  const qs = useMemo(() => buildQs(sp), [sp]);
  const [coverage, setCoverage] = useState<ShotMapsEventsResponse | null>(null);
  const [shots, setShots] = useState<ShotMapsShot[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      const t0 = performance.now();
      try {
        const [eventsRes, shotsRes] = await Promise.all([
          fetch(`${API}/shot-maps/events`),
          fetch(`${API}/shot-maps/shots${qs ? `?${qs}` : ''}`),
        ]);
        logApiCall('/shot-maps/events', performance.now() - t0, eventsRes.status);
        if (!eventsRes.ok) throw new Error(`HTTP ${eventsRes.status}`);
        const cov: ShotMapsEventsResponse = await eventsRes.json();
        let allShots: ShotMapsShot[] = [];
        if (shotsRes.ok) {
          const data: ShotMapsShotsResponse = await shotsRes.json();
          allShots = data.shots ?? [];
        }
        if (!cancelled) {
          setCoverage(cov);
          setShots(allShots);
          setError(null);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load Shot Maps data');
          setLoading(false);
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [qs]);

  const stats: Aggregate = useMemo(() => {
    const totalShots = shots.length;
    const totalXg = shots.reduce((sum, s) => sum + (s.xg ?? 0), 0);
    const goals = shots.filter((s) => s.outcome === 'Goal').length;
    return {
      totalShots,
      totalXg,
      goals,
      avgXg: totalShots ? totalXg / totalShots : 0,
      conversion: totalShots ? (goals / totalShots) * 100 : 0,
    };
  }, [shots]);

  return (
    <div className="p-4 md:p-8">
      <div className="flex items-center gap-2 mb-4">
        <h1 className="text-2xl font-bold text-gray-800">Shot Maps</h1>
      </div>

      <FilterBar injectDefaults={false} />

      {loading ? (
        <p className="text-sm text-gray-400 mt-4">Loading...</p>
      ) : error ? (
        <p className="text-sm text-red-500 mt-4">Error: {error}</p>
      ) : (
        <ShotMapsContent coverage={coverage!} shots={shots} stats={stats} />
      )}
    </div>
  );
}

function ShotMapsContent({
  coverage: c,
  shots,
  stats,
}: {
  coverage: ShotMapsEventsResponse;
  shots: ShotMapsShot[];
  stats: Aggregate;
}) {
  const [showGoals, setShowGoals] = useState(true);
  const [showAttempts, setShowAttempts] = useState(true);
  const visibleShots = shots.filter((s) => (s.outcome === 'Goal' ? showGoals : showAttempts));

  return (
    <>
      <div className="mb-6">
        <p className="text-sm text-gray-500">
          Event data from{' '}
          <a
            href="https://github.com/shot-maps/open-data"
            className="text-blue-600 hover:underline"
            target="_blank"
            rel="noreferrer"
          >
            Shot Maps Open Data
          </a>{' '}
          (Shot Maps Public Data User Agreement — non-commercial, attribution).
        </p>
      </div>

      {c.matches_with_events === 0 ? (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 mb-6">
          <h2 className="text-lg font-semibold text-amber-900 mb-2">
            No Shot Maps event data available
          </h2>
          <p className="text-sm text-amber-800">
            Place normalized Shot Maps event files (Parquet or JSONL) in{' '}
            <code className="text-amber-800">data/events/</code> to enable shot maps and xG
            features.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-xs text-gray-400">Total shots</p>
              <p className="text-2xl font-bold text-gray-800">
                {stats.totalShots.toLocaleString()}
              </p>
            </div>
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-xs text-gray-400">Total xG</p>
              <p className="text-2xl font-bold text-gray-800">{stats.totalXg.toFixed(1)}</p>
            </div>
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-xs text-gray-400">Goals</p>
              <p className="text-2xl font-bold text-gray-800">{stats.goals.toLocaleString()}</p>
            </div>
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-xs text-gray-400">Avg xG / shot</p>
              <p className="text-2xl font-bold text-gray-800">{stats.avgXg.toFixed(3)}</p>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-gray-200 p-4 mb-6">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-lg font-semibold text-gray-800">Shot map</h2>
              <div className="flex items-center gap-3 text-xs text-gray-500">
                <label className="flex items-center gap-1 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={showGoals}
                    onChange={(e) => setShowGoals(e.target.checked)}
                  />
                  <span className="inline-block w-2.5 h-2.5 rounded-full bg-emerald-500" />
                  Goal
                </label>
                <label className="flex items-center gap-1 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={showAttempts}
                    onChange={(e) => setShowAttempts(e.target.checked)}
                  />
                  <span className="inline-block w-2.5 h-2.5 rounded-full bg-slate-400" />
                  No goal
                </label>
              </div>
            </div>
            <p className="text-sm text-gray-500 mb-4">
              Shots from the Shot Maps Open Data files. Circle size scales with xG and colour marks
              goals. Attacking towards the right goal.
            </p>
            <ShotMapPitch shots={visibleShots} />
          </div>
        </>
      )}
    </>
  );
}

function ShotMapPitch({ shots }: { shots: ShotMapsShot[] }) {
  const valid = shots.filter(
    (s): s is ShotMapsShot & { x: number; y: number } => s.x != null && s.y != null,
  );
  const maxXg = valid.reduce((m, s) => Math.max(m, s.xg ?? 0), 0) || 1;

  return (
    <svg
      viewBox={`-4 -8 ${PITCH_W + 8} ${PITCH_H + 16}`}
      className="w-full h-auto"
      role="img"
      aria-label={`Shot map with ${valid.length} shots`}
    >
      <defs>
        <marker
          id="goal-direction-arrow"
          viewBox="0 0 10 10"
          refX="9"
          refY="5"
          markerWidth="5"
          markerHeight="5"
          orient="auto-start-reverse"
        >
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#166534" />
        </marker>
      </defs>
      <g aria-label="Attacking direction: left to right">
        <text
          x={PITCH_W - 22}
          y="-3.2"
          textAnchor="end"
          fontSize="3.5"
          fontWeight="600"
          fill="#166534"
        >
          Attacking direction
        </text>
        <line
          x1={PITCH_W - 19}
          y1="-4.2"
          x2={PITCH_W - 4}
          y2="-4.2"
          stroke="#166534"
          strokeWidth="0.8"
          markerEnd="url(#goal-direction-arrow)"
          data-testid="goal-direction-arrow"
        />
      </g>
      <rect x="0" y="0" width={PITCH_W} height={PITCH_H} fill="#f0fdf4" stroke="#16a34a" />
      {/* halfway line + centre circle */}
      <line x1={PITCH_W / 2} y1="0" x2={PITCH_W / 2} y2={PITCH_H} stroke="#16a34a" />
      <circle cx={PITCH_W / 2} cy={PITCH_H / 2} r="9.15" fill="none" stroke="#16a34a" />
      <circle cx={PITCH_W / 2} cy={PITCH_H / 2} r="0.5" fill="#16a34a" />
      {/* left penalty + six-yard boxes */}
      <rect x="0" y="14" width="18" height="52" fill="none" stroke="#16a34a" />
      <rect x="0" y="24" width="6" height="32" fill="none" stroke="#16a34a" />
      {/* right penalty + six-yard boxes */}
      <rect x={PITCH_W - 18} y="14" width="18" height="52" fill="none" stroke="#16a34a" />
      <rect x={PITCH_W - 6} y="24" width="6" height="32" fill="none" stroke="#16a34a" />
      {/* goals */}
      <rect x="-2" y="36" width="2" height="8" fill="none" stroke="#16a34a" />
      <rect x={PITCH_W} y="36" width="2" height="8" fill="none" stroke="#16a34a" />
      {valid.map((s, i) => {
        const isGoal = s.outcome === 'Goal';
        const radius = 0.8 + ((s.xg ?? 0) / maxXg) * 3.2;
        return (
          <circle
            key={`${s.match_id ?? ''}-${i}`}
            cx={s.x}
            cy={s.y}
            r={radius}
            fill={isGoal ? '#10b981' : '#94a3b8'}
            fillOpacity={0.55}
            stroke={isGoal ? '#047857' : '#64748b'}
            strokeWidth={0.25}
          >
            <title>
              {`${s.player_name ?? 'Unknown'} (${s.team ?? '—'})`}
              {s.minute != null ? ` ${s.minute}'` : ''}
              {s.xg != null ? ` · xG ${s.xg.toFixed(2)}` : ''}
              {s.outcome ? ` · ${s.outcome}` : ''}
            </title>
          </circle>
        );
      })}
    </svg>
  );
}
