import type {CSSProperties, ReactNode} from 'react';

export type Seat = {name:string; avatar:string; team:string; status:'READY'|'NOT READY'; host?:boolean; you?:boolean} | null;

export function PlayerCircle({seats,center}:{seats:Seat[];center:ReactNode}){
  return <div className="huddle-ring">
    <div className="huddle-center">{center}</div>
    <ul aria-label="Players in room">
      {seats.map((seat,i)=>{
        const angle=-90+i*(360/seats.length);
        return <li key={i} className={seat?(seat.status==='READY'?'seat ready':'seat'):'seat open'} style={{'--angle':`${angle}deg`} as CSSProperties}>
          <div className="seat-inner">
            {seat?<img src={seat.avatar} alt="" width={72} height={72}/>:<span className="seat-empty" aria-hidden="true">+</span>}
            <span className="seat-name">{seat?seat.name:'Open seat'}{seat?.host&&<em> · HOST</em>}</span>
            <small>{seat?`${seat.team} · ${seat.status}`:'WAITING'}</small>
          </div>
        </li>;
      })}
    </ul>
  </div>;
}
