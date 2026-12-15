import {useRef} from 'react';

type Props = {sound:boolean; toggleSound:()=>void; scanlines:boolean; toggleScanlines:()=>void; placement?:'top'|'below-score'};
export function ArcadeControls({sound,toggleSound,scanlines,toggleScanlines,placement='top'}:Props){
  const settings=useRef<HTMLDialogElement>(null);
  return <div className={placement==='below-score'?'arcade-controls below-score':'arcade-controls'}>
    <button type="button" aria-label="Arcade sound" title={sound?'Mute sound':'Enable sound'} aria-pressed={sound} onClick={toggleSound}><svg aria-hidden="true" viewBox="0 0 16 16"><path d="M1 6h3V5h1V4h1V3h1V2h1v12H7v-1H6v-1H5v-1H4v-1H1z"/><path d={sound?'M10 5h2v6h-2zm4-2h2v10h-2z':'M10 6h2v1h1V6h2v2h-1v1h1v2h-2v-1h-1v1h-2V9h1V8h-1z'}/></svg></button>
    <button type="button" aria-label="Settings" title="Settings" aria-haspopup="dialog" onClick={()=>settings.current?.showModal()}><svg aria-hidden="true" viewBox="0 0 16 16"><path fillRule="evenodd" d="M6 1h4v2h2V2h2v3h-1v1h2v4h-2v1h1v3h-2v-1h-2v2H6v-2H4v1H2v-3h1v-1H1V6h2V5H2V2h2v1h2zM6 6v4h4V6z"/></svg></button>
    <dialog className="arcade-settings" ref={settings} aria-labelledby="settings-title"><h2 id="settings-title">Settings</h2><label><input type="checkbox" checked={sound} onChange={toggleSound}/> Arcade sound</label><label><input type="checkbox" checked={scanlines} onChange={toggleScanlines}/> Stadium scanlines</label><form method="dialog"><button className="arcbtn">Done</button></form></dialog>
  </div>;
}
