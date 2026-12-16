import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';
import { clearSession } from '../lib/api';

afterEach(() => {
  cleanup();
  clearSession();
  vi.unstubAllGlobals();
});
