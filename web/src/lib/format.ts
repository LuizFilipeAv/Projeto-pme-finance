import type { Money } from '../data/types';
export const pctBR = (value: string) => `${value.replace('.', ',')}%`;
export const signed = (brl: string) => (brl.startsWith('-') ? `−${brl.slice(1)}` : brl);
export const monthLabel = (month: string) => {
  const [year, value] = month.split('-');
  return `${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][Number(value) - 1]} ${year}`;
};
export const chartReais = (money: Money) => money.cents / 100;
