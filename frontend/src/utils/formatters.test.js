/**
 * Tests for src/utils/formatters.js
 *
 * Coverage:
 * - formatNumber: null/undefined, non-number, number formatting
 * - formatCurrency: null/undefined, non-number, Cr/L/K/plain thresholds
 * - formatPercent: null/undefined, non-number, fixed 2 decimals, appends %
 * - isRateColumn: positive/negative keyword matching
 * - isAmountColumn: positive/negative keyword matching
 */
import { describe, expect, it } from 'vitest';
import {
  formatCurrency,
  formatNumber,
  formatPercent,
  isAmountColumn,
  isRateColumn,
} from './formatters.js';

// ---------------------------------------------------------------------------
// formatNumber
// ---------------------------------------------------------------------------

describe('formatNumber', () => {
  it('returns "-" for null', () => {
    expect(formatNumber(null)).toBe('-');
  });

  it('returns "-" for undefined', () => {
    expect(formatNumber(undefined)).toBe('-');
  });

  it('converts non-number to string', () => {
    expect(formatNumber('hello')).toBe('hello');
  });

  it('formats an integer', () => {
    // Should be locale-formatted (en-IN) – just check it contains the digits
    const result = formatNumber(1000);
    expect(result).toContain('1');
    expect(result).toContain('0');
  });

  it('formats a decimal with at most 2 fraction digits', () => {
    const result = formatNumber(1234.5678);
    // Should not have more than 2 digits after decimal
    const parts = result.replace(/,/g, '').split('.');
    if (parts[1]) {
      expect(parts[1].length).toBeLessThanOrEqual(2);
    }
  });

  it('formats zero', () => {
    const result = formatNumber(0);
    expect(result).toContain('0');
  });
});

// ---------------------------------------------------------------------------
// formatCurrency
// ---------------------------------------------------------------------------

describe('formatCurrency', () => {
  it('returns "-" for null', () => {
    expect(formatCurrency(null)).toBe('-');
  });

  it('returns "-" for undefined', () => {
    expect(formatCurrency(undefined)).toBe('-');
  });

  it('converts non-number to string', () => {
    expect(formatCurrency('abc')).toBe('abc');
  });

  it('formats values >= 1 Cr (1e7) as Cr', () => {
    expect(formatCurrency(1e7)).toContain('Cr');
    expect(formatCurrency(5e7)).toContain('Cr');
  });

  it('formats values >= 1 L (1e5) but < 1 Cr as L', () => {
    expect(formatCurrency(1e5)).toContain('L');
    expect(formatCurrency(5e6)).toContain('L');
  });

  it('formats values >= 1 K (1e3) but < 1 L as K', () => {
    expect(formatCurrency(1000)).toContain('K');
    expect(formatCurrency(9999)).toContain('K');
  });

  it('formats small values without suffix', () => {
    const result = formatCurrency(500);
    expect(result).not.toContain('K');
    expect(result).not.toContain('L');
    expect(result).not.toContain('Cr');
  });

  it('Cr calculation is correct', () => {
    // 2e7 → "2.00 Cr"
    expect(formatCurrency(2e7)).toBe('2.00 Cr');
  });

  it('L calculation is correct', () => {
    // 2e5 → "2.00 L"
    expect(formatCurrency(2e5)).toBe('2.00 L');
  });

  it('K calculation is correct', () => {
    // 5000 → "5.0 K"
    expect(formatCurrency(5000)).toBe('5.0 K');
  });
});

// ---------------------------------------------------------------------------
// formatPercent
// ---------------------------------------------------------------------------

describe('formatPercent', () => {
  it('returns "-" for null', () => {
    expect(formatPercent(null)).toBe('-');
  });

  it('returns "-" for undefined', () => {
    expect(formatPercent(undefined)).toBe('-');
  });

  it('converts non-number to string', () => {
    expect(formatPercent('N/A')).toBe('N/A');
  });

  it('appends % sign', () => {
    expect(formatPercent(10)).toContain('%');
  });

  it('formats to exactly 2 decimal places', () => {
    expect(formatPercent(12.3)).toBe('12.30%');
    expect(formatPercent(0)).toBe('0.00%');
    expect(formatPercent(100)).toBe('100.00%');
  });

  it('rounds at 2 decimal places', () => {
    expect(formatPercent(12.345)).toBe('12.35%');
  });
});

// ---------------------------------------------------------------------------
// isRateColumn
// ---------------------------------------------------------------------------

describe('isRateColumn', () => {
  it.each([
    ['Conversion Rate', true],
    ['conversion rate', true],
    ['Success %', true],
    ['Collection Efficiency', true],
    ['IVR Coverage', true],
    ['Call Connectivity', true],
    ['PTP Generation', true],
    ['Avg Attempts', true],
    ['avg something', true],
  ])('"%s" → %s', (col, expected) => {
    expect(isRateColumn(col)).toBe(expected);
  });

  it.each([
    ['AUM', false],
    ['POS', false],
    ['Collected Amount', false],
    ['Agent Name', false],
    ['DPD Bucket', false],
  ])('"%s" → %s', (col, expected) => {
    expect(isRateColumn(col)).toBe(expected);
  });
});

// ---------------------------------------------------------------------------
// isAmountColumn
// ---------------------------------------------------------------------------

describe('isAmountColumn', () => {
  it.each([
    ['Collected Amount', true],
    ['Total Collection', true],
    ['Total AUM', true],
    ['POS Band', true],  // contains 'pos'
    ['MTD Collection', true],
  ])('"%s" → %s', (col, expected) => {
    expect(isAmountColumn(col)).toBe(expected);
  });

  it.each([
    ['Region', false],
    ['Agent Name', false],
    ['DPD Bucket', false],
    ['Conversion Rate', false],
  ])('"%s" → %s', (col, expected) => {
    expect(isAmountColumn(col)).toBe(expected);
  });
});
