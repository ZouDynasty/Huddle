import type {CSSProperties, ReactNode} from 'react';

export type Seat = {name:string; avatar:string; team:string; status:string; ready:boolean; host?:boolean; you?:boolean} | null;

export function PlayerCircle({seats,children}:{seats:Seat[];children:ReactNode}){
  return <div className="huddle-ring">
    <ul aria-label="Players in room">
      {seats.map((seat,i)=>{
        const angle=-135+i*(360/seats.length);
        return <li key={i} className={seat?(seat.ready?'seat ready':'seat'):'seat open'} style={{'--angle':`${angle}deg`} as CSSProperties}>
          <div className="seat-inner">
            {seat?<img src={seat.avatar} alt="" width={88} height={88}/>:<span className="seat-empty" aria-hidden="true">+</span>}
            <span className="seat-name">{seat?seat.name:'Open seat'}{seat?.host&&<em> · HOST</em>}</span>
            <small>{seat?`${seat.team} · ${seat.status}`:'WAITING'}</small>
          </div>
        </li>;
      })}
    </ul>
    <div className="huddle-center">{children}</div>
  </div>;
}
