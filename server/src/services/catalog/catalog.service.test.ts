import { describe, expect, it, vi } from 'vitest';

// The catalog definitions need only these enum values; avoid importing the
// complete stream schema when testing catalog identity independently.
vi.mock('@/schemas/stream.schema', () => ({
  StreamType: { MOVIE: 'movie', TV_SHOW: 'series' },
}));

import { CatalogService } from './catalog.service';

function fixture({ unavailable = false, series = false } = {}) {
  const item = {
    imdbId: 'tt0114709',
    type: series ? 'series' : 'movie',
    fallbackTitle: 'Toy Story',
    releaseName: 'Toy.Story.1080p',
    seeders: 1,
  };
  const getMetadataByImdbId = vi.fn(async () => {
    if (unavailable) throw new Error('offline');
    return {
      meta: {
        imdb_id: item.imdbId,
        name: item.fallbackTitle,
        videos: series ? [{ id: 'tt0114709:1:1', title: 'Episode 1' }] : undefined,
      },
    };
  });
  const service = new CatalogService(
    { getCatalogItems: vi.fn(async () => [item]) } as never,
    { getMetadataByImdbId } as never,
  );
  return { service, getMetadataByImdbId };
}

describe('shared playback identity', () => {
  it.each(['ncore-search-movies', 'ncore-recent-hu-1080p', 'ncore-recent-hu-4k'])(
    'uses the same movie ID in %s, regardless of release quality',
    async (catalogId) => {
      const { service } = fixture();
      const result = await service.getCatalogMetas({ type: 'movie', catalogId });
      expect(result.metas[0].id).toBe('tt0114709');
    },
  );

  it('retains the shared ID when Cinemeta is unavailable', async () => {
    const { service } = fixture({ unavailable: true });
    const result = await service.getCatalogMetas({
      type: 'movie',
      catalogId: 'ncore-search-movies',
    });
    expect(result.metas[0]).toMatchObject({ id: 'tt0114709', name: 'Toy Story' });
  });

  it('uses shared episode IDs in series catalogs', async () => {
    const { service } = fixture({ series: true });
    const result = await service.getCatalogMetas({
      type: 'series',
      catalogId: 'ncore-search-series',
    });
    expect(result.metas[0].id).toBe('tt0114709');
    expect(result.metas[0].videos?.[0].id).toBe('tt0114709:1:1');
  });

  it.each(['tt0114709', 'ncore-tt0114709'])(
    'keeps bookmarks and saved library identity for %s',
    async (id) => {
      const { service, getMetadataByImdbId } = fixture({ series: true });
      const { meta } = await service.getMeta({ type: 'series', imdbId: `${id}.json` });
      expect(meta?.id).toBe(id);
      expect(meta?.videos?.[0].id).toBe(`${id}:1:1`);
      expect(getMetadataByImdbId).toHaveBeenCalledWith('series', 'tt0114709');
    },
  );

  it.each(['garbage', 'ncore-ncore-tt0114709', 'tt0114709:1:1'])(
    'rejects malformed meta IDs without fetching %s',
    async (imdbId) => {
      const { service, getMetadataByImdbId } = fixture();
      expect(await service.getMeta({ type: 'movie', imdbId })).toEqual({ meta: null });
      expect(getMetadataByImdbId).not.toHaveBeenCalled();
    },
  );
});
