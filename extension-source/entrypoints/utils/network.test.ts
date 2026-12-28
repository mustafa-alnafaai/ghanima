import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { assertStoreOk, fetchWithRetry, NetworkError, StoreChangedError, StoreRefusedError } from './network';

describe('fetchWithRetry', () => {
  // 0.5 leaves every delay at its base value, so the tests below stay exact.
  beforeEach(() => {
    vi.spyOn(Math, 'random').mockReturnValue(0.5);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  function stubFetch(...outcomes: (number | Error)[]) {
    const mock = vi.fn(async () => {
      const outcome = outcomes.shift();
      if (outcome instanceof Error) throw outcome;
      return new Response('body', { status: outcome });
    });
    vi.stubGlobal('fetch', mock);
    return mock;
  }

  function recordWaits() {
    const waits: number[] = [];
    return { waits, waitFn: async (ms: number) => { waits.push(ms); } };
  }

  // One dropped request, e.g. right after browser start, must not cost the day's Epic check.
  it('retries a request that never got an answer and returns the later success', async () => {
    const fetchMock = stubFetch(new TypeError('Failed to fetch'), 200);
    const { waits, waitFn } = recordWaits();

    const response = await fetchWithRetry('https://example.com', undefined, [10, 20], waitFn);

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(waits).toEqual([10]);
  });

  it('retries a server error or rate limit', async () => {
    stubFetch(503, 429, 200);
    const { waitFn } = recordWaits();

    const response = await fetchWithRetry('https://example.com', undefined, [10, 20], waitFn);

    expect(response.status).toBe(200);
  });

  // A 401 or 404 is the store's real answer (signed out, no giveaway), not a
  // hiccup, and callers rely on seeing it.
  it('returns any other status straight away', async () => {
    const fetchMock = stubFetch(401);
    const { waits, waitFn } = recordWaits();

    const response = await fetchWithRetry('https://example.com', undefined, [10, 20], waitFn);

    expect(response.status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(waits).toEqual([]);
  });

  it('gives up after the last retry with a NetworkError', async () => {
    const fetchMock = stubFetch(new TypeError('Failed to fetch'), new TypeError('Failed to fetch'), new TypeError('Failed to fetch'));
    const { waitFn } = recordWaits();

    await expect(fetchWithRetry('https://example.com', undefined, [10, 20], waitFn)).rejects.toBeInstanceOf(NetworkError);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('returns the last server error once retries run out', async () => {
    stubFetch(503, 503);
    const { waitFn } = recordWaits();

    const response = await fetchWithRetry('https://example.com', undefined, [10], waitFn);

    expect(response.status).toBe(503);
  });

  describe('Retry-After and jitter', () => {
    function stubResponding(...responses: Response[]) {
      const mock = vi.fn(async () => responses.shift() ?? new Response('', { status: 200 }));
      vi.stubGlobal('fetch', mock);
      return mock;
    }

    it('waits the Retry-After seconds a 429 or 503 asks for', async () => {
      stubResponding(new Response('', { status: 429, headers: { 'Retry-After': '7' } }), new Response('ok', { status: 200 }));
      const first = recordWaits();
      await fetchWithRetry('https://example.com', undefined, [10, 20], first.waitFn);
      expect(first.waits).toEqual([7000]);

      stubResponding(new Response('', { status: 503, headers: { 'Retry-After': '2' } }), new Response('ok', { status: 200 }));
      const second = recordWaits();
      await fetchWithRetry('https://example.com', undefined, [10, 20], second.waitFn);
      expect(second.waits).toEqual([2000]);
    });

    it('reads an HTTP-date Retry-After as the wait from now', async () => {
      vi.useFakeTimers({ toFake: ['Date'] });
      vi.setSystemTime(new Date('2026-12-13T18:00:00.000Z'));
      stubResponding(
        new Response('', { status: 503, headers: { 'Retry-After': 'Sun, 13 Dec 2026 18:00:30 GMT' } }),
        new Response('ok', { status: 200 }),
      );
      const { waits, waitFn } = recordWaits();

      await fetchWithRetry('https://example.com', undefined, [10], waitFn);

      expect(waits).toEqual([30_000]);
    });

    it('caps a long Retry-After at two minutes', async () => {
      stubResponding(new Response('', { status: 429, headers: { 'Retry-After': '9999' } }), new Response('ok', { status: 200 }));
      const { waits, waitFn } = recordWaits();

      await fetchWithRetry('https://example.com', undefined, [10], waitFn);

      expect(waits).toEqual([120_000]);
    });

    it('ignores an unreadable Retry-After and falls back to its own delay', async () => {
      stubResponding(new Response('', { status: 429, headers: { 'Retry-After': 'soon' } }), new Response('ok', { status: 200 }));
      const { waits, waitFn } = recordWaits();

      await fetchWithRetry('https://example.com', undefined, [10], waitFn);

      expect(waits).toEqual([10]);
    });

    it('spreads its own waits by ±20 % around the base delay', async () => {
      const random = vi.mocked(Math.random);
      random.mockReturnValue(0);
      stubFetch(503, 200);
      const low = recordWaits();
      await fetchWithRetry('https://example.com', undefined, [10], low.waitFn);
      expect(low.waits).toEqual([8]);

      random.mockReturnValue(0.999999);
      stubFetch(503, 200);
      const high = recordWaits();
      await fetchWithRetry('https://example.com', undefined, [10], high.waitFn);
      expect(high.waits).toEqual([12]);
    });
  });

  describe('when the caller\'s own time limit ends the retries', () => {
    // What AbortSignal.timeout's signal carries in Chrome.
    const timeout = () => new DOMException('signal timed out', 'TimeoutError');

    // Like the real fetch: an aborted signal fails the request at once.
    function stubFetchHonouringSignal(outcome: () => number | Error) {
      const mock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        if (init?.signal?.aborted) throw init.signal.reason;
        const next = outcome();
        if (next instanceof Error) throw next;
        return new Response('body', { status: next });
      });
      vi.stubGlobal('fetch', mock);
      return mock;
    }

    // The time limit runs out during the first retry wait.
    function abortDuringWait(controller: AbortController) {
      return async () => { controller.abort(timeout()); };
    }

    // Prime Gaming's 15 s limit is shorter than the retry waits (2+5+10 s), so a
    // failure that kept repeating would otherwise be reported as the timeout.
    it('reports the failure that kept it retrying, not the timeout', async () => {
      const fetchMock = stubFetchHonouringSignal(() => new TypeError('Failed to fetch'));
      const controller = new AbortController();

      const error = await fetchWithRetry(
          'https://luna.amazon.com/claims/home', { signal: controller.signal }, [10, 20], abortDuringWait(controller)
      ).catch((e: unknown) => e);

      expect(error).toBeInstanceOf(NetworkError);
      expect((error as Error).message).toContain('Failed to fetch');
      expect((error as Error).message).not.toContain('signal timed out');
      // No request is sent once the time limit is gone: it could only fail.
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    it('reports the earlier failure when a retry runs out of time mid-request', async () => {
      const controller = new AbortController();
      const outcomes: (() => Error)[] = [
        () => new TypeError('Failed to fetch'),
        () => { controller.abort(timeout()); return timeout(); },
      ];
      const fetchMock = stubFetchHonouringSignal(() => outcomes.shift()!());

      const error = await fetchWithRetry(
          'https://luna.amazon.com/claims/home', { signal: controller.signal }, [10, 20], async () => {}
      ).catch((e: unknown) => e);

      expect(error).toBeInstanceOf(NetworkError);
      expect((error as Error).message).toBe('Failed to fetch (retried until the time limit)');
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });

    it('names an overloaded store\'s answer', async () => {
      stubFetchHonouringSignal(() => 503);
      const controller = new AbortController();

      const error = await fetchWithRetry(
          'https://luna.amazon.com/claims/home', { signal: controller.signal }, [10, 20], abortDuringWait(controller)
      ).catch((e: unknown) => e);

      expect(error).toBeInstanceOf(NetworkError);
      expect((error as Error).message).toContain('luna.amazon.com/claims/home answered 503');
    });

    // Nothing failed before, so the timeout is the real story.
    it('reports the timeout when the first request ran out of time', async () => {
      const controller = new AbortController();
      stubFetchHonouringSignal(() => {
        controller.abort(timeout());
        return timeout();
      });

      const error = await fetchWithRetry(
          'https://luna.amazon.com/claims/home', { signal: controller.signal }, [10, 20], async () => {}
      ).catch((e: unknown) => e);

      expect(error).toBeInstanceOf(NetworkError);
      expect((error as Error).message).toBe('signal timed out');
    });
  });
});

describe('assertStoreOk', () => {
  it('passes an OK response through', () => {
    const response = new Response('ok', { status: 200 });
    expect(assertStoreOk(response, 'Store')).toBe(response);
  });

  // An overloaded store is not a changed one.
  it('reads a 429 or 5xx left after the retries as the store being unreachable', () => {
    expect(() => assertStoreOk(new Response('', { status: 503 }), 'GOG')).toThrow(NetworkError);
    expect(() => assertStoreOk(new Response('', { status: 429 }), 'GOG')).toThrow(NetworkError);
  });

  // Steam's search page and IndieGala's freebies page answered 403 for a while (#166, #168, Dec 2026):
  // a rate limit or bot check refusing this browser, not a change.
  it('reads a 403 as the store refusing for now, reported like an unreachable one', () => {
    expect(() => assertStoreOk(new Response('', { status: 403 }), 'Steam')).toThrow(NetworkError);
    expect(() => assertStoreOk(new Response('', { status: 403 }), 'Steam')).toThrow(StoreRefusedError);
  });

  // A proxy on the user's side asked for its login (#381 right after browser start, #266): not the store.
  it('reads a 407 as the network, not the store', () => {
    expect(() => assertStoreOk(new Response('', { status: 407 }), "Epic's free-games API")).toThrow(NetworkError);
    expect(() => assertStoreOk(new Response('', { status: 407 }), "Epic's free-games API")).not.toThrow(StoreRefusedError);
  });

  it('reads any other failure status as the store having changed', () => {
    expect(() => assertStoreOk(new Response('', { status: 410 }), 'GOG')).toThrow(StoreChangedError);
  });

  // Only IndieGala's freebies page reads a 404 as down.
  it('reads a 404 as the store having changed', () => {
    expect(() => assertStoreOk(new Response('', { status: 404 }), 'GOG')).toThrow(StoreChangedError);
  });
});
