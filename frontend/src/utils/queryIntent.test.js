/**
 * Tests for src/utils/queryIntent.js
 *
 * Coverage:
 * - detectQueryIntent: null/empty/too-short input → GENERIC
 *   phrase matches for each intent type
 *   keyword-only matches for each intent type
 *   tie / no match → GENERIC
 * - getLoadingMessages: returns array for known intents, falls back to GENERIC
 */
import { describe, expect, it } from 'vitest';
import {
  INTENT_TYPES,
  LOADING_MESSAGES,
  detectQueryIntent,
  getLoadingMessages,
} from './queryIntent.js';

// ---------------------------------------------------------------------------
// detectQueryIntent – guard clauses
// ---------------------------------------------------------------------------

describe('detectQueryIntent – input guards', () => {
  it('returns GENERIC for null', () => {
    expect(detectQueryIntent(null)).toBe(INTENT_TYPES.GENERIC);
  });

  it('returns GENERIC for undefined', () => {
    expect(detectQueryIntent(undefined)).toBe(INTENT_TYPES.GENERIC);
  });

  it('returns GENERIC for empty string', () => {
    expect(detectQueryIntent('')).toBe(INTENT_TYPES.GENERIC);
  });

  it('returns GENERIC for a 2-character string', () => {
    expect(detectQueryIntent('ab')).toBe(INTENT_TYPES.GENERIC);
  });

  it('returns GENERIC for a non-string value', () => {
    expect(detectQueryIntent(42)).toBe(INTENT_TYPES.GENERIC);
  });

  it('returns GENERIC when no pattern matches', () => {
    expect(detectQueryIntent('zzz')).toBe(INTENT_TYPES.GENERIC);
  });
});

// ---------------------------------------------------------------------------
// detectQueryIntent – phrase-level matches
// ---------------------------------------------------------------------------

describe('detectQueryIntent – phrase matches', () => {
  it('detects PERFORMANCE_TOP for "top agents"', () => {
    expect(detectQueryIntent('show me top agents')).toBe(INTENT_TYPES.PERFORMANCE_TOP);
  });

  it('detects PERFORMANCE_TOP for "best performers"', () => {
    expect(detectQueryIntent('who are the best performers?')).toBe(INTENT_TYPES.PERFORMANCE_TOP);
  });

  it('detects PERFORMANCE_LOW for "lowest performing"', () => {
    expect(detectQueryIntent('show me the lowest performing regions')).toBe(INTENT_TYPES.PERFORMANCE_LOW);
  });

  it('detects PERFORMANCE_LOW for "bottom performers"', () => {
    expect(detectQueryIntent('bottom performers this month')).toBe(INTENT_TYPES.PERFORMANCE_LOW);
  });

  it('detects REGIONAL for "by region"', () => {
    expect(detectQueryIntent('collection by region')).toBe(INTENT_TYPES.REGIONAL);
  });

  it('detects REGIONAL for "state wise"', () => {
    expect(detectQueryIntent('state wise performance')).toBe(INTENT_TYPES.REGIONAL);
  });

  it('detects CONVERSION for "conversion rate"', () => {
    expect(detectQueryIntent('what is the conversion rate?')).toBe(INTENT_TYPES.CONVERSION);
  });

  it('detects BUCKET_ANALYSIS for "by bucket"', () => {
    expect(detectQueryIntent('breakdown by bucket')).toBe(INTENT_TYPES.BUCKET_ANALYSIS);
  });

  it('detects BUCKET_ANALYSIS for "dpd bucket"', () => {
    expect(detectQueryIntent('show dpd bucket distribution')).toBe(INTENT_TYPES.BUCKET_ANALYSIS);
  });

  it('detects AGENT_ANALYSIS for "agent performance"', () => {
    expect(detectQueryIntent('show agent performance')).toBe(INTENT_TYPES.AGENT_ANALYSIS);
  });

  it('detects TREND_ANALYSIS for "over time"', () => {
    expect(detectQueryIntent('show collection over time')).toBe(INTENT_TYPES.TREND_ANALYSIS);
  });

  it('detects TREND_ANALYSIS for "monthly trend"', () => {
    expect(detectQueryIntent('monthly trend analysis')).toBe(INTENT_TYPES.TREND_ANALYSIS);
  });

  it('detects COMPARISON for "compare"', () => {
    expect(detectQueryIntent('compare north vs south')).toBe(INTENT_TYPES.COMPARISON);
  });

  it('detects COMPARISON for "versus"', () => {
    expect(detectQueryIntent('north versus south performance')).toBe(INTENT_TYPES.COMPARISON);
  });

  it('detects AGGREGATE for "total collection"', () => {
    expect(detectQueryIntent('what is the total collection?')).toBe(INTENT_TYPES.AGGREGATE);
  });
});

// ---------------------------------------------------------------------------
// detectQueryIntent – keyword-level matches
// ---------------------------------------------------------------------------

describe('detectQueryIntent – keyword matches', () => {
  it('detects REGIONAL from keyword "north"', () => {
    expect(detectQueryIntent('how is north doing?')).toBe(INTENT_TYPES.REGIONAL);
  });

  it('detects AGENT_ANALYSIS from keyword "agent"', () => {
    expect(detectQueryIntent('list each agent')).toBe(INTENT_TYPES.AGENT_ANALYSIS);
  });

  it('detects TREND_ANALYSIS from keyword "trend"', () => {
    expect(detectQueryIntent('any trend here?')).toBe(INTENT_TYPES.TREND_ANALYSIS);
  });

  it('detects BUCKET_ANALYSIS from keyword "dpd"', () => {
    expect(detectQueryIntent('cases with dpd above 90')).toBe(INTENT_TYPES.BUCKET_ANALYSIS);
  });

  it('detects PERFORMANCE_LOW from keyword "worst"', () => {
    expect(detectQueryIntent('worst region today')).toBe(INTENT_TYPES.PERFORMANCE_LOW);
  });
});

// ---------------------------------------------------------------------------
// detectQueryIntent – case insensitivity
// ---------------------------------------------------------------------------

describe('detectQueryIntent – case insensitivity', () => {
  it('detects intent regardless of case', () => {
    expect(detectQueryIntent('TOP AGENTS REPORT')).toBe(INTENT_TYPES.PERFORMANCE_TOP);
    expect(detectQueryIntent('Top Agents')).toBe(INTENT_TYPES.PERFORMANCE_TOP);
  });
});

// ---------------------------------------------------------------------------
// getLoadingMessages
// ---------------------------------------------------------------------------

describe('getLoadingMessages', () => {
  it('returns a non-empty array for each defined intent', () => {
    Object.values(INTENT_TYPES).forEach(intent => {
      const msgs = getLoadingMessages(intent);
      expect(Array.isArray(msgs)).toBe(true);
      expect(msgs.length).toBeGreaterThan(0);
    });
  });

  it('falls back to GENERIC messages for unknown intent', () => {
    const msgs = getLoadingMessages('UNKNOWN_INTENT');
    expect(msgs).toEqual(LOADING_MESSAGES[INTENT_TYPES.GENERIC]);
  });

  it('PERFORMANCE_TOP messages are different from PERFORMANCE_LOW', () => {
    const top = getLoadingMessages(INTENT_TYPES.PERFORMANCE_TOP);
    const low = getLoadingMessages(INTENT_TYPES.PERFORMANCE_LOW);
    expect(top).not.toEqual(low);
  });
});
