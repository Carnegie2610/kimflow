// A small picture of each transition, from the yellow clip to the blue-green one.
const A = '#f6c65b', B = '#2d6f73', MID = '#c1a864'
const Box = ({ x = 0, y = 0, w = 64, h = 36, fill, ...rest }) => <rect x={x} y={y} width={w} height={h} fill={fill} {...rest} />
const Arrow = ({ d }) => <path d={d} fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
const Blend = ({ id, stops }) => <><linearGradient id={'t-' + id}>{stops.map(([at, color]) => <stop key={at} offset={at} stopColor={color} />)}</linearGradient><Box fill={`url(#t-${id})`} /></>
const grid = (w, h) => Array.from({ length: (64 / w) * (36 / h) }, (_, i) => [i % (64 / w) * w, Math.floor(i / (64 / w)) * h, (i * 7919 + 13) % 101 / 101])

const PICTURES = {
  fade: <Blend id="fade" stops={[[0, A], [1, B]]} />,
  fadeblack: <Blend id="black" stops={[[0, A], [0.4, '#111'], [0.6, '#111'], [1, B]]} />,
  dissolve: <><Box fill={A} />{grid(4, 4).map(([x, y, r]) => r < x / 60 && <Box key={x + '-' + y} x={x} y={y} w={4} h={4} fill={B} />)}</>,
  slideleft: <><Box fill={A} /><Box x={24} w={40} fill={B} /><Arrow d="M42 18H22M29 11l-7 7 7 7" /></>,
  slideright: <><Box fill={A} /><Box w={40} fill={B} /><Arrow d="M22 18h20M35 11l7 7-7 7" /></>,
  slideup: <><Box fill={A} /><Box y={12} h={24} fill={B} /><Arrow d="M32 28V9M25 16l7-7 7 7" /></>,
  slidedown: <><Box fill={A} /><Box h={24} fill={B} /><Arrow d="M32 8v19M25 20l7 7 7-7" /></>,
  wipeleft: <><Box fill={A} /><Box x={32} w={32} fill={B} /><Box x={30} w={4} fill="#fff" /></>,
  wiperight: <><Box fill={A} /><Box w={32} fill={B} /><Box x={30} w={4} fill="#fff" /></>,
  smoothleft: <Blend id="smooth" stops={[[0.35, A], [0.65, B]]} />,
  zoomin: <><Box fill={A} /><Box x={8} y={4.5} w={48} h={27} fill={B} opacity=".45" /><Box x={18} y={10} w={28} h={16} fill={B} /></>,
  hblur: ['#f6c65b', '#dcb75f', '#c1a864', '#a79968', '#8d8b6b', '#737d6e', '#5a7a70', '#437472', '#2d6f73'].map((c, i) => <Box key={c} y={i * 4} h={4} fill={c} />),
  circleopen: <><Box fill={A} /><circle cx="32" cy="18" r="13" fill={B} /></>,
  radial: <><Box fill={A} /><path d="M32 18V-30H110V63z" fill={B} /><path d="M32 18V-2M32 18l40 23" stroke="#fff" strokeWidth="3" /></>,
  pixelize: grid(8, 9).map(([x, y, r]) => <Box key={x + '-' + y} x={x} y={y} w={8} h={9} fill={[A, B, MID, '#6f8c70'][Math.floor(r * 4)]} />),
}
export const TransitionPicture = ({ id }) => <svg aria-hidden="true" viewBox="0 0 64 36">{PICTURES[id] || <Blend id="other" stops={[[0, A], [1, B]]} />}</svg>
