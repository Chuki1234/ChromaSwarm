"""Form controls drawn by the site itself (components/Controls.tsx): the same look on every machine.

A native select, number spinner, date or time picker is painted by the operating system: another colour, another font,
and a list that jumps over the field. These keep their place and use the page's own tokens. Keyboard and screen reader
behaviour follows the ARIA combobox (select-only) pattern."""

CONTROLS_TSX = r'''"use client";

import { useEffect, useId, useRef, useState } from "react";

export type Option = { value: string; label: string; hint?: string };
type SelectProps = { id: string; label: string; required?: boolean; value: string; options: Option[]; onChange: (v: string) => void;
  placeholder?: string; hideLabel?: boolean; invalid?: boolean; describedBy?: string };

/** A list that always opens right under its field, as wide as the field. */
export function Select({ id, label, required, value, options, onChange, placeholder = "", hideLabel, invalid, describedBy }: SelectProps) {
  const uid = useId();
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const current = options.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  useEffect(() => {
    // only the list scrolls to the option; the page stays where it is
    const ul = list.current, li = ul?.children[at] as HTMLElement | undefined;
    if (!open || !ul || !li) return;
    if (li.offsetTop < ul.scrollTop) ul.scrollTop = li.offsetTop;
    else if (li.offsetTop + li.offsetHeight > ul.scrollTop + ul.clientHeight) ul.scrollTop = li.offsetTop + li.offsetHeight - ul.clientHeight;
  }, [open, at]);

  const show = () => { setAt(Math.max(0, options.findIndex((o) => o.value === value))); setOpen(true); };
  const pick = (i: number) => { if (options[i]) onChange(options[i].value); setOpen(false); };
  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Tab") return setOpen(false);
    if (e.key === "Escape") {
      if (open) { e.preventDefault(); e.stopPropagation(); e.nativeEvent.stopImmediatePropagation(); setOpen(false); } // closes the list, not the form
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End", "Enter", " "].includes(e.key)) return;
    e.preventDefault();
    if (!open) return show();
    if (e.key === "Enter" || e.key === " ") return pick(at);
    setAt(e.key === "Home" ? 0 : e.key === "End" ? options.length - 1
      : e.key === "ArrowDown" ? Math.min(options.length - 1, at + 1) : Math.max(0, at - 1));
  }

  return (
    <div className="field select" ref={box}>
      <span id={`${uid}-l`} className={hideLabel ? "sr-only" : "t-body"}>{label}{required && <span className="req" aria-hidden="true"> *</span>}</span>
      <div className="select-box">
        <button type="button" className="input select-button" role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={`${uid}-list`}
          aria-labelledby={`${uid}-l ${uid}-v`} aria-activedescendant={open ? `${uid}-${at}` : undefined} aria-required={required}
          aria-invalid={!!invalid} aria-describedby={describedBy} data-swarm-id={id} data-swarm-role="input"
          onClick={() => (open ? setOpen(false) : show())} onKeyDown={onKeyDown}>
          <span id={`${uid}-v`} className="select-value"><span>{current?.label ?? placeholder}</span>{current?.hint && <span className="muted">{current.hint}</span>}</span>
          <svg className="select-arrow" width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m5 7.5 5 5 5-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
        <ul ref={list} id={`${uid}-list`} role="listbox" aria-labelledby={`${uid}-l`} className="select-list" hidden={!open}>
          {options.map((o, i) => (
            <li key={o.value || "-"} id={`${uid}-${i}`} role="option" aria-selected={o.value === value}
              className={i === at ? "select-option is-at" : "select-option"} onPointerMove={() => setAt(i)} onClick={() => pick(i)}>
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">{o.value === value && <path d="m4.5 10.5 3.5 3.5 7.5-8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />}</svg>
              <span className="select-label">{o.label}</span>{o.hint && <span className="select-hint">{o.hint}</span>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/** A number changed with two buttons, or typed. */
export function Stepper({ id, label, required, value, onChange, min = 1, max = 50, less, more }: { id: string; label: string; required?: boolean;
  value: number; onChange: (v: number) => void; min?: number; max?: number; less: string; more: string }) {
  const uid = useId();
  return (
    <div className="field">
      <label htmlFor={uid} className="t-body">{label}{required && <span className="req" aria-hidden="true"> *</span>}</label>
      <div className="stepper">
        <button type="button" aria-label={less} disabled={value <= min} title={value <= min ? `${min}` : undefined} onClick={() => onChange(value - 1)} data-swarm-id={`${id}-less`} data-swarm-role="button">−</button>
        <input id={uid} type="text" inputMode="numeric" value={value} data-swarm-id={id} data-swarm-role="input"
          onChange={(e) => onChange(Math.max(min, Math.min(max, Number(e.target.value.replace(/\D/g, "")) || min)))} />
        <button type="button" aria-label={more} disabled={value >= max} title={value >= max ? `${max}` : undefined} onClick={() => onChange(value + 1)} data-swarm-id={`${id}-more`} data-swarm-role="button">+</button>
      </div>
    </div>
  );
}

/** The next days and the half hours of a day, as list options. */
export function dayOptions(lang: string, count = 45): Option[] {
  return Array.from({ length: count }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i);
    const p = (n: number) => String(n).padStart(2, "0");
    return { value: `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`,
      label: d.toLocaleDateString(lang === "vi" ? "vi-VN" : "en-GB", { weekday: "long", day: "numeric", month: "numeric" }) };
  });
}
export function timeOptions(): Option[] {
  return Array.from({ length: 36 }, (_, i) => {
    const t = `${String(6 + Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`;
    return { value: t, label: t };
  });
}
'''

CONTROLS_CSS = """
/* Form controls drawn by the site (components/Controls.tsx) */
.select-box { position: relative; }
.select-button { display: flex; align-items: center; justify-content: space-between; gap: 12px; width: 100%; text-align: left; cursor: pointer; }
.select-value { display: flex; flex-wrap: wrap; gap: 0 12px; min-width: 0; }
.select-arrow { flex: none; transition: transform 150ms ease; }
.select-button[aria-expanded="true"] .select-arrow { transform: rotate(180deg); }
.select-button[aria-expanded="true"] { border-color: var(--action-ink); }
.select-list { position: absolute; z-index: 5; inset: calc(100% + 4px) 0 auto; max-height: 264px; margin: 0; padding: 4px; overflow-y: auto;
  overscroll-behavior: contain; list-style: none; background: var(--bg-elevated); border: 1px solid var(--border-strong);
  border-radius: var(--radius-md); box-shadow: var(--shadow-md); }
.select-list[hidden] { display: none; }
.select-option { display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 8px 12px; border-radius: var(--radius-sm); cursor: pointer; }
.select-option svg { flex: none; }
.select-option.is-at { background: var(--bg-surface); }
.select-option[aria-selected="true"] { font-weight: 600; }
.select-label { flex: 1; min-width: 0; }
.select-hint { flex: none; font-variant-numeric: tabular-nums; }
.stepper { display: grid; grid-template-columns: 48px minmax(48px, 1fr) 48px; min-height: 50px; border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm); background: var(--bg-elevated); overflow: hidden; }
.stepper button { min-height: 48px; padding: 0; border: 0; background: none; font-size: var(--text-lead); line-height: 1; cursor: pointer; }
.stepper button:hover:not(:disabled) { background: var(--bg-surface); }
.stepper button:disabled { color: var(--text-muted); cursor: not-allowed; }
.stepper input { width: 100%; min-width: 0; padding: 0; border: 0; border-radius: 0; background: none; text-align: center; font-variant-numeric: tabular-nums; }
.stepper button:focus-visible, .stepper input:focus-visible { outline: 2px solid var(--action-ink); outline-offset: -3px; }
textarea.input { resize: none; }
"""
