import {createRoot} from 'react-dom/client';
import {BrowserRouter,Routes,Route,useLocation,Navigate} from 'react-router-dom';
import {useEffect,useRef,useState} from 'react';
import '@fontsource/graduate/latin-400.css';import '@fontsource/barlow-condensed/latin-500.css';import '@fontsource/barlow-condensed/latin-600.css';import '@fontsource/barlow-condensed/latin-700.css';import './style.css';
import {Home} from './Home';import {Solo} from './Solo';import {Multiplayer} from './Multiplayer';
import {ArcadeControls} from './ArcadeControls';import {HomeButton} from './HomeButton';
import {TeamProvider,TeamBadge} from './TeamTheme';import {Crowd} from './Crowd';import './team.css';
function App(){
  const [sound,setSound]=useState(false),[scanlines,setScanlines]=useState(true);
  const audio=useRef<AudioContext|null>(null);
  const {pathname}=useLocation();
  const home=pathname==='/',solo=pathname.startsWith('/solo');
  useEffect(()=>{window.scrollTo(0,0)},[pathname]);
  function beep(){try{const ac=audio.current??(audio.current=new AudioContext());void ac.resume();const o=ac.createOscillator(),g=ac.createGain();o.type='square';o.frequency.value=420;o.connect(g);g.connect(ac.destination);g.gain.setValueAtTime(.022,ac.currentTime);g.gain.exponentialRampToValueAtTime(.001,ac.currentTime+.085);o.start();o.stop(ac.currentTime+.09)}catch{/* Audio is optional on unsupported devices. */}}
  function toggleSound(){if(!sound)beep();setSound(!sound)}
  return <div className="shell" onClick={e=>{if(sound && (e.target as Element).closest('a,button:not([aria-pressed])'))beep()}}>
    {solo && <header><div className="navwrap"><HomeButton/><TeamBadge/></div></header>}
    {!home && !solo && <HomeButton floating/>}
    <main className={home?`scene home${scanlines?'':' no-scanlines'}`:`scene inner ${solo?'sideline-scene':'stadium-scene'}`}>
      {home?<Crowd scene="home"/>:solo?<Crowd scene="sideline"/>:null}
      <ArcadeControls placement={solo?'below-score':'top'} sound={sound} toggleSound={toggleSound} scanlines={scanlines} toggleScanlines={()=>setScanlines(value=>!value)}/>
      <Routes><Route path="/" element={<Home/>}/><Route path="/solo" element={<Solo/>}/><Route path="/multiplayer" element={<Multiplayer/>}/><Route path="*" element={<Navigate replace to="/"/>}/></Routes>
    </main></div>;
}
createRoot(document.getElementById('root')!).render(<TeamProvider><BrowserRouter><App/></BrowserRouter></TeamProvider>);
