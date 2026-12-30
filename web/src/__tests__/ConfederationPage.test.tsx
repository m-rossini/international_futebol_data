import { describe, it, expect, vi, afterEach } from 'vitest';
import ConfederationPage from '@/app/confederation/[name]/page';

describe('ConfederationPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('forwards URL filters to both confederation API calls', async () => {
    const calls: string[] = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      calls.push(url);
      if (url.includes('/matches')) {
        return {
          ok: true,
          json: async () => ({ matches: [], total: 0 }),
        } as Response;
      }
      return {
        ok: true,
        json: async () => ({
          confederation: 'CONMEBOL',
          countries: [],
          teams: [],
          total_matches: 0,
          total_goals: 0,
          unique_teams: 0,
          tournaments: [],
        }),
      } as Response;
    });

    const element = await ConfederationPage({
      params: Promise.resolve({ name: 'CONMEBOL' }),
      searchParams: Promise.resolve({ tournaments: 'FIFA World Cup qualification' }),
    });

    expect(element).toBeTruthy();
    expect(calls).toHaveLength(2);
    for (const url of calls) {
      expect(url).toContain('tournaments=FIFA+World+Cup+qualification');
    }
  });
});
