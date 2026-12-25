import { useEffect, useEffectEvent, type RefObject } from "react";
import { api, type Lesson } from "./api";
import { hasPendingGrades } from "./progress";

/** The mounted conversation owns polling, including when it is a full-screen call. */
export function useGrades(
  lesson: Lesson | null,
  paused: boolean,
  lock: RefObject<boolean>,
  apply: (next: Lesson) => void,
) {
  const update = useEffectEvent(apply);
  const waiting = !!lesson && hasPendingGrades(lesson);
  const id = lesson?.id;
  const revision = lesson?.revision;
  useEffect(() => {
    if (!id || !waiting || paused) return;
    let cancelled = false;
    let timer: number;
    async function sync() {
      try {
        const next = await api<Lesson>("courses/" + id);
        if (
          cancelled ||
          lock.current ||
          next.id !== id ||
          next.revision !== revision
        )
          return;
        update(next);
        if (!hasPendingGrades(next)) return;
      } catch {
        // Keep the current turn and retry after a transient disconnection.
      }
      if (!cancelled) timer = window.setTimeout(sync, 2200);
    }
    timer = window.setTimeout(sync, 1400);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [waiting, id, revision, paused, lock]);
  return waiting;
}
