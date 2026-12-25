import type { Course } from "./api";

const PETAL = "M0-47Q7-28 19-19L0 0L-19-19Q-7-28 0-47Z";

/**
 * The learner's progress, drawn as a star. Each petal is one skill, clockwise from the top.
 * Its length is the skill's level. Levels 4 and 5 turn orange, because the learner
 * recalled that skill after a delay.
 */
export function Spark({
  levels,
  size = 28,
  busy = false,
}: {
  levels: (number | null)[];
  size?: number;
  busy?: boolean;
}) {
  return (
    <svg
      className={"spark" + (busy ? " busy" : "")}
      width={size}
      height={size}
      viewBox="-50 -50 100 100"
      aria-hidden="true"
    >
      {[0, 1, 2, 3].map((i) => {
        const level = levels[i] ?? 0;
        return (
          <g
            key={i}
            className="petal"
            transform={`rotate(${i * 90}) translate(0 -3)`}
          >
            <path className="base" d={PETAL} />
            <path
              className={"fill" + (level > 3 ? " lasting" : "")}
              style={{ transform: `scale(${level ? 0.3 + level * 0.14 : 0})` }}
              d={PETAL}
            />
          </g>
        );
      })}
    </svg>
  );
}

export const FULL = [5, 5, 5, 5];

/** The course list comes from JSONB, which does not keep the lesson's skill order. */
const PHYSICS = ["force", "objects", "direction", "mass"];
export const courseLevels = (course: Course) =>
  ("force" in course.stats ? PHYSICS : Object.keys(course.stats)).map(
    (skill) => course.stats[skill].level,
  );

/** The same star for a live call. The voice meter sets --level on the parent button. */
export function Orb() {
  return (
    <svg viewBox="-60 -60 120 120" aria-hidden="true">
      <circle className="halo" r="57" />
      <circle className="halo" r="43" />
      {[0, 90, 180, 270].map((angle) => (
        <g key={angle} transform={`rotate(${angle}) translate(0 -3)`}>
          <path className="ray" d={PETAL} />
        </g>
      ))}
    </svg>
  );
}
