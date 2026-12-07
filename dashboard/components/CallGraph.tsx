/** Paragraph call graph: paragraphs in source order, PERFORM edges drawn as arcs on the right. */
export default function CallGraph({ paragraphs, edges }: { paragraphs: string[]; edges: Record<string, string[]> }) {
  const H = 46;
  const W = 380;
  const boxW = 210;
  const y = (i: number) => 14 + i * H;
  const idx = Object.fromEntries(paragraphs.map((p, i) => [p, i]));
  const arcs = Object.entries(edges).flatMap(([from, tos]) =>
    [...new Set(tos)].filter((t) => t in idx).map((to) => ({ from: idx[from], to: idx[to] })));
  return (
    <svg viewBox={`0 0 ${W} ${y(paragraphs.length) + 4}`} width="100%" role="img" aria-label="Paragraph call graph">
      <defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" fill="#0f766e" />
        </marker>
      </defs>
      {arcs.map((a, i) => {
        const x = 20 + boxW;
        const y1 = y(a.from) + 15;
        const y2 = y(a.to) + 15;
        const bend = 40 + Math.abs(a.to - a.from) * 18 + i * 4;
        return <path key={i} d={`M${x},${y1} C${x + bend},${y1} ${x + bend},${y2} ${x + 2},${y2}`} fill="none"
          stroke="#0f766e" strokeWidth={1.6} markerEnd="url(#ah)" opacity={0.8} />;
      })}
      {paragraphs.map((p, i) => (
        <g key={p} transform={`translate(20,${y(i)})`}>
          <rect width={boxW} height={30} rx={6} fill={i === 0 ? "#1f2a44" : "#fff"} stroke="#cfcab9" />
          <text x={12} y={19} fontSize={12} fontFamily="ui-monospace, monospace" fill={i === 0 ? "#fff" : "#1c2333"}>{p}</text>
        </g>
      ))}
      <text x={W - 6} y={12} fontSize={10.5} textAnchor="end" fill="#8c93a3">→ PERFORM</text>
    </svg>
  );
}
