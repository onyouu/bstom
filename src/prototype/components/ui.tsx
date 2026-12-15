import {
  useEffect,
  useRef,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { X } from "lucide-react";
import { tr } from '../i18n';
export function Button({
  children,
  variant = "secondary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost";
  children: ReactNode;
}) {
  return (
    <button className={`button ${variant} ${className}`} {...props}>
      {children}
    </button>
  );
}
export function Card({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <section className={`card ${className}`}>{children}</section>;
}
export function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement;
    ref.current?.showModal();
    ref.current?.querySelector<HTMLElement>('input:not([type="hidden"]), textarea')?.focus();
    return () => previous?.focus();
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal"
      aria-label={title}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="row between">
        <h2>{title}</h2>
        <Button aria-label={tr('닫기','Close')} variant="ghost" onClick={onClose}>
          <X size={20} />
        </Button>
      </div>
      {children}
    </dialog>
  );
}
export function Tabs({
  items,
  value,
  onChange,
  icons,
  labels,
}: {
  items: string[];
  value: string;
  onChange: (v: string) => void;
  icons?:Record<string,ReactNode>;
  labels?:Record<string,string>;
}) {
  return (
    <div className="tabs" role="tablist">
      {items.map((v, i) => (
        <button
          key={v}
          id={`tab-${v}`}
          role="tab"
          aria-label={labels?.[v]||v}
          title={labels?.[v]||v}
          aria-selected={value === v}
          tabIndex={value === v ? 0 : -1}
          onKeyDown={(e) => {
            if (["ArrowRight", "ArrowLeft"].includes(e.key)) {
              e.preventDefault();
              const next =
                items[
                  (i + (e.key === "ArrowRight" ? 1 : items.length - 1)) %
                    items.length
                ];
              onChange(next);
              document.getElementById(`tab-${next}`)?.focus();
            }
          }}
          onClick={() => onChange(v)}
        >
          {icons?.[v]||v}
        </button>
      ))}
    </div>
  );
}
