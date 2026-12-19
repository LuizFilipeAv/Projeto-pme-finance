import { Check, Copy } from 'lucide-react';
import { useState } from 'react';
import styles from './CopyButton.module.css';

interface Props {
  text: string;
  label?: string;
}

export function CopyButton({ text, label }: Props) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
  }

  return (
    <button
      type="button"
      className={styles.button}
      onClick={() => void copy()}
      aria-label={label}
      data-copied={copied || undefined}
    >
      {copied ? (
        <Check size={14} strokeWidth={1.5} aria-hidden />
      ) : (
        <Copy size={14} strokeWidth={1.5} aria-hidden />
      )}
      <span>{copied ? 'Copied' : 'Copy'}</span>
    </button>
  );
}
