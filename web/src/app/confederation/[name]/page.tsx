import { Metadata } from 'next';
import { ConfederationClient } from './confederation-client';
import type { ConfederationDetail, MatchItem } from '@/lib/types';

export const metadata: Metadata = {
  title: 'Confederation',
};

const FILTER_KEYS = ['teams', 'tournaments', 'countries', 'date_from', 'date_to'] as const;

function buildFilterQuery(searchParams: Record<string, string | string[] | undefined>): string {
  const q = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    const value = searchParams[key];
    if (typeof value === 'string' && value) q.set(key, value);
    else if (Array.isArray(value)) {
      for (const v of value) {
        if (v) q.append(key, v);
      }
    }
  }
  const qs = q.toString();
  return qs ? `?${qs}` : '';
}

async function fetchConfederation(
  name: string,
  searchParams: Record<string, string | string[] | undefined>,
): Promise<{
  detail: ConfederationDetail | null;
  matches: MatchItem[];
  error: string | null;
}> {
  const base = `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:7531'}/confederation/${encodeURIComponent(name)}`;
  const query = buildFilterQuery(searchParams);
  const [dRes, mRes] = await Promise.all([
    fetch(`${base}${query}`, {
      headers: { Accept: 'application/json' },
    }),
    fetch(`${base}/matches${query}`, {
      headers: { Accept: 'application/json' },
    }),
  ]);

  if (!dRes.ok || !mRes.ok) {
    throw new Error(`HTTP ${dRes.status}/${mRes.status}`);
  }

  const detail: ConfederationDetail = await dRes.json();
  const mData = await mRes.json();

  // Unknown confederation → API returns {error: true, ...} with HTTP 200
  if ((detail as ConfederationDetail & { error?: boolean }).error) {
    return {
      detail: null,
      matches: [],
      error: ((detail as ConfederationDetail & { message?: string }).message ??
        'Unknown confederation') as string,
    };
  }

  return {
    detail,
    matches: mData.matches || [],
    error: null,
  };
}

export default async function ConfederationPage({
  params,
  searchParams,
}: {
  params: Promise<{ name: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { name } = await params;
  const filters = await searchParams;
  const { detail, matches, error } = await fetchConfederation(name, filters);

  return <ConfederationClient name={name} detail={detail} matches={matches} error={error} />;
}
