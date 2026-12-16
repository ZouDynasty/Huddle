import type {CSSProperties, ReactNode} from 'react';
import {TeamHead, type Animal} from './TeamHead';
import type {TeamChoice} from './teams';

export type Seat = {
  name: string;
  team: TeamChoice;
  animal: Animal;
  status: string;
  ready: boolean;
  host?: boolean;
  you?: boolean;
  holding?: boolean;
  out?: boolean;
  lives?: number;
  /** Live answer draft shown under this seat. */
  typing?: string;
  /** True while this seat is the one answering (shows caret even before first character). */
  drafting?: boolean;
  /** Brief flash after this seat loses a life. */
  lifeLost?: boolean;
  /** Playing the elimination animation after the last life is gone. */
  dying?: boolean;
} | null;

/** Degrees from screen-right, clockwise. Bottom = 90°, so seat 0 (you) sits under the football. */
export const seatAngle = (index: number, count: number) => 90 + (index * 360) / Math.max(count, 1);

/** Fixed ring radius so the circle never grows/shrinks when the roster changes. */
const RING_RADIUS = 46;

export function PlayerCircle({seats, center, below}: {seats: Seat[]; center?: ReactNode; below?: ReactNode}) {
  const slots = seats.slice(0, 4);
  const count = Math.max(slots.length, 1);
  return <div className="huddle-arena">
    <div className="huddle-ring" data-seats={count}>
      <ul aria-label="Players in room">
        {slots.map((seat, i) => {
          const rad = seatAngle(i, count) * Math.PI / 180;
          const style = {
            left: `${50 + Math.cos(rad) * RING_RADIUS}%`,
            top: `${50 + Math.sin(rad) * RING_RADIUS}%`,
          } as CSSProperties;
          return <li key={seat?.you ? 'you' : seat?.name ?? `open-${i}`}
            className={`seat${seat ? `${seat.ready ? ' ready' : ''}${seat.holding ? ' holding' : ''}${seat.out ? ' out' : ''}${seat.you ? ' you' : ''}${seat.lifeLost ? ' life-lost' : ''}${seat.dying ? ' dying' : ''}` : ' open'}`}
            style={style}>
            {seat
              ? <span className="seat-face"><TeamHead team={seat.team} animal={seat.animal} size={54}/></span>
              : <span className="seat-empty" aria-hidden="true">+</span>}
            <div className="seat-meta">
              {!seat?.out && !seat?.dying && (seat?.drafting || seat?.typing) ? (
                <span className="seat-typing" data-empty={!seat.typing || undefined} aria-live="polite">
                  {seat.typing || '…'}<i/>
                </span>
              ) : null}
              <span className="seat-name">{seat ? seat.name : 'Open'}{seat?.host && <em> · HOST</em>}</span>
              {seat?.lives != null
                ? <span className="seat-lives" aria-label={`${seat.lives} lives left`}>
                    {Array.from({length: 3}, (_, life) => <i key={life} data-gone={life >= (seat.lives ?? 0) || undefined}/>)}
                  </span>
                : <small>{seat ? seat.status : 'WAITING'}</small>}
            </div>
          </li>;
        })}
      </ul>
      <div className="huddle-hub">{center}</div>
    </div>
    {below != null && <div className="huddle-below">{below}</div>}
  </div>;
}
