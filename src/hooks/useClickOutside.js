import { useEffect } from 'react';

export function useClickOutside(refs, handler, active = true) {
  useEffect(() => {
    if (!active) return undefined;
    const listener = (event) => {
      const list = Array.isArray(refs) ? refs : [refs];
      const inside = list.some((ref) => ref?.current?.contains(event.target));
      if (!inside) handler();
    };
    document.addEventListener('mousedown', listener);
    return () => document.removeEventListener('mousedown', listener);
  }, [refs, handler, active]);
}

export function useEscape(handler, active = true) {
  useEffect(() => {
    if (!active) return undefined;
    const listener = (event) => {
      if (event.key === 'Escape') handler();
    };
    document.addEventListener('keydown', listener);
    return () => document.removeEventListener('keydown', listener);
  }, [handler, active]);
}
