import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { ShotMapsClient } from '@/app/shot-maps/shot-maps-client';

function mockFetch() {
  globalThis.fetch = vi.fn().mockImplementation((url: string) => {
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

    // Pitch SVG with one titled shot marker per shot
    const svg = screen.getByRole('img', { name: /shot map with 2 shots/i });
    expect(svg).toBeInTheDocument();
    expect(svg.querySelectorAll('circle title')).toHaveLength(2);
  });

  it('shows the no-data notice when there are no events', async () => {
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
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
