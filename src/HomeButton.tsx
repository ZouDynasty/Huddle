import {Link} from 'react-router-dom';

export function HomeButton({floating=false}:{floating?:boolean}){
  return <Link to="/" className={`corner-btn${floating?' corner-btn-floating':''}`} aria-label="Home" title="Home">
    <svg aria-hidden="true" viewBox="0 0 16 16"><path fillRule="evenodd" d="M7 1h2v1h1v1h1v1h1v1h1v1h1v1h1v2h-2v6H9v-4H7v4H3V9H1V7h1V6h1V5h1V4h1V3h1V2h1z"/></svg>
  </Link>;
}
