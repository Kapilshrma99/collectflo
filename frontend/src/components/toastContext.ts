import { createContext, useContext } from 'react';

export interface Toaster {
  success: (message: string) => void;
  error: (message: string) => void;
}

export const ToastContext = createContext<Toaster>({ success: () => {}, error: () => {} });
export const useToast = () => useContext(ToastContext);
