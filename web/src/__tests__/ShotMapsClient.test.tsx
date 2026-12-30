import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { ShotMapsClient } from '@/app/shot-maps/shot-maps-client';

let mockSearchParams = new URLSearchParams('');

vi.mock('next/navigation', () => ({
  useSearchParams: () => mockSearchParams,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => '/shot-maps',
}));

const mockFilterOptions = { teams: [], tournaments: [], countries: [], confederations: [] };

function mockFetch() {
  globalThis.fetch = vi.fn().mockImplementation((url: string) => {
    if (url.includes('/filters')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(mockFilterOptions),
      });
    }
    if (url.includes('/shot-maps/events')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ matches_with_events: 1, total_events: 10, shots: 2 }),
      });
    }
    if (url.includes('/shot-maps/shots')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            match_id: 'all',
            total_shots: 2,
            shots: [
              {
                match_id: 'm1',
                player_name: 'Messi',
                team: 'Argentina',
                minute: 45,
                x: 100,
                y: 40,
                xg: 0.5,
                body_part: 'Left foot',
                outcome: 'Goal',
              },
              {
                match_id: 'm1',
                player_name: 'Mbappe',
                team: 'France',
                minute: 80,
                x: 105,
                y: 30,
                xg: 0.25,
                body_part: 'Right foot',
                outcome: 'Saved',
              },
            ],
          }),
      });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) });
  });
}

describe('ShotMapsClient', () => {
  beforeEach(() => {
    mockSearchParams = new URLSearchParams('');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders aggregate sums and the shot map pitch', async () => {
    mockFetch();
    render(<ShotMapsClient />);

    await waitFor(() => {
      expect(screen.getByText('Shot map')).toBeInTheDocument();
    });

    // Aggregate sums
    expect(screen.getByText('Total shots')).toBeInTheDocument();
    expect(screen.getByText('Total xG')).toBeInTheDocument();
    expect(screen.getByText('0.8')).toBeInTheDocument(); // 0.5 + 0.25 rounded to 1 decimal
    expect(screen.getByText('Avg xG / shot')).toBeInTheDocument();

    // Pitch SVG with one titled shot marker per shot and a goal direction arrow
    const svg = screen.getByRole('img', { name: /shot map with 2 shots/i });
    expect(svg).toBeInTheDocument();
    expect(svg.querySelectorAll('circle title')).toHaveLength(2);
    expect(screen.getByText('Attacking direction')).toBeInTheDocument();
    expect(screen.getByTestId('goal-direction-arrow')).toHaveAttribute(
      'marker-end',
      'url(#goal-direction-arrow)',
    );
  });

  it('toggles goals and attempts on the shot map', async () => {
    mockFetch();
    render(<ShotMapsClient />);

    await waitFor(() => {
      expect(screen.getByText('Shot map')).toBeInTheDocument();
    });

    const goalToggle = screen.getByRole('checkbox', { name: 'Goal' });
    const attemptToggle = screen.getByRole('checkbox', { name: 'No goal' });
    expect(goalToggle).toBeChecked();
    expect(attemptToggle).toBeChecked();

    fireEvent.click(goalToggle);
    expect(
      screen.getByRole('img', { name: /shot map with 1 shots/i }).querySelectorAll('circle title'),
    ).toHaveLength(1);

    fireEvent.click(attemptToggle);
    expect(
      screen.getByRole('img', { name: /shot map with 0 shots/i }).querySelectorAll('circle title'),
    ).toHaveLength(0);
  });

  it('forwards URL filters to the shots request', async () => {
    mockSearchParams = new URLSearchParams(
      'teams=Brazil&tournaments=FIFA+World+Cup&countries=Qatar&date_from=2022-01-01',
    );
    mockFetch();
    render(<ShotMapsClient />);

    await waitFor(() => {
      expect(screen.getByText('Shot map')).toBeInTheDocument();
    });

    const shotsCall = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls
      .map((args) => String(args[0]))
      .find((url) => url.includes('/shot-maps/shots'));
    expect(shotsCall).toBeDefined();
    const parsed = new URL(shotsCall!, 'http://localhost');
    expect(parsed.searchParams.get('teams')).toBe('Brazil');
    expect(parsed.searchParams.get('tournaments')).toBe('FIFA World Cup');
    expect(parsed.searchParams.get('countries')).toBe('Qatar');
    expect(parsed.searchParams.get('date_from')).toBe('2022-01-01');
  });

  it('shows the no-data notice when there are no events', async () => {
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/filters')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve(mockFilterOptions),
        });
      }
      if (url.includes('/shot-maps/events')) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ matches_with_events: 0, total_events: 0, shots: 0 }),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ match_id: 'all', total_shots: 0, shots: [] }),
      });
    });

    render(<ShotMapsClient />);
    await waitFor(() => {
      expect(screen.getByText('No Shot Maps event data available')).toBeInTheDocument();
    });
  });
});
