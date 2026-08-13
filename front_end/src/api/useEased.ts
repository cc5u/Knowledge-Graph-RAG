/**
 * Eases a displayed number toward a target.
 *
 * A real back-end reports progress in coarse polls (once a second); animating
 * between them keeps the progress bars as smooth as the original mock.
 */

import { useEffect, useRef, useState } from 'react';

export function useEased(target: number, rate = 0.14): number {
  const [value, setValue] = useState(target);
  const frame = useRef<number>(0);
  const current = useRef(target);

  useEffect(() => {
    const tick = () => {
      const delta = target - current.current;
      if (Math.abs(delta) < 0.15) {
        current.current = target;
        setValue(target);
        return;
      }
      current.current += delta * rate;
      setValue(current.current);
      frame.current = requestAnimationFrame(tick);
    };

    frame.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame.current);
  }, [target, rate]);

  return value;
}
