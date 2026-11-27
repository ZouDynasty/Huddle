import type {ReactNode} from 'react';
import {TeamHead, type Animal} from './TeamHead';
import type {TeamChoice} from './teams';

export type Seat = {name: string; team: TeamChoice; animal: Animal; status: string; ready: boolean; host?: boolean; you?: boolean; holding?: boolean; out?: boolean} | null;

const positions = ['you', 'top', 'left', 'right'] as const;

export function PlayerCircle({seats, children, footer}: {seats: Seat[]; children: ReactNode; footer: ReactNode}) {
  return <div className="huddle-diamond">
    <ul aria-label="Players in room">
      {seats.slice(0, 4).map((seat, i) => {
        const tag = seat ? (seat.team === 'NONE' ? 'FA' : seat.team) : '';
        return <li key={positions[i]} className={`seat pos-${positions[i]}${seat ? `${seat.ready ? ' ready' : ''}${seat.holding ? ' holding' : ''}${seat.out ? ' out' : ''}` : ' open'}`}>
          <div className="seat-inner">
            {seat
              ? <span className="seat-face"><TeamHead team={seat.team} animal={seat.animal} size={54}/></span>
              : <span className="seat-empty" aria-hidden="true">+</span>}
            <span className="seat-name">{seat ? seat.name : 'Open seat'}{seat?.host && <em> · HOST</em>}</span>
            <small>{seat ? `${tag} · ${seat.status}` : 'WAITING'}</small>
          </div>
        </li>;
      })}
    </ul>
    <div className="huddle-center">{children}</div>
    <div className="huddle-answer">{footer}</div>
  </div>;
}
