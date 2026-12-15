function Jersey({second = false}: {second?: boolean}) {
  const ink = second ? 'var(--on-secondary)' : 'var(--on-primary)';
  return <g>
    <path d="M7 2H11L13 4H15L17 2H21L27 8V13H21V26H7V13H1V8Z" fill={second ? 'var(--team-secondary)' : 'var(--team-primary)'} stroke="var(--cream)" strokeWidth="1" />
    <path d="M8 23H20V25H8ZM2 10H7V12H2ZM21 10H26V12H21Z" fill={ink} opacity=".65" />
    <path d={second ? 'M11 8H17V14H13V16H17V18H11V12H15V10H11Z' : 'M13 8H16V16H18V18H11V16H13V11H11V10H13Z'} fill={ink} />
  </g>;
}

export function ModeIcon({multi}: {multi: boolean}) {
  return <svg className="mode-icon" viewBox={multi ? '0 0 44 36' : '-3 -3 34 34'} shapeRendering="crispEdges" aria-hidden="true" focusable="false">
    {multi && <g transform="translate(15 0)"><Jersey /></g>}
    <g transform={multi ? 'translate(1 8)' : undefined}><Jersey second={multi} /></g>
  </svg>;
}
