import { formatDate } from './format';
import { compactMoney, formatMoney, fromPaise, lineTotalPaise, sumPaise, toPaise } from './money';

describe('money', () => {
  it('formats with Indian digit grouping', () => {
    expect(formatMoney('1234567.00')).toBe('₹12,34,567.00');
    expect(formatMoney('100000')).toBe('₹1,00,000.00');
    expect(formatMoney('1000.5')).toBe('₹1,000.50');
    expect(formatMoney('999.99')).toBe('₹999.99');
    expect(formatMoney('-12345678.05')).toBe('-₹1,23,45,678.05');
    expect(formatMoney('999999999999.99')).toBe('₹9,99,99,99,99,999.99');
    expect(formatMoney(null)).toBe('—');
  });

  it('parses only exact amounts into paise', () => {
    expect(toPaise('1,234.5')).toBe(123450);
    expect(toPaise('0.07')).toBe(7);
    for (const bad of ['', 'abc', '1.234', '1e3', '.5', 'NaN']) expect(toPaise(bad)).toBeNull();
  });

  it('adds without floating point drift', () => {
    expect(fromPaise(sumPaise(['0.10', '0.20']))).toBe('0.30');
    expect(fromPaise(sumPaise(Array<string>(1000).fill('0.01')))).toBe('10.00');
    expect(fromPaise(-5)).toBe('-0.05');
  });

  it('rounds line totals half up, as the server does', () => {
    expect(lineTotalPaise('1.005', '1.00')).toBe(101);
    expect(lineTotalPaise('3', '33.33')).toBe(9999);
    expect(lineTotalPaise('999999999', '999999999.99')).toBeGreaterThan(0);
    expect(lineTotalPaise('x', '1')).toBeNull();
  });

  it('shortens chart labels in lakh and crore', () => {
    expect(compactMoney(250000)).toBe('₹2.5L');
    expect(compactMoney(30000000)).toBe('₹3Cr');
  });

  it('formats dates without time zone shifts', () => {
    expect(formatDate('2026-12-14')).toBe('14 Dec 2026');
    expect(formatDate('2026-01-01T00:00:00Z')).toBe('1 Jan 2026');
  });
});
