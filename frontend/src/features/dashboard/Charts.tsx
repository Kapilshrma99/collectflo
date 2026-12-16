import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { compactMoney, formatMoney } from '../../lib/money';

export interface Point {
  name: string;
  amount: string;
}

/** Bar heights are approximate numbers; every figure shown as text comes from the exact strings. */
export function MoneyBars({ title, data }: { title: string; data: Point[] }) {
  const points = data.map((d) => ({ ...d, value: Number(d.amount) }));
  return (
    <figure>
      <div className="h-52" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={points} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
            <CartesianGrid vertical={false} stroke="#dfe3ea" />
            <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#5b6475' }} tickLine={false} />
            <YAxis
              tickFormatter={compactMoney}
              tick={{ fontSize: 11, fill: '#5b6475' }}
              axisLine={false}
              tickLine={false}
              width={52}
            />
            <Tooltip
              cursor={{ fill: '#eef2f8' }}
              formatter={(_value, _name, item) => [formatMoney((item.payload as Point).amount), 'Amount']}
            />
            <Bar dataKey="value" fill="#1f3a68" isAnimationActive={false} maxBarSize={48} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="sr-only">{title}</figcaption>
      <dl className="mt-2 grid grid-cols-[repeat(auto-fit,minmax(6rem,1fr))] gap-2 text-xs">
        {data.map((d) => (
          <div key={d.name}>
            <dt className="text-muted">{d.name}</dt>
            <dd className="tabular-nums">{formatMoney(d.amount)}</dd>
          </div>
        ))}
      </dl>
    </figure>
  );
}
